from datetime import UTC, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import AwareDatetime
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import Access, ProjectId
from app.api.capability import BountyHub, require_capability
from app.api.deps import CurrentUser
from app.api.features import held_features
from app.api.result_gates import Triage
from app.api.scope import TargetFilterDep
from app.core.database import get_session
from app.services.dashboard_activity import DashboardActivityService
from app.services.dashboard_overview import DashboardOverviewService
from app.services.dashboard_review import reviews, update_review
from app.services.dashboard_surface_risk import SurfaceRiskService
from app.services.dashboard_window import DashboardWindowService
from app.services.readiness import ReadinessService
from app.services.target_scope import resolve_targets
from shared.definitions.dashboard import DEFAULT_WINDOW, SERIES_DAYS
from shared.definitions.features import Feature
from shared.definitions.mode_features import CAP_BOUNTY_PROGRAMS
from shared.models.dashboard import (
    BriefingDay,
    DashboardActivity,
    DashboardDiscovery,
    DashboardOverview,
    DashboardPrograms,
    DashboardReadiness,
    DashboardRisk,
    DashboardSurfaceRisk,
    DashboardWindowCounts,
)
from shared.models.dashboard_review import ReviewChange, ReviewEvent
from shared.utils.datetime import utc_now

router = APIRouter(
    prefix="/dashboard",
    tags=["dashboard"],
)


def get_overview_service(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> DashboardOverviewService:
    return DashboardOverviewService(session)


@router.get("/overview", response_model=DashboardOverview)
async def dashboard_overview(
    _current_user: CurrentUser,
    service: Annotated[DashboardOverviewService, Depends(get_overview_service)],
    spec: TargetFilterDep,
    project_id: ProjectId,
    window: Annotated[str, Query(description="Change window")] = DEFAULT_WINDOW,
):
    targets = await resolve_targets(service.session, project_id, spec)
    return await service.overview(project_id=project_id, window=window, targets=targets)


@router.get("/window", response_model=DashboardWindowCounts)
async def dashboard_window(
    _current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    spec: TargetFilterDep,
    project_id: ProjectId,
    window: Annotated[str, Query(description="Change window")] = DEFAULT_WINDOW,
):
    targets = await resolve_targets(session, project_id, spec)
    return await DashboardWindowService(session).counts(project_id, window, targets)


@router.get("/surface-risk", response_model=DashboardSurfaceRisk)
async def dashboard_surface_risk(
    _current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    spec: TargetFilterDep,
    project_id: ProjectId,
):
    targets = await resolve_targets(session, project_id, spec)
    return await SurfaceRiskService(session).rows(project_id, targets)


@router.get("/discovery", response_model=DashboardDiscovery)
async def dashboard_discovery(
    _current_user: CurrentUser,
    service: Annotated[DashboardOverviewService, Depends(get_overview_service)],
    project_id: ProjectId,
):
    return await service.discovery(project_id=project_id)


@router.get("/readiness", response_model=DashboardReadiness)
async def dashboard_readiness(
    _current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    return await ReadinessService(session).readiness()


@router.get("/activity", response_model=DashboardActivity)
async def dashboard_activity(
    request: Request,
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    spec: TargetFilterDep,
    project_id: ProjectId,
    window: Annotated[str, Query(description="Change window")] = DEFAULT_WINDOW,
):
    programs = Feature.BOUNTY_HUB in await held_features(request, session, current_user)
    targets = await resolve_targets(session, project_id, spec)
    return await DashboardActivityService(session).activity(
        project_id, window, programs=programs, targets=targets
    )


@router.get("/programs", response_model=DashboardPrograms)
async def dashboard_programs(
    _current_user: CurrentUser,
    access: Access,
    session: Annotated[AsyncSession, Depends(get_session)],
    project_id: ProjectId,
    _bounty_hub: BountyHub,
    window: Annotated[str, Query(description="Change window")] = DEFAULT_WINDOW,
):
    await require_capability(session, CAP_BOUNTY_PROGRAMS)
    return await DashboardActivityService(session).programs(project_id, window, access)


@router.get("/evidence")
async def dashboard_evidence(
    _current_user: CurrentUser,
    service: Annotated[DashboardOverviewService, Depends(get_overview_service)],
    spec: TargetFilterDep,
    project_id: ProjectId,
    start: AwareDatetime,
    end: AwareDatetime,
    offset: Annotated[int, Query(ge=0, le=2_000_000)] = 0,
) -> BriefingDay:
    start, end = start.astimezone(UTC), end.astimezone(UTC)
    now = utc_now()
    if (
        start > end
        or end > now
        or start.date() < now.date() - timedelta(days=SERIES_DAYS)
    ):
        raise HTTPException(422, "Choose a period in the dashboard history.")
    targets = await resolve_targets(service.session, project_id, spec)
    return await service.evidence(project_id, targets, start, end, offset)


@router.get("/queue")
async def dashboard_queue(
    _current_user: CurrentUser,
    service: Annotated[DashboardOverviewService, Depends(get_overview_service)],
    spec: TargetFilterDep,
    project_id: ProjectId,
    offset: Annotated[int, Query(ge=0, le=2_000_000)],
) -> DashboardRisk:
    targets = await resolve_targets(service.session, project_id, spec)
    return await service.review_page(project_id, targets, offset)


@router.get("/reviews")
async def dashboard_reviews(
    _current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    project_id: ProjectId,
    finding_id: Annotated[list[UUID], Query(min_length=1, max_length=40)],
) -> list[ReviewEvent]:
    return await reviews(session, project_id, finding_id)


@router.get("/reviews/{finding_id}")
async def dashboard_review_history(
    _current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    project_id: ProjectId,
    finding_id: UUID,
    before: Annotated[int | None, Query(ge=1, le=2_147_483_647)] = None,
) -> list[ReviewEvent]:
    return await reviews(session, project_id, [finding_id], history=True, before=before)


@router.post("/reviews/{finding_id}")
async def dashboard_review_change(
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    project_id: ProjectId,
    finding_id: UUID,
    change: ReviewChange,
    _triage: Triage,
) -> ReviewEvent:
    return await update_review(session, project_id, finding_id, current_user, change)
