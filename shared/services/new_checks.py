"""Follow-up runs: a target's web assets tested with the checks the library gained."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import exists, func, not_, or_, select, text
from sqlalchemy.orm import Session, aliased

from shared.definitions.new_checks import (
    FOLLOW_UP_STAGES,
    MAX_SEEDS_PER_RUN,
    MAX_TEMPLATE_IDS,
    NEW_CHECKS_KEY,
    run_label,
)
from shared.definitions.notifications import NewChecksResult
from shared.definitions.rescan import ASSET_SEED_STAGE, SeedKind
from shared.definitions.scan_surface import DropReason, SurfaceClass
from shared.definitions.surface import SurfaceDimension
from shared.definitions.vulnerabilities import TemplateOrigin
from shared.enums.scan import SCAN_OPEN_STATUSES, ScanScope, ScanStatus
from shared.logging import get_logger
from shared.models.instance_settings import InstanceSettings
from shared.models.scan import Scan
from shared.models.scan_context import ScanContext
from shared.models.scan_engine import ScanEngine
from shared.models.scan_surface import ScanSurfaceItem
from shared.models.target import Target
from shared.models.vuln_template import VulnTemplate
from shared.models.vulnerability import Vulnerability
from shared.services import locks
from shared.services.asset_query import vuln_suppressed
from shared.services.celery_dispatch import dispatch_scan_run
from shared.services.features import launch_refusal_sync
from shared.services.focused import focused_overrides
from shared.services.launch_plan import AdHocEngine
from shared.services.proxy_resolve import scan_proxy_url
from shared.services.scan_factory import build_scan_row
from shared.services.scan_resolve import merge_engine_context
from shared.services.scan_scope import basis_run
from shared.services.scan_surface import split
from shared.services.vuln_templates import selected_templates
from shared.utils.datetime import utc_now

logger = get_logger(__name__)

_VULN_STAGE = FOLLOW_UP_STAGES[-1]

MONITORING_OWNER = "the account that enabled new template scans"

_BUSY_TARGETS = """
SELECT count(*)
  FROM targets t
 WHERE t.new_checks
   AND EXISTS (
       SELECT 1 FROM scans o
        WHERE o.target_id = t.id AND o.status = ANY(:open)
   )
"""


@dataclass
class SweepResult:
    templates: int = 0
    started: int = 0
    busy: int = 0
    waiting: int = 0
    skipped: int = 0
    failed: int = 0
    refused: int = 0
    refused_targets: list[str] = field(default_factory=list)

    @property
    def targets(self) -> int:
        return self.started


# ---------- reads ----------


def new_templates(
    session: Session, since: datetime, until: datetime
) -> list[tuple[str, datetime]]:
    """Official checks the library gained in the window, oldest first, capped."""
    rows = session.execute(
        select(VulnTemplate.template_id, VulnTemplate.created_at)
        .where(
            VulnTemplate.origin == TemplateOrigin.OFFICIAL.value,
            VulnTemplate.enabled.is_(True),
            VulnTemplate.created_at > since,
            VulnTemplate.created_at <= until,
        )
        .order_by(VulnTemplate.created_at, VulnTemplate.template_id)
        .limit(MAX_TEMPLATE_IDS)
    )
    return [(str(template_id), created_at) for template_id, created_at in rows]


def window_end(rows: list[tuple[str, datetime]], until: datetime) -> datetime:
    """Where the next window starts."""
    if len(rows) >= MAX_TEMPLATE_IDS:
        return rows[-1][1]
    return until


def _in_flight(target_id):
    other = aliased(Scan)
    return exists(
        select(1).where(
            other.target_id == target_id, other.status.in_(SCAN_OPEN_STATUSES)
        )
    )


def covering_scans(session: Session) -> list[Scan]:
    """The latest completed census run of every target that follows new checks."""
    stmt = (
        select(Scan)
        .join(Target, Target.id == Scan.target_id)
        .where(Target.new_checks, basis_run(), not_(_in_flight(Scan.target_id)))
        .distinct(Scan.target_id)
        .order_by(
            Scan.target_id, func.coalesce(Scan.started_at, Scan.created_at).desc()
        )
    )
    scans = session.execute(stmt).scalars().all()
    return sorted(scans, key=lambda s: str(s.target_id))


def waiting_targets(session: Session) -> int:
    """Following targets with no completed census run and no scan in flight."""
    census = aliased(Scan)
    stmt = (
        select(func.count())
        .select_from(Target)
        .where(
            Target.new_checks,
            not_(
                exists(
                    select(1).where(census.target_id == Target.id, basis_run(census))
                )
            ),
            not_(_in_flight(Target.id)),
        )
    )
    return int(session.execute(stmt).scalar() or 0)


def busy_targets(session: Session) -> int:
    count = session.execute(
        text(_BUSY_TARGETS), {"open": list(SCAN_OPEN_STATUSES)}
    ).scalar()
    return int(count or 0)


def seeds_of(session: Session, target_id: uuid.UUID) -> list[dict]:
    """Every web asset the target's completed census runs planned, once each, newest first."""
    seen = func.max(func.coalesce(Scan.started_at, Scan.created_at))
    rows = session.execute(
        select(ScanSurfaceItem.value)
        .join(Scan, Scan.id == ScanSurfaceItem.scan_id)
        .where(
            Scan.target_id == target_id,
            Scan.status == ScanStatus.COMPLETED.value,
            Scan.scope == ScanScope.FULL.value,
            ScanSurfaceItem.class_ == SurfaceClass.ROOT.value,
            or_(
                ScanSurfaceItem.drop_reason.is_(None),
                ScanSurfaceItem.drop_reason == DropReason.COVERED_BY_ORIGIN.value,
            ),
        )
        .group_by(ScanSurfaceItem.value)
        .order_by(seen.desc(), ScanSurfaceItem.value)
        .limit(MAX_SEEDS_PER_RUN)
    )
    return [{"kind": SeedKind.URL.value, "value": str(v)} for (v,) in rows]


# ---------- build ----------


def _setup_of(
    session: Session, target: Target, covering: Scan
) -> tuple[ScanEngine | None, ScanContext | None]:
    """The covering run's engine and context, while they still belong to the project."""
    engine = session.get(ScanEngine, covering.engine_id) if covering.engine_id else None
    if engine is not None and engine.project_id != target.project_id:
        engine = None
    context = (
        session.get(ScanContext, covering.context_id) if covering.context_id else None
    )
    if context is not None and context.project_id != target.project_id:
        context = None
    return engine, context


def owner_of(target: Target, covering: Scan | None) -> uuid.UUID | None:
    """Who a follow-up runs as."""
    if target.new_checks_by is not None or covering is None:
        return target.new_checks_by
    return covering.created_by


def owner_refusal(
    session: Session, target: Target, covering: Scan | None
) -> str | None:
    """Why the follow-up's owner may not start it, or None."""
    owner = owner_of(target, covering)
    if owner is None and covering is None:
        return None
    engine, context = (
        _setup_of(session, target, covering) if covering is not None else (None, None)
    )
    return launch_refusal_sync(
        session,
        owner,
        target.project_id,
        MONITORING_OWNER,
        engine=engine,
        context=context,
    )


def latest_basis(session: Session, target_id: uuid.UUID) -> Scan | None:
    """The target's newest completed census run."""
    return (
        session.execute(
            select(Scan)
            .where(Scan.target_id == target_id, basis_run())
            .order_by(func.coalesce(Scan.started_at, Scan.created_at).desc())
            .limit(1)
        )
        .scalars()
        .first()
    )


def monitoring_refusal(session: Session, target_id: uuid.UUID) -> str | None:
    """Why the target's follow-ups are refused, or None while they run or are off."""
    target = session.get(Target, target_id)
    if target is None or not target.new_checks:
        return None
    return owner_refusal(session, target, latest_basis(session, target_id))


def build_run(
    session: Session,
    *,
    target: Target,
    covering: Scan,
    template_ids: list[str],
) -> Scan | None:
    """A focused run over the target's known web assets with the new checks only."""
    from stages.vulnerability_scan import config as vuln  # noqa: PLC0415

    engine, context = _setup_of(session, target, covering)
    proxy_url = scan_proxy_url(session, context)

    overrides = focused_overrides(FOLLOW_UP_STAGES)
    overrides[_VULN_STAGE] = {
        **(overrides.get(_VULN_STAGE) or {}),
        "enabled": True,
        "template_ids": list(template_ids),
        "custom_templates": [],
    }
    resolved = merge_engine_context(
        engine or AdHocEngine(),
        context,
        target.target_value,
        target.target_type.value,
        proxy_url=proxy_url,
        overrides=overrides,
        intensity=(covering.execution_config or {}).get("intensity"),
    )
    if not resolved.stage(_VULN_STAGE).get("enabled"):
        return None
    selection = vuln.VulnerabilityScanConfig(**resolved.stage(_VULN_STAGE)).selection()
    rows = selected_templates(session, selection)
    count = len(rows) - len(split(rows).unrunnable)
    if count <= 0:
        return None
    seeds = seeds_of(session, target.id)
    if not seeds:
        return None
    resolved.seed_assets = seeds
    resolved.seed_only = True
    resolved.stages[ASSET_SEED_STAGE] = {
        **(resolved.stages.get(ASSET_SEED_STAGE) or {}),
        "enabled": True,
    }
    label = run_label(count)
    scan = build_scan_row(
        resolved=resolved,
        engine=engine if engine is not None else AdHocEngine(name=label),
        context=context,
        target=target,
        project_id=target.project_id,
        created_by=owner_of(target, covering),
        parent_scan_id=covering.id,
        dimension=SurfaceDimension.WEB_ASSETS.value,
    )
    scan.engine_name = label
    scan.execution_config = {**scan.execution_config, NEW_CHECKS_KEY: {"checks": count}}
    session.add(scan)
    session.flush()
    return scan


# ---------- sweep ----------


def sweep(session: Session) -> SweepResult:
    """One follow-up run per following target, for the checks it has not been tested with."""
    with locks.sync_lock(session, locks.NEW_CHECKS_SWEEP) as held:
        if not held:
            logger.info("new checks sweep already running")
            return SweepResult()
        return _sweep(session)


def _sweep(session: Session) -> SweepResult:
    settings = session.execute(select(InstanceSettings).limit(1)).scalars().first()
    result = SweepResult()
    if settings is None:
        return result
    now = utc_now()
    since = settings.new_checks_swept_at
    if since is None:
        settings.new_checks_swept_at = now
        session.commit()
        return result
    arrived = new_templates(session, since, now)
    result.templates = len(arrived)
    if arrived:
        result.busy = busy_targets(session)
        result.waiting = waiting_targets(session)
    windows: dict[datetime, list[tuple[str, datetime]]] = {since: arrived}
    for covering in covering_scans(session):
        target = session.get(Target, covering.target_id)
        if target is None:
            continue
        start = target.new_checks_swept_at or since
        rows = windows.get(start)
        if rows is None:
            rows = windows[start] = new_templates(session, start, now)
        _follow(session, result, target, covering, rows, start, window_end(rows, now))
    settings.new_checks_swept_at = window_end(arrived, now)
    settings.updated_at = now
    session.commit()
    return result


def _follow(
    session: Session,
    result: SweepResult,
    target: Target,
    covering: Scan,
    rows: list[tuple[str, datetime]],
    start: datetime,
    end: datetime,
) -> None:
    """One target's follow-up. The watermark moves once the checks are handed over."""
    if not rows:
        target.new_checks_swept_at = end
        session.commit()
        return
    refused = owner_refusal(session, target, covering)
    if refused:
        result.refused += 1
        result.refused_targets.append(target.target_value)
        logger.warning(
            "new checks run refused",
            target=target.target_value,
            user_id=str(owner_of(target, covering)),
            reason=refused,
        )
        return
    try:
        scan = build_run(
            session,
            target=target,
            covering=covering,
            template_ids=[template_id for template_id, _ in rows],
        )
    except Exception:
        session.rollback()
        result.failed += 1
        logger.warning(
            "new checks run not built", target=target.target_value, exc_info=True
        )
        return
    if scan is None:
        result.skipped += 1
        target.new_checks_swept_at = end
        session.commit()
        return
    target.new_checks_swept_at = end
    session.commit()
    try:
        dispatch_scan_run(str(scan.id), scan.run_epoch)
    except Exception as exc:
        scan.status = ScanStatus.FAILED.value
        scan.error = "Not queued. Check that the worker is running."
        scan.completed_at = utc_now()
        target.new_checks_swept_at = start
        session.commit()
        result.failed += 1
        logger.warning("new checks run not queued", scan=str(scan.id), error=str(exc))
        return
    result.started += 1


# ---------- result ----------


def is_follow_up(scan: Scan) -> bool:
    return bool((scan.execution_config or {}).get(NEW_CHECKS_KEY))


def result_of(session: Session, scan: Scan) -> NewChecksResult:
    """What a follow-up run found, by severity, suppressed findings left out."""
    rows = session.execute(
        select(Vulnerability.severity, func.count())
        .where(Vulnerability.scan_id == scan.id, not_(vuln_suppressed(scan.id)))
        .group_by(Vulnerability.severity)
    ).all()
    by_severity = {str(sev): int(n) for sev, n in rows}
    config = scan.execution_config or {}
    return NewChecksResult(
        scan_id=str(scan.id),
        target=str(config.get("target_value") or ""),
        checks=int((config.get(NEW_CHECKS_KEY) or {}).get("checks") or 0),
        findings=sum(by_severity.values()),
        by_severity=by_severity,
    )


__all__ = [
    "SweepResult",
    "build_run",
    "busy_targets",
    "covering_scans",
    "is_follow_up",
    "latest_basis",
    "monitoring_refusal",
    "new_templates",
    "owner_of",
    "owner_refusal",
    "result_of",
    "seeds_of",
    "sweep",
    "waiting_targets",
    "window_end",
]
