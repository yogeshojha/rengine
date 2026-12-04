from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import ProjectId
from app.api.deps import CurrentUser
from app.api.features import Scanning, ScanSetup
from app.core.database import get_session
from app.services.scan_schedule import ScanScheduleService
from shared.enums.scan_schedule import ScheduleStatus
from shared.models.scan import ScanRead
from shared.models.scan_schedule import (
    ScanScheduleCreate,
    ScanScheduleRead,
    ScanScheduleUpdate,
)

router = APIRouter(prefix="/schedules", tags=["schedules"])


def get_service(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ScanScheduleService:
    return ScanScheduleService(session)


@router.post("", response_model=ScanScheduleRead, status_code=status.HTTP_201_CREATED)
async def create_schedule(
    data: ScanScheduleCreate,
    current_user: CurrentUser,
    service: Annotated[ScanScheduleService, Depends(get_service)],
    project_id: ProjectId,
    _granted: ScanSetup,
):
    return await service.create(
        data=data, project_id=project_id, created_by=current_user.id
    )


@router.get("", response_model=list[ScanScheduleRead])
async def list_schedules(
    _current_user: CurrentUser,
    service: Annotated[ScanScheduleService, Depends(get_service)],
    project_id: ProjectId,
):
    return await service.list_schedules(project_id=project_id)


@router.patch("/{id}", response_model=ScanScheduleRead)
async def update_schedule(
    id: UUID,
    data: ScanScheduleUpdate,
    current_user: CurrentUser,
    service: Annotated[ScanScheduleService, Depends(get_service)],
    project_id: ProjectId,
    _granted: ScanSetup,
):
    return await service.update(
        id=id, project_id=project_id, data=data, actor_id=current_user.id
    )


@router.post("/{id}/pause", response_model=ScanScheduleRead)
async def pause_schedule(
    id: UUID,
    _current_user: CurrentUser,
    service: Annotated[ScanScheduleService, Depends(get_service)],
    project_id: ProjectId,
    _granted: ScanSetup,
):
    return await service.set_status(id, project_id, ScheduleStatus.PAUSED)


@router.post("/{id}/resume", response_model=ScanScheduleRead)
async def resume_schedule(
    id: UUID,
    _current_user: CurrentUser,
    service: Annotated[ScanScheduleService, Depends(get_service)],
    project_id: ProjectId,
    _granted: ScanSetup,
):
    return await service.set_status(id, project_id, ScheduleStatus.ACTIVE)


@router.post("/{id}/run-now", response_model=list[ScanRead])
async def run_schedule_now(
    id: UUID,
    current_user: CurrentUser,
    service: Annotated[ScanScheduleService, Depends(get_service)],
    project_id: ProjectId,
    _granted: Scanning,
):
    return await service.run_now(
        id=id, project_id=project_id, created_by=current_user.id
    )


@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_schedule(
    id: UUID,
    _current_user: CurrentUser,
    service: Annotated[ScanScheduleService, Depends(get_service)],
    project_id: ProjectId,
    _granted: ScanSetup,
):
    await service.delete(id=id, project_id=project_id)
