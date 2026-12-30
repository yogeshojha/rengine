from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import ProjectId, check_open, project_of
from app.api.deps import CurrentUser
from app.api.result_gates import SecretsMasked, Triage
from app.api.scope import VulnScope
from app.core.database import get_session
from app.core.validation_errors import validation_detail
from app.services.finding_timeline import FindingTimelineService
from app.services.vulnerability import VulnerabilityService, withhold_findings
from shared.definitions.vulnerabilities import VULN_STATES
from shared.models.asset_query import (
    QueryCountRequest,
    QueryCounts,
    QueryGroups,
    QueryLeads,
)
from shared.models.scan import Scan
from shared.models.timeline import FindingTimelineFilter, FindingTimelineResult
from shared.models.vulnerability import (
    BulkTriageResult,
    BulkTriageUpdate,
    CoverageRead,
    IssuePage,
    ScanVulnerabilities,
    TriageResult,
    TriageUpdate,
    VulnerabilityFacets,
    VulnerabilityFilter,
    VulnerabilityPage,
    VulnerabilityRead,
)
from shared.services.asset_query import lead_cache

router = APIRouter(prefix="/vulnerabilities", tags=["vulnerabilities"])


def get_service(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> VulnerabilityService:
    return VulnerabilityService(session)


def _check_state(state: str) -> None:
    if state not in VULN_STATES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=validation_detail(
                ["body", "state"],
                f"Unknown review state '{state}'. Expected one of "
                f"{', '.join(sorted(VULN_STATES))}.",
            ),
        )


@router.post("/search", summary="Search findings", response_model=VulnerabilityPage)
async def search_vulnerabilities(
    _current_user: CurrentUser,
    service: Annotated[VulnerabilityService, Depends(get_service)],
    scope: VulnScope,
    masked: SecretsMasked,
    body: VulnerabilityFilter,
):
    page = await lead_cache.cached(
        service.session,
        name="search:vulnerabilities",
        scans=scope.ids,
        facets=body.model_dump_json(),
        model=VulnerabilityPage,
        build=lambda: service.search(scope, body),
        ttl=lead_cache.SEARCH_TTL_SECONDS,
        live_ttl=None,
    )
    if masked:
        await withhold_findings(service.session, page.items)
    return page


@router.post(
    "/search/issues",
    summary="Findings grouped by template or rule ID",
    response_model=IssuePage,
)
async def search_issues(
    _current_user: CurrentUser,
    service: Annotated[VulnerabilityService, Depends(get_service)],
    scope: VulnScope,
    body: VulnerabilityFilter,
):
    return await service.issues(scope, body)


@router.post("/search/tabs", response_model=QueryCounts)
async def vulnerability_tabs(
    _current_user: CurrentUser,
    service: Annotated[VulnerabilityService, Depends(get_service)],
    scope: VulnScope,
    body: VulnerabilityFilter,
):
    return await service.tabs(scope, body)


class VulnerabilityCountRequest(QueryCountRequest):
    filter: VulnerabilityFilter | None = None


@router.post(
    "/search/counts",
    summary="Finding counts for several queries",
    response_model=QueryCounts,
)
async def vulnerability_counts(
    _current_user: CurrentUser,
    service: Annotated[VulnerabilityService, Depends(get_service)],
    scope: VulnScope,
    body: VulnerabilityCountRequest,
):
    return await service.counts(scope, body.queries, body.filter)


@router.post("/search/leads", response_model=QueryLeads)
async def vulnerability_leads(
    _current_user: CurrentUser,
    service: Annotated[VulnerabilityService, Depends(get_service)],
    scope: VulnScope,
    body: VulnerabilityFilter,
):
    return await service.leads(scope, body)


@router.post(
    "/search/groups", summary="Findings grouped by a field", response_model=QueryGroups
)
async def vulnerability_groups(
    _current_user: CurrentUser,
    service: Annotated[VulnerabilityService, Depends(get_service)],
    scope: VulnScope,
    group_by: Annotated[str, Query(description="Group dimension key", max_length=40)],
    body: VulnerabilityFilter,
):
    return await service.groups(scope, body, group_by)


@router.post("/timeline", response_model=FindingTimelineResult)
async def finding_timeline(
    _current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    body: FindingTimelineFilter,
    project_id: ProjectId,
    masked: SecretsMasked,
    scan_id: Annotated[UUID, Query(description="Scan ID")],
):
    check_open(
        frozenset({project_id}), await project_of(session, Scan, scan_id), "Scan"
    )
    service = FindingTimelineService(session)
    result = await lead_cache.cached(
        session,
        name="timeline:findings",
        scans=(scan_id,),
        facets=f"{project_id}|{body.model_dump_json()}",
        model=FindingTimelineResult,
        build=lambda: service.search(project_id, scan_id, body),
        ttl=lead_cache.SEARCH_TTL_SECONDS,
        live_ttl=None,
    )
    if masked:
        await withhold_findings(session, [item.finding for item in result.items])
    return result


@router.get(
    "/facets",
    summary="Facet values and counts for findings",
    response_model=VulnerabilityFacets,
)
async def vulnerability_facets(
    _current_user: CurrentUser,
    service: Annotated[VulnerabilityService, Depends(get_service)],
    scope: VulnScope,
):
    return await lead_cache.cached(
        service.session,
        name="facets:vulnerabilities",
        scans=scope.ids,
        facets="",
        model=VulnerabilityFacets,
        build=lambda: service.facets(scope),
    )


@router.get(
    "/overview",
    summary="Finding counts by severity",
    response_model=ScanVulnerabilities,
)
async def vulnerability_overview(
    _current_user: CurrentUser,
    service: Annotated[VulnerabilityService, Depends(get_service)],
    scope: VulnScope,
):
    return await lead_cache.cached(
        service.session,
        name="overview:vulnerabilities",
        scans=scope.ids,
        facets="",
        model=ScanVulnerabilities,
        build=lambda: service.overview(scope),
    )


@router.get(
    "/coverage",
    summary="Vulnerability scan coverage by tier",
    response_model=list[CoverageRead],
)
async def vulnerability_coverage(
    _current_user: CurrentUser,
    service: Annotated[VulnerabilityService, Depends(get_service)],
    scope: VulnScope,
):
    return await service.coverage(scope)


@router.get(
    "/{vulnerability_id}",
    summary="One finding with its request and response",
    response_model=VulnerabilityRead,
)
async def get_vulnerability(
    _current_user: CurrentUser,
    service: Annotated[VulnerabilityService, Depends(get_service)],
    vulnerability_id: Annotated[UUID, Path(description="Vulnerability ID")],
    scope: VulnScope,
    masked: SecretsMasked,
):
    found = await service.get(scope, vulnerability_id)
    if found is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Finding not found."
        )
    if masked:
        await withhold_findings(service.session, [found])
    return found


@router.post(
    "/triage/bulk",
    summary="Set the triage state of several findings",
    response_model=BulkTriageResult,
)
async def triage_many(
    current_user: CurrentUser,
    service: Annotated[VulnerabilityService, Depends(get_service)],
    scope: VulnScope,
    _triage: Triage,
    body: BulkTriageUpdate,
):
    _check_state(body.state)
    return await service.triage_many(scope, body, current_user.id)


@router.patch(
    "/triage/{fingerprint}",
    summary="Set the triage state of a finding",
    response_model=TriageResult,
)
async def triage_vulnerability(
    current_user: CurrentUser,
    service: Annotated[VulnerabilityService, Depends(get_service)],
    fingerprint: Annotated[str, Path(description="Finding fingerprint", max_length=64)],
    scope: VulnScope,
    _triage: Triage,
    body: TriageUpdate,
):
    _check_state(body.state)
    result = await service.triage(scope, fingerprint, body, current_user.id)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Finding not found."
        )
    return result
