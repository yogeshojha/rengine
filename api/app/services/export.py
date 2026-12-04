from __future__ import annotations

import asyncio
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy import func, select

from app.core.validation_errors import validation_detail
from shared.definitions.exports import (
    BUNDLE,
    BUNDLE_LABEL,
    EXPORT_FORMATS,
    EXPORT_ROOT,
    LIVE_STATUSES,
    MAX_RUNNING_PER_PROJECT,
    ExportScope,
    ExportStatus,
)
from shared.definitions.features import SECRETS_MASKED
from shared.definitions.surface import EXPORTABLE_DIMENSIONS, SURFACE_LABELS
from shared.models.export import Export, ExportCreate, ExportRead
from shared.models.project import Project
from shared.models.scan import Scan
from shared.models.target import Target
from shared.services.asset_export.columns import holds_secret_values
from shared.services.asset_query import QueryScope, QuerySyntaxError
from shared.services.celery_dispatch import dispatch_export
from shared.services.surface_query import for_dimension
from shared.utils.datetime import utc_now
from shared.utils.files import purge_dir
from shared.utils.text import scrub

MAX_LIST = 100
_NOT_QUEUED = "Export not queued. Check that the redis and worker services are running."


def _invalid_filter(field: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail=validation_detail(
            ["body", "filters"], f"Export filter {field} is not valid."
        ),
    )


def _refused_field(filters: dict) -> str | None:
    """The first filter postgres would refuse, if any."""
    return next((str(k) for k, v in filters.items() if scrub({k: v}) != {k: v}), None)


def _check_filters(dimension: str, filters: dict, project_id: UUID) -> None:
    query = for_dimension(dimension)
    if refused := _refused_field(filters or {}):
        raise _invalid_filter(scrub(refused))
    try:
        f = query.filter_model.model_validate(filters or {})
    except ValidationError as exc:
        field = ".".join(str(part) for part in exc.errors()[0]["loc"]) or "filters"
        raise _invalid_filter(field) from None
    try:
        query.filtered(
            QueryScope((uuid4(),), project_id=project_id),
            f,
            utc_now(),
            project_id=project_id,
        )
    except QuerySyntaxError:
        field = "q"
        raise _invalid_filter(field) from None


class ExportService:
    def __init__(self, session) -> None:
        self.session = session

    async def create(
        self, data: ExportCreate, project_id: UUID, created_by: UUID | None
    ) -> ExportRead:
        if data.dimension != BUNDLE and data.dimension not in EXPORTABLE_DIMENSIONS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"'{data.dimension}' cannot be exported.",
            )
        if data.export_format not in EXPORT_FORMATS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"'{data.export_format}' is not an export format.",
            )
        if data.dimension != BUNDLE:
            _check_filters(data.dimension, data.filters, project_id)
        await self._check_capacity(project_id)
        scope, subject = await self._subject(data, project_id)

        row = Export(
            project_id=project_id,
            created_by=created_by,
            dimension=data.dimension,
            scope=scope,
            scan_id=data.scan_id,
            target_id=data.target_id,
            subject=subject,
            query=(data.filters or {}).get("q") or "",
            filters=data.filters or {},
            export_format=data.export_format,
            include_evidence=data.include_evidence,
        )
        self.session.add(row)
        await self.session.commit()
        await self.session.refresh(row)
        await self._dispatch(row)
        return self._read(row)

    async def rerun(self, export_id: UUID, project_id: UUID) -> ExportRead:
        """Run the export's recipe again."""
        original = await self._get(export_id, project_id)
        await self._check_capacity(project_id)
        row = Export(
            project_id=project_id,
            created_by=original.created_by,
            dimension=original.dimension,
            scope=original.scope,
            scan_id=original.scan_id,
            target_id=original.target_id,
            subject=original.subject,
            query=original.query,
            filters=original.filters,
            export_format=original.export_format,
            include_evidence=original.include_evidence,
        )
        self.session.add(row)
        await self.session.commit()
        await self.session.refresh(row)
        await self._dispatch(row)
        return self._read(row)

    async def _dispatch(self, row: Export) -> None:
        if await asyncio.to_thread(dispatch_export, str(row.id)):
            return
        row.status = ExportStatus.FAILED.value
        row.step = "Failed"
        row.error = _NOT_QUEUED
        row.completed_at = utc_now()
        await self.session.commit()

    async def list(
        self,
        project_id: UUID,
        scan_id: UUID | None = None,
        target_id: UUID | None = None,
    ) -> list[ExportRead]:
        statement = select(Export).where(Export.project_id == project_id)
        if scan_id is not None:
            statement = statement.where(Export.scan_id == scan_id)
        elif target_id is not None:
            statement = statement.where(Export.target_id == target_id)
        rows = (
            await self.session.execute(
                statement.order_by(Export.created_at.desc()).limit(MAX_LIST)
            )
        ).scalars()
        return [self._read(row) for row in rows]

    async def get(self, export_id: UUID, project_id: UUID) -> ExportRead:
        return self._read(await self._get(export_id, project_id))

    async def delete(self, export_id: UUID, project_id: UUID) -> None:
        row = await self._get(export_id, project_id)
        purge_dir(EXPORT_ROOT, row.id)
        await self.session.delete(row)
        await self.session.commit()

    async def file_path(
        self, export_id: UUID, project_id: UUID, *, withheld: bool = False
    ) -> tuple[Path, str]:
        """The file, refused to a viewer without Secret values when it holds them unmasked."""
        row = await self._get(export_id, project_id)
        if (
            withheld
            and not row.masked
            and holds_secret_values(row.dimension, evidence=row.include_evidence)
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail=SECRETS_MASKED
            )
        if row.status != ExportStatus.COMPLETED.value or not row.filename:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="The export has no file. Run it again.",
            )
        path = _resolve(row.id, row.filename)
        if path is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="The export has no file. Run it again.",
            )
        return path, row.filename

    async def _check_capacity(self, project_id: UUID) -> None:
        running = (
            await self.session.execute(
                select(func.count())
                .select_from(Export)
                .where(
                    Export.project_id == project_id,
                    Export.status.in_(LIVE_STATUSES),
                )
            )
        ).scalar_one()
        if running >= MAX_RUNNING_PER_PROJECT:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"{running} exports are running. Wait for one to finish.",
            )

    async def _subject(self, data: ExportCreate, project_id: UUID) -> tuple[str, str]:
        label = SURFACE_LABELS.get(data.dimension, BUNDLE_LABEL)
        if data.scan_id is not None:
            scan = await self.session.get(Scan, data.scan_id)
            if scan is None or scan.project_id != project_id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Scan not found."
                )
            target = await self.session.get(Target, scan.target_id)
            return ExportScope.SCAN.value, target.target_value if target else label
        if data.target_id is not None:
            target = await self.session.get(Target, data.target_id)
            if target is None or target.project_id != project_id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Target not found."
                )
            return ExportScope.TARGET.value, target.target_value
        project = await self.session.get(Project, project_id)
        return ExportScope.PROJECT.value, project.name if project else label

    async def _get(self, export_id: UUID, project_id: UUID) -> Export:
        row = await self.session.get(Export, export_id)
        if row is None or row.project_id != project_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Export not found."
            )
        return row

    @staticmethod
    def _read(row: Export) -> ExportRead:
        return ExportRead.model_validate(row, from_attributes=True)


def _resolve(export_id: UUID, filename: str) -> Path | None:
    """Resolve the export's file under the export root."""
    root = Path(EXPORT_ROOT).resolve()
    path = (root / str(export_id) / filename).resolve()
    if not path.is_relative_to(root) or not path.exists():
        return None
    return path
