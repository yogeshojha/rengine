from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Request, status
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import ProjectId
from app.api.deps import CurrentSuperuser, CurrentUser
from app.api.features import FeatureGate, held_features
from app.core.database import get_session
from app.services.report import ReportService
from shared.definitions.features import Feature
from shared.definitions.reports import FORMAT_MEDIA_TYPES, ReportFormat
from shared.models.report import (
    ReportCatalog,
    ReportCreate,
    ReportDefaults,
    ReportEstimate,
    ReportFontRead,
    ReportFontUpload,
    ReportRead,
    ReportTemplateCreate,
    ReportTemplateRead,
    ReportTemplateUpdate,
    ReportThemeRead,
    ReportThemeUpload,
)

router = APIRouter(prefix="/reports", tags=["reports"])

Session = Annotated[AsyncSession, Depends(get_session)]
Reporting = Annotated[None, Depends(FeatureGate(Feature.REPORTING))]


@router.get("/catalog", response_model=ReportCatalog)
async def report_catalog(_current_user: CurrentUser, session: Session):
    return await ReportService(session).catalog()


@router.get("/themes/{slug}/source", response_model=str)
async def theme_source(
    _current_user: CurrentUser,
    session: Session,
    slug: Annotated[str, Path(description="Theme key")],
):
    return await ReportService(session).theme_source(slug)


@router.post(
    "/themes", response_model=ReportThemeRead, status_code=status.HTTP_201_CREATED
)
async def upload_theme(
    current_user: CurrentSuperuser, session: Session, body: ReportThemeUpload
):
    return await ReportService(session).upload_theme(body.content, current_user.id)


@router.delete("/themes/{slug}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_theme(
    _admin: CurrentSuperuser,
    session: Session,
    slug: Annotated[str, Path(description="Theme key")],
):
    await ReportService(session).delete_theme(slug)


@router.post(
    "/fonts", response_model=ReportFontRead, status_code=status.HTTP_201_CREATED
)
async def upload_font(
    current_user: CurrentSuperuser, session: Session, body: ReportFontUpload
):
    return await ReportService(session).upload_font(body, current_user.id)


@router.delete("/fonts/{slug}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_font(
    _admin: CurrentSuperuser,
    session: Session,
    slug: Annotated[str, Path(description="Typeface key")],
):
    await ReportService(session).delete_font(slug)


@router.get("/defaults", response_model=ReportDefaults)
async def report_defaults(_current_user: CurrentUser, session: Session):
    return await ReportService(session).defaults()


@router.put("/defaults", response_model=ReportDefaults)
async def set_report_defaults(
    _admin: CurrentSuperuser, session: Session, body: ReportDefaults
):
    return await ReportService(session).set_defaults(body)


@router.get("/templates", response_model=list[ReportTemplateRead])
async def list_templates(
    _current_user: CurrentUser,
    session: Session,
    project_id: ProjectId,
    _reporting: Reporting,
):
    return await ReportService(session).templates(project_id)


@router.post(
    "/templates", response_model=ReportTemplateRead, status_code=status.HTTP_201_CREATED
)
async def create_template(
    current_user: CurrentUser,
    session: Session,
    body: ReportTemplateCreate,
    project_id: ProjectId,
    _reporting: Reporting,
):
    return await ReportService(session).create_template(
        body, project_id, current_user.id
    )


@router.patch("/templates/{template_id}", response_model=ReportTemplateRead)
async def update_template(
    _current_user: CurrentUser,
    session: Session,
    template_id: Annotated[UUID, Path(description="Template")],
    body: ReportTemplateUpdate,
    project_id: ProjectId,
    _reporting: Reporting,
):
    return await ReportService(session).update_template(template_id, project_id, body)


@router.delete("/templates/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_template(
    _current_user: CurrentUser,
    session: Session,
    template_id: Annotated[UUID, Path(description="Template")],
    project_id: ProjectId,
    _reporting: Reporting,
):
    await ReportService(session).delete_template(template_id, project_id)


@router.post("/estimate", response_model=ReportEstimate)
async def estimate_report(
    _current_user: CurrentUser,
    session: Session,
    body: ReportCreate,
    project_id: ProjectId,
    _reporting: Reporting,
):
    return await ReportService(session).estimate(body, project_id)


@router.get("", response_model=list[ReportRead])
async def list_reports(
    _current_user: CurrentUser,
    session: Session,
    project_id: ProjectId,
):
    return await ReportService(session).list(project_id)


@router.post("", response_model=ReportRead, status_code=status.HTTP_202_ACCEPTED)
async def create_report(
    request: Request,
    current_user: CurrentUser,
    session: Session,
    body: ReportCreate,
    project_id: ProjectId,
    _reporting: Reporting,
):
    held = await held_features(request, session, current_user)
    return await ReportService(session).create(
        body, project_id, current_user.id, narrate=Feature.AI in held
    )


@router.get("/{report_id}", response_model=ReportRead)
async def get_report(
    _current_user: CurrentUser,
    session: Session,
    report_id: Annotated[UUID, Path(description="Report")],
    project_id: ProjectId,
):
    service = ReportService(session)
    return service.to_read(await service.get(report_id, project_id))


@router.post(
    "/{report_id}/retry",
    response_model=ReportRead,
    status_code=status.HTTP_202_ACCEPTED,
)
async def retry_report(
    request: Request,
    current_user: CurrentUser,
    session: Session,
    report_id: Annotated[UUID, Path(description="Report")],
    project_id: ProjectId,
    _reporting: Reporting,
):
    held = await held_features(request, session, current_user)
    return await ReportService(session).retry(
        report_id, project_id, narrate=Feature.AI in held
    )


@router.get("/{report_id}/download")
async def download_report(
    _current_user: CurrentUser,
    session: Session,
    report_id: Annotated[UUID, Path(description="Report")],
    project_id: ProjectId,
    _reporting: Reporting,
    format: Annotated[
        str, Query(description="Rendered format")
    ] = ReportFormat.PDF.value,
):
    service = ReportService(session)
    report = await service.get(report_id, project_id)
    path, filename = service.file_path(report, format)
    return FileResponse(
        path,
        media_type=FORMAT_MEDIA_TYPES.get(format, "application/octet-stream"),
        filename=filename,
    )


@router.get("/{report_id}/preview")
async def preview_report(
    _current_user: CurrentUser,
    session: Session,
    report_id: Annotated[UUID, Path(description="Report")],
    project_id: ProjectId,
    _reporting: Reporting,
):
    service = ReportService(session)
    report = await service.get(report_id, project_id)
    path, filename = service.file_path(report, ReportFormat.PDF.value)
    return FileResponse(
        path,
        media_type=FORMAT_MEDIA_TYPES[ReportFormat.PDF.value],
        headers={
            "Content-Disposition": f'inline; filename="{quote(filename)}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete("/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_report(
    _current_user: CurrentUser,
    session: Session,
    report_id: Annotated[UUID, Path(description="Report")],
    project_id: ProjectId,
    _reporting: Reporting,
):
    await ReportService(session).delete(report_id, project_id)
