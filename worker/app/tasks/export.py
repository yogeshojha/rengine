"""Writing an export, and clearing up after one."""

from __future__ import annotations

import time
import zipfile
from datetime import timedelta
from pathlib import Path
from uuid import UUID

from celery import shared_task
from sqlalchemy import select

from app.database import get_sync_session
from shared.definitions.exports import (
    BUNDLE,
    BUNDLE_EXTENSION,
    BUNDLE_LABEL,
    EXPORT_ROOT,
    FORMAT_EXTENSIONS,
    RETENTION_DAYS,
    STALE_AFTER_SECONDS,
    ExportStatus,
)
from shared.definitions.features import Feature
from shared.definitions.surface import (
    EXPORTABLE_DIMENSIONS,
    SURFACE_LABELS,
    SURFACE_NOUN,
    SurfaceDimension,
)
from shared.enums.notification import NotificationSeverity, NotificationType
from shared.logging import get_logger
from shared.models.export import Export
from shared.services.asset_export import runner, writer
from shared.services.asset_query import QueryScope
from shared.services.asset_query.withheld import withholding
from shared.services.features import refusal_sync
from shared.services.notification_sync import SyncNotificationPublisher
from shared.services.surface_scope_sync import project_scope, target_scope
from shared.utils.datetime import utc_now
from shared.utils.files import purge_dir

logger = get_logger(__name__)

_CLEANUP_BATCH = 500


def _root(export_id: UUID) -> Path:
    path = Path(EXPORT_ROOT) / str(export_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _stem(row: Export) -> str:
    return writer.file_stem(row.dimension, row.subject)


@shared_task(bind=True, name="app.tasks.export.run", max_retries=0)
def run_export(self, export_id: str) -> None:
    session = get_sync_session()
    started = time.monotonic()
    try:
        row = session.get(Export, UUID(export_id))
        if row is None:
            logger.warning("export missing", export_id=export_id)
            return
        row.status = ExportStatus.RUNNING.value
        row.started_at = utc_now()
        row.task_id = self.request.id
        row.progress = 5
        row.step = "Starting"
        row.error = None
        session.commit()

        def progress(percent: int, label: str) -> None:
            row.progress = percent
            row.step = label
            session.commit()

        scope = _scope(session, row)
        now = utc_now()
        directory = _root(row.id)
        withheld = _withheld(session, row)
        with withholding(withheld):
            filename, written, total, capped = _render(
                session, row, scope, now, directory, progress, withheld
            )

        row.filename = filename
        row.masked = withheld
        row.bytes_written = (directory / filename).stat().st_size
        row.row_count = written
        row.total_rows = total
        row.capped = capped
        row.status = ExportStatus.COMPLETED.value
        row.progress = 100
        row.step = "Ready"
        row.completed_at = utc_now()
        row.duration_seconds = round(time.monotonic() - started, 2)
        row.expires_at = utc_now() + timedelta(days=RETENTION_DAYS)
        session.commit()
    except Exception as exc:
        _fail(session, export_id, exc)
    finally:
        session.close()


def _render(session, row, scope, now, directory: Path, progress, withheld) -> tuple:
    if row.dimension == BUNDLE:
        return _write_bundle(session, row, scope, now, directory, progress, withheld)
    extension = FORMAT_EXTENSIONS.get(row.export_format, "csv")
    path = directory / f"{_stem(row)}.{extension}"
    result = runner.run(
        session,
        dimension=row.dimension,
        scope=scope,
        filters=row.filters or {},
        now=now,
        export_format=row.export_format,
        path=path,
        project_id=row.project_id,
        include_evidence=row.include_evidence,
        withheld=withheld,
        on_progress=progress,
    )
    return path.name, result.rows, result.total, result.capped


def _scope(session, row: Export) -> QueryScope:
    """Resolve the scope against today's scans."""
    dimension = (
        SurfaceDimension.WEB_ASSETS.value if row.dimension == BUNDLE else row.dimension
    )
    if row.scan_id is not None:
        return QueryScope((row.scan_id,), project_id=row.project_id)
    if row.target_id is not None:
        return target_scope(session, row.project_id, row.target_id, dimension)
    return project_scope(session, row.project_id, dimension)


def _withheld(session, row: Export) -> bool:
    """True when the requester does not hold Secret values at render time."""
    return refusal_sync(session, row.created_by, Feature.SECRETS) is not None


def _write_bundle(
    session, row, scope, now, directory: Path, progress, withheld: bool
) -> tuple:
    """One file per dimension the scan produced, in one archive."""
    stem = _stem(row)
    archive = directory / f"{stem}.{BUNDLE_EXTENSION}"
    extension = FORMAT_EXTENSIONS.get(row.export_format, "csv")
    written = total = 0
    capped = False
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
        for index, dimension in enumerate(EXPORTABLE_DIMENSIONS):
            progress(
                10 + int(80 * index / len(EXPORTABLE_DIMENSIONS)),
                f"Writing {SURFACE_NOUN[dimension][1]}",
            )
            part = directory / f"{dimension}.{extension}"
            part_scope = (
                scope if row.scan_id else _dimension_scope(session, row, dimension)
            )
            result = runner.run(
                session,
                dimension=dimension,
                scope=part_scope,
                filters={},
                now=now,
                export_format=row.export_format,
                path=part,
                project_id=row.project_id,
                withheld=withheld,
            )
            written += result.rows
            total += result.total
            capped = capped or result.capped
            bundle.write(part, arcname=part.name)
            part.unlink(missing_ok=True)
    return archive.name, written, total, capped


def _dimension_scope(session, row: Export, dimension: str) -> QueryScope:
    if row.target_id is not None:
        return target_scope(session, row.project_id, row.target_id, dimension)
    return project_scope(session, row.project_id, dimension)


def _notify_failed(session, row: Export) -> None:
    label = SURFACE_LABELS.get(row.dimension, BUNDLE_LABEL)
    try:
        SyncNotificationPublisher().publish(
            session,
            NotificationType.SYSTEM,
            NotificationSeverity.ERROR,
            "Export failed",
            f"{label} · {row.subject}. Run the export again.",
            project_id=row.project_id,
        )
    except Exception:
        logger.debug("export notification skipped", exc_info=True)


_FAILED_MESSAGE = "The export did not finish. Run it again."


def _fail(session, export_id: str, exc: Exception) -> None:
    """Record the failure on a rolled-back session."""
    session.rollback()
    logger.warning("export failed", export_id=export_id, error=str(exc), exc_info=True)
    row = session.get(Export, UUID(export_id))
    if row is None:
        return
    row.status = ExportStatus.FAILED.value
    row.error = _FAILED_MESSAGE
    row.step = "Failed"
    row.completed_at = utc_now()
    session.commit()
    _purge(row.id)
    _notify_failed(session, row)


def _purge(export_id: object) -> None:
    try:
        purge_dir(EXPORT_ROOT, export_id)
    except OSError:
        logger.warning("export files not removed", export_id=str(export_id))


@shared_task(name="app.tasks.export.cleanup")
def cleanup() -> int:
    """An expired export keeps its recipe and loses its file."""
    session = get_sync_session()
    try:
        rows = (
            session.execute(
                select(Export)
                .where(
                    Export.status == ExportStatus.COMPLETED.value,
                    Export.expires_at.isnot(None),
                    Export.expires_at <= utc_now(),
                )
                .limit(_CLEANUP_BATCH)
            )
            .scalars()
            .all()
        )
        for row in rows:
            purge_dir(EXPORT_ROOT, row.id)
            row.status = ExportStatus.EXPIRED.value
            row.filename = None
            row.bytes_written = 0
            row.step = "Expired"
        session.commit()
        return len(rows)
    finally:
        session.close()


@shared_task(name="app.tasks.export.reap")
def reap() -> int:
    """Fail exports that stopped without finishing."""
    session = get_sync_session()
    try:
        cutoff = utc_now() - timedelta(seconds=STALE_AFTER_SECONDS)
        rows = (
            session.execute(
                select(Export).where(
                    Export.status.in_(
                        (ExportStatus.QUEUED.value, ExportStatus.RUNNING.value)
                    ),
                    Export.created_at <= cutoff,
                )
            )
            .scalars()
            .all()
        )
        for row in rows:
            row.status = ExportStatus.FAILED.value
            row.step = "Failed"
            row.error = "The export stopped without finishing. Run it again."
            row.completed_at = utc_now()
        session.commit()
        for row in rows:
            _purge(row.id)
        return len(rows)
    finally:
        session.close()
