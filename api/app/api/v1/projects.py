from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import Access, not_found
from app.api.deps import CurrentSuperuser, CurrentUser, key_owner
from app.core.database import get_session
from app.services.scan_engine import ScanEngineService
from shared.logging import get_logger
from shared.models.project import Project, ProjectCreate, ProjectRead, ProjectRename
from shared.models.target import Target
from shared.services.project_access import (
    add_member,
    may_create_projects,
    opened_projects,
)
from shared.utils.slug import add_with_unique_slug

logger = get_logger(__name__)

router = APIRouter(
    prefix="/projects",
    tags=["projects"],
)


@router.get("", summary="Projects this account opens", response_model=list[ProjectRead])
async def list_projects(
    _current_user: CurrentUser,
    access: Access,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    target_count = (
        select(func.count())
        .select_from(Target)
        .where(Target.project_id == Project.id)
        .scalar_subquery()
    )
    result = await session.execute(
        opened_projects(access).add_columns(target_count).order_by(Project.created_at)
    )
    return [
        ProjectRead.model_validate(project, update={"target_count": count})
        for project, count in result
    ]


@router.patch("/{project_id}", summary="Rename a project", response_model=ProjectRead)
async def rename_project(
    project_id: UUID,
    change: ProjectRename,
    current_user: CurrentSuperuser,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    project = await session.get(Project, project_id)
    if not project or not project.is_active:
        raise not_found()
    # Bookmarks and saved project selections use the original slug.
    project.name = change.name
    count = await session.scalar(
        select(func.count()).select_from(Target).where(Target.project_id == project_id)
    )
    await session.commit()
    await session.refresh(project)
    logger.info("project renamed", project=str(project_id), by=str(current_user.id))
    return ProjectRead.model_validate(project, update={"target_count": count})


@router.post(
    "",
    summary="Create a project",
    response_model=ProjectRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_project(
    project_in: ProjectCreate,
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    request: Request,
):
    owner = key_owner(request) or current_user
    if not may_create_projects(owner):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account cannot create projects.",
        )
    project = Project(
        name=project_in.name,
        description=project_in.description,
        label=project_in.label,
        created_by=current_user.id,
    )
    await add_with_unique_slug(
        session, project, project_in.name, opaque=not owner.is_superuser
    )
    await add_member(session, project.id, current_user.id, current_user.id)
    await ScanEngineService(session).ensure_builtin(project.id, current_user.id)
    await session.commit()
    await session.refresh(project)
    logger.info("project created", project=str(project.id), by=str(current_user.id))
    return ProjectRead.model_validate(project, update={"target_count": 0})
