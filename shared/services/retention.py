"""Apply the scan and evidence retention windows."""

from __future__ import annotations

import shutil
import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from uuid import UUID

from sqlalchemy import and_, delete, exists, func, or_, select, update
from sqlalchemy.orm import Session, aliased

from shared.definitions.exports import EXPORT_ROOT
from shared.definitions.retention import (
    MAX_SCANS_PER_RUN,
    MEDIA_ROOT,
    ORPHAN_MAX_SHARE,
    window_active,
)
from shared.enums.scan import SCAN_TERMINAL_STATUSES
from shared.logging import get_logger
from shared.models.activity_log import ActivityLog
from shared.models.endpoint import EndpointResponse
from shared.models.export import Export
from shared.models.http_asset import HttpAsset
from shared.models.instance_settings import InstanceSettings
from shared.models.scan import Scan
from shared.models.subdomain import Subdomain
from shared.services.scan_scope import basis_run, census_only, staged_census
from shared.utils.datetime import utc_now

logger = get_logger(__name__)

ORPHAN_BATCH = 1000


@dataclass
class RetentionResult:
    scans_removed: int = 0
    activity_removed: int = 0
    media_removed: int = 0
    media_bytes: int = 0
    bodies_removed: int = 0
    orphans_removed: int = 0
    scans_kept_newest: int = 0
    capped: bool = False
    windows: dict[str, int] = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {
            "scans_removed": self.scans_removed,
            "activity_removed": self.activity_removed,
            "media_removed": self.media_removed,
            "media_bytes": self.media_bytes,
            "bodies_removed": self.bodies_removed,
            "orphans_removed": self.orphans_removed,
            "scans_kept_newest": self.scans_kept_newest,
            "capped": self.capped,
            **self.windows,
        }


def _settings(session: Session) -> InstanceSettings | None:
    return session.execute(select(InstanceSettings).limit(1)).scalars().first()


def _started(model):
    return func.coalesce(model.started_at, model.created_at)


def _has_newer(model, run=None, *, by_start: bool = False):
    newer = aliased(Scan)
    conds = [newer.target_id == model.target_id]
    if by_start:
        conds.append(_started(newer) > _started(model))
    else:
        conds += [
            newer.created_at > model.created_at,
            newer.status.in_(SCAN_TERMINAL_STATUSES),
        ]
    if run is not None:
        conds.append(run(newer))
    return exists(select(1).where(*conds))


def _protected(model=Scan):
    """Each target's newest run, census run, staged census run and basis run."""
    return (
        ~_has_newer(model)
        | (census_only(model) & ~_has_newer(model, census_only))
        | (staged_census(model) & ~_has_newer(model, staged_census))
        | (basis_run(model) & ~_has_newer(model, basis_run, by_start=True))
    )


def _expired(days: int, model=Scan) -> tuple:
    cutoff = utc_now() - timedelta(days=days)
    return (
        model.status.in_(SCAN_TERMINAL_STATUSES),
        func.coalesce(model.completed_at, model.created_at) < cutoff,
    )


def _held_parents(days: int):
    """Every ancestor of a run that stays."""
    child = aliased(Scan)
    held = (
        select(child.parent_scan_id.label("id"))
        .where(
            child.parent_scan_id.isnot(None),
            or_(~and_(*_expired(days, child)), _protected(child)),
        )
        .cte("held_parents", recursive=True)
    )
    up = aliased(Scan)
    held = held.union(
        select(up.parent_scan_id).where(
            up.id == held.c.id, up.parent_scan_id.isnot(None)
        )
    )
    return select(held.c.id)


def scan_tree(scan_id: UUID):
    """A run and every run nested under it."""
    tree = select(Scan.id).where(Scan.id == scan_id).cte("scan_tree", recursive=True)
    below = aliased(Scan)
    tree = tree.union(select(below.id).where(below.parent_scan_id == tree.c.id))
    return select(tree.c.id)


def _expired_scans(session: Session, days: int) -> list[UUID]:
    return list(
        session.execute(
            select(Scan.id)
            .where(
                *_expired(days),
                ~_protected(),
                Scan.id.not_in(_held_parents(days)),
            )
            .order_by(func.coalesce(Scan.completed_at, Scan.created_at).asc())
            .limit(MAX_SCANS_PER_RUN + 1)
        ).scalars()
    )


def _kept_newest(session: Session, days: int) -> int:
    counted = session.scalar(
        select(func.count()).select_from(Scan).where(*_expired(days), _protected())
    )
    return int(counted or 0)


def _media_dir(scan_id: UUID) -> Path:
    return MEDIA_ROOT / str(scan_id)


def _uuid_dirs(root: Path) -> dict[UUID, Path]:
    if not root.is_dir():
        return {}
    out = {}
    for entry in root.iterdir():
        try:
            out[UUID(entry.name)] = entry
        except ValueError:
            continue
    return out


def _media_scan_ids() -> list[UUID]:
    return list(_uuid_dirs(MEDIA_ROOT))


def purge_files(scan_ids: Iterable[UUID], export_ids: Iterable[UUID]) -> None:
    """Remove the media of these runs and the files of these exports."""
    for scan_id in scan_ids:
        shutil.rmtree(_media_dir(scan_id), ignore_errors=True)
    for export_id in export_ids:
        shutil.rmtree(Path(EXPORT_ROOT) / str(export_id), ignore_errors=True)


def _aged(entries: dict[UUID, Path], cutoff: float) -> dict[UUID, Path]:
    out = {}
    for key, path in entries.items():
        try:
            if path.stat().st_mtime < cutoff:
                out[key] = path
        except OSError:
            continue
    return out


def _known(session: Session, model, ids: list[UUID]) -> set[UUID]:
    known: set[UUID] = set()
    for start in range(0, len(ids), ORPHAN_BATCH):
        chunk = ids[start : start + ORPHAN_BATCH]
        known.update(
            session.execute(select(model.id).where(model.id.in_(chunk))).scalars()
        )
    return known


def sweep_orphans(session: Session, days: int) -> int:
    """Remove media and export directories older than the window whose row is gone."""
    if not window_active(days):
        return 0
    cutoff = time.time() - days * 86400
    removed = 0
    for root, model in ((MEDIA_ROOT, Scan), (Path(EXPORT_ROOT), Export)):
        entries = _uuid_dirs(root)
        known = _known(session, model, list(entries))
        unknown = [key for key in entries if key not in known]
        if len(unknown) > len(entries) * ORPHAN_MAX_SHARE:
            logger.warning(
                "orphan sweep skipped",
                root=str(root),
                unknown=len(unknown),
                entries=len(entries),
            )
            continue
        aged = _aged({key: entries[key] for key in unknown}, cutoff)
        for path in aged.values():
            shutil.rmtree(path, ignore_errors=True)
            removed += 1
    return removed


def _drop_media(scan_id: UUID) -> int:
    """Remove a scan's screenshots and report the bytes reclaimed."""
    directory = _media_dir(scan_id)
    if not directory.is_dir():
        return 0
    size = sum(f.stat().st_size for f in directory.rglob("*") if f.is_file())
    shutil.rmtree(directory, ignore_errors=True)
    return size


def _forget_media(session: Session, scan_id: UUID) -> None:
    for model in (Subdomain, HttpAsset):
        session.execute(
            update(model)
            .where(model.scan_id == scan_id, model.screenshot_path.isnot(None))
            .values(screenshot_path=None)
        )


def _forget_bodies(session: Session, scan_id: UUID) -> int:
    """Drop the stored bytes."""
    result = session.execute(
        update(HttpAsset)
        .where(HttpAsset.scan_id == scan_id, HttpAsset.response_body.isnot(None))
        .values(response_body=None)
    )
    responses = session.execute(
        delete(EndpointResponse).where(EndpointResponse.scan_id == scan_id)
    )
    return (result.rowcount or 0) + (responses.rowcount or 0)


@dataclass
class EvidencePrune:
    media_removed: int = 0
    media_bytes: int = 0
    bodies_removed: int = 0


def prune_evidence(session: Session, days: int) -> EvidencePrune:
    """Screenshots and response bodies, on their own retention window."""
    out = EvidencePrune()
    if not window_active(days):
        return out
    cutoff = utc_now() - timedelta(days=days)
    held = [
        exists().where(
            HttpAsset.scan_id == Scan.id, HttpAsset.response_body.isnot(None)
        ),
        exists().where(EndpointResponse.scan_id == Scan.id),
    ]
    media = _media_scan_ids()
    if media:
        held.append(Scan.id.in_(media))
    scans = session.execute(
        select(Scan.id)
        .where(
            Scan.status.in_(SCAN_TERMINAL_STATUSES),
            func.coalesce(Scan.completed_at, Scan.created_at) < cutoff,
            or_(*held),
        )
        .order_by(func.coalesce(Scan.completed_at, Scan.created_at).asc())
        .limit(MAX_SCANS_PER_RUN)
    ).scalars()
    for scan_id in scans.all():
        had_media = _media_dir(scan_id).is_dir()
        if had_media:
            out.media_bytes += _drop_media(scan_id)
            _forget_media(session, scan_id)
            out.media_removed += 1
        bodies = _forget_bodies(session, scan_id)
        out.bodies_removed += bodies
        if had_media or bodies:
            session.commit()
    return out


@dataclass
class ScanPrune:
    removed: int = 0
    kept_newest: int = 0
    activity_removed: int = 0
    capped: bool = False


def prune_scans(session: Session, days: int) -> ScanPrune:
    """Delete expired scans."""
    if not window_active(days):
        return ScanPrune()
    expired = _expired_scans(session, days)
    out = ScanPrune(
        kept_newest=_kept_newest(session, days),
        capped=len(expired) > MAX_SCANS_PER_RUN,
    )
    gone: set[UUID] = set()
    for scan_id in expired[:MAX_SCANS_PER_RUN]:
        if scan_id in gone:
            continue
        tree = list(session.execute(scan_tree(scan_id)).scalars())
        exports = list(
            session.execute(select(Export.id).where(Export.scan_id.in_(tree))).scalars()
        )
        removed = session.execute(
            Scan.__table__.delete().where(
                Scan.id == scan_id, Scan.id.not_in(_held_parents(days))
            )
        )
        if not removed.rowcount:
            continue
        trail = session.execute(
            ActivityLog.__table__.delete().where(ActivityLog.scan_id.in_(tree))
        )
        session.commit()
        purge_files(tree, exports)
        gone.update(tree)
        out.activity_removed += trail.rowcount or 0
        out.removed += len(tree)
    return out


def enforce(session: Session) -> RetentionResult:
    settings = _settings(session)
    if settings is None:
        return RetentionResult()

    scan_days = settings.scan_history_retention_days
    shot_days = settings.screenshot_retention_days
    result = RetentionResult(
        windows={"scan_days": scan_days, "screenshot_days": shot_days}
    )

    evidence = prune_evidence(session, shot_days)
    result.media_removed = evidence.media_removed
    result.media_bytes = evidence.media_bytes
    result.bodies_removed = evidence.bodies_removed
    pruned = prune_scans(session, scan_days)
    result.scans_removed = pruned.removed
    result.scans_kept_newest = pruned.kept_newest
    result.activity_removed = pruned.activity_removed
    result.capped = pruned.capped
    result.orphans_removed = sweep_orphans(session, scan_days)

    if (
        result.scans_removed
        or result.media_removed
        or result.bodies_removed
        or result.orphans_removed
    ):
        logger.info(
            "retention enforced",
            scans_removed=result.scans_removed,
            media_removed=result.media_removed,
            media_bytes=result.media_bytes,
            bodies_removed=result.bodies_removed,
            orphans_removed=result.orphans_removed,
            kept_newest=result.scans_kept_newest,
            capped=result.capped,
        )
    return result
