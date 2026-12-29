from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi_pagination.ext.sqlalchemy import apaginate
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import (
    Access,
    OptionalProjectSlug,
    ProjectId,
    ProjectSlug,
    require_owned,
)
from app.api.capability import BountyHub
from app.api.deps import CurrentUser
from app.api.features import TargetEditing, held_features, require_features
from app.api.pagination import Page
from app.api.result_gates import Deletion, MayDelete, Triage, deletion_refused
from app.core.database import get_session
from app.services.infostealer import InfostealerService
from app.services.mobile_apps import MobileAppsService
from app.services.program_coverage import ProgramCoverageService
from app.services.target import TargetService
from app.services.target_assets import TargetAssetService
from app.services.target_estate import TargetEstateService
from app.services.target_filters import SignalName, SortDir, SortKey
from app.services.target_relations import TargetRelationService
from app.services.target_scope import require_target
from app.services.target_summary import TargetSummaryService
from shared.definitions.features import Feature
from shared.enums.target import EnrichmentKind
from shared.models import (
    Project,
    TargetBulkCreate,
    TargetBulkCreateResponse,
    TargetCreate,
    TargetImportRequest,
    TargetRead,
    TargetSeedRead,
    TargetSeedResult,
    TargetSeedWrite,
    TargetType,
    TargetUpdate,
    TargetValidationRequest,
    TargetValidationResponse,
)
from shared.models.estate import EstateTriageUpdate, ProjectEstate, TargetEstate
from shared.models.infostealer import TargetInfostealerRead
from shared.models.mobile_app import TargetMobileAppsRead
from shared.models.relations import TargetPrograms, TargetRelations
from shared.models.target import Target, TargetValidationBatch
from shared.models.target_asset import TargetAssetFilter, TargetAssetPage
from shared.models.target_summary import TargetSummaryRead
from shared.schemas.target_detail import (
    EnrichmentRefreshResponse,
    TargetBgpDetailResponse,
    TargetDetailRead,
    TargetDnsDetailResponse,
)
from shared.utils.validation import normalize_target_value, unrecognised_target

router = APIRouter(
    prefix="/targets",
    tags=["targets"],
)


def get_target_service(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> TargetService:
    return TargetService(session)


def get_summary_service(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> TargetSummaryService:
    return TargetSummaryService(session)


def get_asset_service(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> TargetAssetService:
    return TargetAssetService(session)


async def _validated(raw: str, service: TargetService) -> TargetValidationResponse:
    """Validate one target value."""
    value = normalize_target_value(raw)
    target_type = await service.validate_target_value(value)
    return TargetValidationResponse(
        valid=bool(target_type),
        target_type=target_type,
        error=None if target_type else unrecognised_target(raw),
        target_value=value if target_type else raw,
    )


@router.post("/validate", response_model=TargetValidationResponse)
async def validate_target_endpoint(
    request: TargetValidationRequest,
    _current_user: CurrentUser,
    service: Annotated[TargetService, Depends(get_target_service)],
):
    return await _validated(request.target_value, service)


@router.post("/validate/batch", response_model=list[TargetValidationResponse])
async def validate_target_batch(
    request: TargetValidationBatch,
    _current_user: CurrentUser,
    access: Access,
    service: Annotated[TargetService, Depends(get_target_service)],
):
    results = [await _validated(value, service) for value in request.values]
    if request.project_slug:
        existing = await service.existing_targets(
            request.project_slug,
            [r.target_value for r in results if r.valid],
            access=access,
        )
        for result in results:
            result.target_id = existing.get(result.target_value)
    return results


@router.get("/estate", response_model=ProjectEstate)
async def get_project_estate(
    _current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    project_id: ProjectId,
):
    """Domains the project's targets point at that are not targets."""
    return await TargetEstateService(session).for_project(project_id)


@router.patch("/estate/triage", response_model=dict[str, int])
async def triage_estate(
    _current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    body: EstateTriageUpdate,
    project_id: ProjectId,
    _triage: Triage,
):
    """Set the review state of candidate targets."""
    updated = await TargetEstateService(session).triage(
        project_id, body.domains, body.state.value
    )
    return {"updated": updated}


@router.get("/counts", response_model=dict[str, int])
async def get_target_counts(
    _current_user: CurrentUser,
    service: Annotated[TargetService, Depends(get_target_service)],
    project_id: ProjectSlug,
    search: Annotated[str | None, Query(max_length=200)] = None,
    organization_ids: Annotated[list[UUID] | None, Query()] = None,
    tag_ids: Annotated[list[UUID] | None, Query()] = None,
    signal: Annotated[SignalName | None, Query()] = None,
):
    return await service.get_target_counts(
        project_id,
        search=search,
        organization_ids=organization_ids,
        tag_ids=tag_ids,
        signal=signal,
    )


class TargetStatsResponse(BaseModel):
    total: int
    expiring: int
    attention: int
    awaiting: int
    enriched: int
    monitored: int
    unscanned: int = 0
    stale: int = 0
    critical: int = 0
    high: int = 0
    medium: int = 0


@router.get("/stats", response_model=TargetStatsResponse)
async def get_target_stats(
    _current_user: CurrentUser,
    service: Annotated[TargetService, Depends(get_target_service)],
    project_id: ProjectSlug,
    search: Annotated[
        str | None,
        Query(description="Search by target value or display name", max_length=200),
    ] = None,
    organization_ids: Annotated[
        list[UUID] | None, Query(description="Filter by organization IDs")
    ] = None,
    tag_ids: Annotated[
        list[UUID] | None, Query(description="Filter by tag IDs")
    ] = None,
    target_type: Annotated[
        TargetType | None, Query(description="Filter by target type")
    ] = None,
):
    return await service.get_target_stats(
        project_id=project_id,
        search=search,
        organization_ids=organization_ids,
        tag_ids=tag_ids,
        target_type=target_type,
    )


@router.get("/ids", response_model=list[UUID])
async def list_matching_target_ids(
    _current_user: CurrentUser,
    service: Annotated[TargetService, Depends(get_target_service)],
    project_id: ProjectSlug,
    search: Annotated[str | None, Query(max_length=200)] = None,
    organization_ids: Annotated[list[UUID] | None, Query()] = None,
    tag_ids: Annotated[list[UUID] | None, Query()] = None,
    target_type: Annotated[TargetType | None, Query()] = None,
    signal: Annotated[SignalName | None, Query()] = None,
):
    return await service.get_matching_target_ids(
        project_id=project_id,
        search=search,
        organization_ids=organization_ids,
        tag_ids=tag_ids,
        target_type=target_type,
        signal=signal,
    )


MAX_BULK_TARGET_IDS = 10000
MAX_BULK_NAMES = 100


class BulkEnrichRequest(BaseModel):
    target_ids: list[UUID] = Field(..., min_length=1, max_length=MAX_BULK_TARGET_IDS)
    kind: EnrichmentKind


class BulkTagRequest(BaseModel):
    target_ids: list[UUID] = Field(..., min_length=1, max_length=MAX_BULK_TARGET_IDS)
    tag_names: list[str] = Field(..., min_length=1, max_length=MAX_BULK_NAMES)


class BulkOrgRequest(BaseModel):
    target_ids: list[UUID] = Field(..., min_length=1, max_length=MAX_BULK_TARGET_IDS)
    organization_names: list[str] = Field(..., min_length=1, max_length=MAX_BULK_NAMES)


@router.post("/enrich/bulk", response_model=dict[str, int])
async def bulk_enrich_targets(
    request: BulkEnrichRequest,
    _current_user: CurrentUser,
    access: Access,
    service: Annotated[TargetService, Depends(get_target_service)],
    _granted: TargetEditing,
):
    queued = await service.bulk_enrich(request.target_ids, request.kind, access=access)
    return {"queued": queued}


@router.post("/tags/bulk", summary="Add tags to targets", response_model=dict[str, int])
async def bulk_add_tags(
    request: BulkTagRequest,
    current_user: CurrentUser,
    access: Access,
    service: Annotated[TargetService, Depends(get_target_service)],
    _granted: TargetEditing,
):
    updated = await service.bulk_add_tags(
        request.target_ids, request.tag_names, current_user.id, access=access
    )
    return {"updated": updated}


@router.post("/organizations/bulk", response_model=dict[str, int])
async def bulk_add_organizations(
    request: BulkOrgRequest,
    current_user: CurrentUser,
    access: Access,
    service: Annotated[TargetService, Depends(get_target_service)],
    _granted: TargetEditing,
):
    updated = await service.bulk_add_organizations(
        request.target_ids, request.organization_names, current_user.id, access=access
    )
    return {"updated": updated}


@router.get("/search", response_model=Page[TargetRead])
async def search_targets_by_value(
    _current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    service: Annotated[TargetService, Depends(get_target_service)],
    target_value: Annotated[str, Query(description="Target value")],
    projects: OptionalProjectSlug,
):
    query = await service.search_targets_by_value(
        target_value=target_value,
        projects=projects,
    )

    return await apaginate(
        session,
        query,
        transformer=lambda items: [service._to_target_read(t) for t in items],
    )


@router.get("", summary="Targets of a project", response_model=Page[TargetRead])
async def list_targets(
    _current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    service: Annotated[TargetService, Depends(get_target_service)],
    projects: OptionalProjectSlug,
    search: Annotated[
        str | None,
        Query(description="Search by target value or display name", max_length=200),
    ] = None,
    organization_ids: Annotated[
        list[UUID] | None, Query(description="Filter by organization IDs")
    ] = None,
    tag_ids: Annotated[
        list[UUID] | None, Query(description="Filter by tag IDs")
    ] = None,
    target_type: Annotated[
        TargetType | None, Query(description="Filter by target type")
    ] = None,
    signal: Annotated[
        SignalName | None,
        Query(description="Filter by signal"),
    ] = None,
    sort_by: Annotated[SortKey, Query(description="Sort field")] = "updated",
    sort_dir: Annotated[SortDir, Query(description="Sort direction")] = "desc",
):
    query = await service.list_targets(
        projects=projects,
        search=search,
        organization_ids=organization_ids,
        tag_ids=tag_ids,
        target_type=target_type,
        signal=signal,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )

    return await apaginate(
        session,
        query,
        transformer=lambda items: [service._to_target_read(t) for t in items],
    )


@router.post(
    "",
    summary="Add a target",
    response_model=TargetRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_target(
    target_in: TargetCreate,
    current_user: CurrentUser,
    access: Access,
    service: Annotated[TargetService, Depends(get_target_service)],
    _granted: TargetEditing,
):
    return await service.create_target(target_in, current_user.id, access=access)


@router.post(
    "/bulk",
    summary="Add targets",
    response_model=TargetBulkCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def bulk_create_targets(
    bulk_in: TargetBulkCreate,
    current_user: CurrentUser,
    access: Access,
    service: Annotated[TargetService, Depends(get_target_service)],
    _granted: TargetEditing,
):
    return await service.bulk_create_targets(bulk_in, current_user.id, access=access)


@router.post(
    "/import/json",
    response_model=TargetBulkCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def import_targets_json(
    import_request: TargetImportRequest,
    current_user: CurrentUser,
    access: Access,
    service: Annotated[TargetService, Depends(get_target_service)],
    _granted: TargetEditing,
):
    return await service.import_targets_structured(
        import_request, current_user.id, access=access
    )


@router.post(
    "/import/csv",
    response_model=TargetBulkCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def import_targets_csv(
    project_id: ProjectSlug,
    file: Annotated[UploadFile, File(...)],
    current_user: CurrentUser,
    service: Annotated[TargetService, Depends(get_target_service)],
    _granted: TargetEditing,
    organization_names: Annotated[
        list[str] | None,
        Form(description="Organizations added to every imported target."),
    ] = None,
    tag_names: Annotated[
        list[str] | None, Form(description="Tags added to every imported target.")
    ] = None,
):
    project = await service.session.get(Project, project_id)
    return await service.import_targets_csv(
        project, file, current_user.id, organization_names, tag_names
    )


@router.get(
    "/{target_id}/detail",
    summary="One target with its WHOIS, DNS and BGP records",
    response_model=TargetDetailRead,
)
async def get_target_detail(
    target_id: str,
    _current_user: CurrentUser,
    access: Access,
    service: Annotated[TargetService, Depends(get_target_service)],
):
    return await service.get_target_detail(target_id, access=access)


@router.get(
    "/{target_id}/summary",
    summary="Counts and coverage of a target by dimension",
    response_model=TargetSummaryRead,
)
async def get_target_summary(
    target_id: UUID,
    _current_user: CurrentUser,
    access: Access,
    service: Annotated[TargetSummaryService, Depends(get_summary_service)],
    project_id: ProjectId,
):
    await require_target(service.session, project_id, target_id)
    return await service.summary(
        target_id=target_id, project_id=project_id, access=access
    )


@router.post("/{target_id}/assets", response_model=TargetAssetPage)
async def search_target_assets(
    target_id: UUID,
    body: TargetAssetFilter,
    _current_user: CurrentUser,
    service: Annotated[TargetAssetService, Depends(get_asset_service)],
    project_id: ProjectId,
):
    await require_target(service.session, project_id, target_id)
    return await service.page(project_id=project_id, target_id=target_id, f=body)


@router.get("/{target_id}/dns", response_model=TargetDnsDetailResponse)
async def get_target_dns(
    target_id: str,
    _current_user: CurrentUser,
    access: Access,
    service: Annotated[TargetService, Depends(get_target_service)],
):
    return await service.get_target_dns(target_id, access=access)


@router.get("/{target_id}/relations", response_model=TargetRelations)
async def get_target_relations(
    target_id: UUID,
    _current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    project_id: ProjectId,
):
    """Other targets in the project shown to be the same estate."""
    await require_target(session, project_id, target_id)
    return await TargetRelationService(session).for_target(project_id, target_id)


@router.get("/{target_id}/estate", response_model=TargetEstate)
async def get_target_estate(
    request: Request,
    target_id: UUID,
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    project_id: ProjectId,
    scan_id: Annotated[UUID | None, Query(description="Scan ID")] = None,
):
    """Domains this target points at, providers it runs on, targets it shares with."""
    await require_target(session, project_id, target_id, scan_id)
    with_programs = Feature.BOUNTY_HUB in await held_features(
        request, session, current_user
    )
    return await TargetEstateService(session).cached_for_target(
        project_id, target_id, scan_id, with_programs=with_programs
    )


@router.get("/{target_id}/programs", response_model=TargetPrograms)
async def get_target_programs(
    target_id: UUID,
    _current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    project_id: ProjectId,
    _bounty_hub: BountyHub,
):
    """Bounty programs whose scope covers this target."""
    await require_target(session, project_id, target_id)
    return await ProgramCoverageService(session).for_target(project_id, target_id)


@router.get("/{target_id}/bgp", response_model=TargetBgpDetailResponse)
async def get_target_bgp(
    target_id: str,
    _current_user: CurrentUser,
    access: Access,
    service: Annotated[TargetService, Depends(get_target_service)],
):
    return await service.get_target_bgp(target_id, access=access)


@router.post("/{target_id}/dns/refresh", response_model=EnrichmentRefreshResponse)
async def refresh_target_dns(
    target_id: str,
    _current_user: CurrentUser,
    access: Access,
    service: Annotated[TargetService, Depends(get_target_service)],
    _granted: TargetEditing,
):
    return await service.refresh_target_dns(target_id, access=access)


@router.post("/{target_id}/whois/refresh", response_model=EnrichmentRefreshResponse)
async def refresh_target_whois(
    target_id: str,
    _current_user: CurrentUser,
    access: Access,
    service: Annotated[TargetService, Depends(get_target_service)],
    _granted: TargetEditing,
):
    return await service.refresh_target_whois(target_id, access=access)


@router.post(
    "/{target_id}/infostealer/refresh", response_model=EnrichmentRefreshResponse
)
async def refresh_target_infostealer(
    target_id: str,
    _current_user: CurrentUser,
    access: Access,
    service: Annotated[TargetService, Depends(get_target_service)],
    _granted: TargetEditing,
):
    return await service.refresh_target_infostealer(target_id, access=access)


@router.get("/{target_id}/infostealer", response_model=TargetInfostealerRead)
async def get_target_infostealer(
    target_id: UUID,
    _current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    access: Access,
    scan_id: Annotated[UUID | None, Query(description="Scan ID")] = None,
):
    await require_owned(session, access, Target, target_id, "Target")
    report = await InfostealerService(session).report(target_id, scan_id)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Infostealer report not found.",
        )
    return report


@router.post(
    "/{target_id}/mobile-apps/refresh", response_model=EnrichmentRefreshResponse
)
async def refresh_target_mobile_apps(
    target_id: str,
    _current_user: CurrentUser,
    access: Access,
    service: Annotated[TargetService, Depends(get_target_service)],
    _granted: TargetEditing,
):
    return await service.refresh_target_mobile_apps(target_id, access=access)


@router.get("/{target_id}/mobile-apps", response_model=TargetMobileAppsRead)
async def get_target_mobile_apps(
    target_id: UUID,
    _current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    access: Access,
):
    await require_owned(session, access, Target, target_id, "Target")
    report = await MobileAppsService(session).report(target_id)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Mobile apps not found.",
        )
    return report


@router.post("/{target_id}/bgp/refresh", response_model=EnrichmentRefreshResponse)
async def refresh_target_bgp(
    target_id: str,
    _current_user: CurrentUser,
    access: Access,
    service: Annotated[TargetService, Depends(get_target_service)],
    _granted: TargetEditing,
):
    return await service.refresh_target_bgp(target_id, access=access)


@router.get("/{target_id}/seeds", response_model=list[TargetSeedRead])
async def list_target_seeds(
    target_id: str,
    _current_user: CurrentUser,
    access: Access,
    service: Annotated[TargetService, Depends(get_target_service)],
):
    return await service.list_seeds(target_id, access=access)


@router.put("/{target_id}/seeds", response_model=TargetSeedResult)
async def write_target_seeds(
    target_id: str,
    body: TargetSeedWrite,
    may_delete: MayDelete,
    _current_user: CurrentUser,
    access: Access,
    service: Annotated[TargetService, Depends(get_target_service)],
    _granted: TargetEditing,
):
    if body.replace and not may_delete:
        raise deletion_refused()
    return await service.write_seeds(target_id, body, access=access)


@router.delete("/{target_id}/seeds/{seed_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_target_seed(
    target_id: str,
    seed_id: UUID,
    _current_user: CurrentUser,
    access: Access,
    _deletion: Deletion,
    service: Annotated[TargetService, Depends(get_target_service)],
):
    await service.delete_seed(target_id, seed_id, access=access)


@router.get("/{target_id}", summary="One target", response_model=TargetRead)
async def get_target(
    target_id: str,
    _current_user: CurrentUser,
    access: Access,
    service: Annotated[TargetService, Depends(get_target_service)],
):
    return await service.get_target(target_id, access=access)


@router.patch("/{target_id}", summary="Update a target", response_model=TargetRead)
async def update_target(
    target_id: str,
    target_in: TargetUpdate,
    current_user: CurrentUser,
    access: Access,
    service: Annotated[TargetService, Depends(get_target_service)],
    _granted: TargetEditing,
    request: Request,
):
    if target_in.new_checks:
        await require_features(request, service.session, current_user, Feature.SCANS)
    return await service.update_target(
        target_id, target_in, current_user.id, access=access
    )


@router.delete(
    "/{target_id}",
    summary="Remove a target and its scans",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_target(
    target_id: str,
    _current_user: CurrentUser,
    access: Access,
    _deletion: Deletion,
    service: Annotated[TargetService, Depends(get_target_service)],
):
    await service.delete_target(target_id, access=access)
