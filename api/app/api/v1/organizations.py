import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import Access, ProjectSlug, owned, project_by_slug
from app.api.deps import CurrentUser
from app.api.features import TargetEditing
from app.api.result_gates import Deletion
from app.core.database import get_session
from app.services.target_labels import (
    refuse_if_in_use,
    rename,
    target_counts,
)
from shared.definitions.tripwires import ScopeKind
from shared.models.organization import (
    Organization,
    OrganizationCreate,
    OrganizationRead,
    OrganizationUpdate,
)
from shared.models.target import TargetOrganization
from shared.utils.slug import add_with_unique_slug


def _read(org: Organization, counts: dict[uuid.UUID, int]) -> OrganizationRead:
    return OrganizationRead.model_validate(org).model_copy(
        update={"target_count": counts.get(org.id, 0)}
    )


router = APIRouter(
    prefix="/organizations",
    tags=["organizations"],
)


@router.get(
    "", summary="Organizations of a project", response_model=list[OrganizationRead]
)
async def list_organizations(
    _current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    project_id: ProjectSlug,
):
    result = await session.execute(
        select(Organization)
        .where(Organization.project_id == project_id)
        .order_by(Organization.name)
    )
    orgs = result.scalars().all()
    counts = await target_counts(
        session, TargetOrganization.organization_id, [o.id for o in orgs]
    )
    return [_read(o, counts) for o in orgs]


@router.post("", response_model=OrganizationRead, status_code=status.HTTP_201_CREATED)
async def create_organization(
    organization_in: OrganizationCreate,
    current_user: CurrentUser,
    access: Access,
    session: Annotated[AsyncSession, Depends(get_session)],
    _granted: TargetEditing,
):
    project = await project_by_slug(session, access, organization_in.project_slug)
    normalized_name = organization_in.name.strip().lower()

    existing_org = await session.execute(
        select(Organization).where(
            Organization.name == normalized_name,
            Organization.project_id == project.id,
        )
    )
    if existing_org.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An organization with this name exists in this project.",
        )

    organization = Organization(
        name=normalized_name,
        description=organization_in.description,
        project_id=project.id,
        created_by=current_user.id,
    )
    try:
        await add_with_unique_slug(
            session, organization, normalized_name, project_id=project.id
        )
        await session.commit()
    except IntegrityError as e:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An organization with this name exists in this project.",
        ) from e
    await session.refresh(organization)
    return organization


@router.patch("/{organization_id}", response_model=OrganizationRead)
async def update_organization(
    organization_id: uuid.UUID,
    organization_in: OrganizationUpdate,
    _current_user: CurrentUser,
    access: Access,
    session: Annotated[AsyncSession, Depends(get_session)],
    _granted: TargetEditing,
):
    org = await owned(session, access, Organization, organization_id, "Organization")
    if organization_in.name is not None:
        await rename(session, org, organization_in.name, "Organization")
    if "description" in organization_in.model_fields_set:
        org.description = organization_in.description
    try:
        await session.commit()
    except IntegrityError as e:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An organization with this name exists in this project.",
        ) from e
    counts = await target_counts(session, TargetOrganization.organization_id, [org.id])
    return _read(org, counts)


@router.delete("/{organization_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_organization(
    organization_id: uuid.UUID,
    _current_user: CurrentUser,
    access: Access,
    _deletion: Deletion,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    org = await owned(session, access, Organization, organization_id, "Organization")
    await refuse_if_in_use(session, org, ScopeKind.ORGANIZATION)
    await session.delete(org)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
