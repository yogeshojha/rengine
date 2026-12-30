from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import Access, require_owned
from app.api.deps import CurrentUser
from app.api.features import Scanning
from app.api.scope import EndpointScope
from app.core.database import get_session
from app.services.endpoint import EndpointService
from app.services.endpoint_structure import EndpointStructureService
from shared.definitions.asset_query import MAX_QUERY_LENGTH
from shared.definitions.endpoints import MAX_HOST_LENGTH
from shared.models.asset_query import (
    QueryCountRequest,
    QueryCounts,
    QueryGroups,
    QueryLeads,
)
from shared.models.endpoint import (
    CoverageRead,
    EndpointDetail,
    EndpointFacets,
    EndpointFilter,
    EndpointPage,
    EndpointSummary,
    EndpointTree,
    GonePage,
    HostBrief,
    HostPage,
    MergedLeafPage,
    ScanStructure,
    VerifyBranchRequest,
    VerifyBranchResponse,
)
from shared.models.scan import Scan
from shared.services.asset_query import lead_cache

router = APIRouter(prefix="/endpoints", tags=["endpoints"])

TreeMode = Literal["host", "merged"]


def get_service(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> EndpointService:
    return EndpointService(session)


async def open_scan(
    session: Annotated[AsyncSession, Depends(get_session)],
    access: Access,
    scan_id: Annotated[UUID, Query(description="Scan ID")],
) -> UUID:
    await require_owned(session, access, Scan, scan_id, "Scan")
    return scan_id


ScanId = Annotated[UUID, Depends(open_scan)]


@router.post("/search", summary="Search endpoints", response_model=EndpointPage)
async def search_endpoints(
    _current_user: CurrentUser,
    service: Annotated[EndpointService, Depends(get_service)],
    scope: EndpointScope,
    body: EndpointFilter,
):
    return await lead_cache.cached(
        service.session,
        name="search:endpoints",
        scans=scope.ids,
        facets=body.model_dump_json(),
        model=EndpointPage,
        build=lambda: service.search(scope, body),
        ttl=lead_cache.SEARCH_TTL_SECONDS,
        live_ttl=None,
    )


@router.post("/search/tabs", response_model=QueryCounts)
async def endpoint_tabs(
    _current_user: CurrentUser,
    service: Annotated[EndpointService, Depends(get_service)],
    scope: EndpointScope,
    body: EndpointFilter,
):
    return await service.tabs(scope, body)


class EndpointCountRequest(QueryCountRequest):
    filter: EndpointFilter | None = None


@router.post(
    "/search/counts",
    summary="Endpoint counts for several queries",
    response_model=QueryCounts,
)
async def endpoint_counts(
    _current_user: CurrentUser,
    service: Annotated[EndpointService, Depends(get_service)],
    scope: EndpointScope,
    body: EndpointCountRequest,
):
    return await service.counts(scope, body.queries, body.filter)


@router.post("/search/leads", response_model=QueryLeads)
async def endpoint_leads(
    _current_user: CurrentUser,
    service: Annotated[EndpointService, Depends(get_service)],
    scope: EndpointScope,
    body: EndpointFilter,
):
    return await service.leads(scope, body)


@router.post(
    "/search/groups", summary="Endpoints grouped by a field", response_model=QueryGroups
)
async def endpoint_groups(
    _current_user: CurrentUser,
    service: Annotated[EndpointService, Depends(get_service)],
    scope: EndpointScope,
    group_by: Annotated[str, Query(description="Group dimension", max_length=40)],
    body: EndpointFilter,
):
    return await service.groups(scope, body, group_by)


@router.post(
    "/tree", summary="Endpoints as a directory tree", response_model=EndpointTree
)
async def endpoint_tree(
    _current_user: CurrentUser,
    service: Annotated[EndpointService, Depends(get_service)],
    scope: EndpointScope,
    body: EndpointFilter,
    mode: Annotated[TreeMode, Query(description="host or merged")] = "host",
):
    return await service.tree(scope, body, mode)


@router.post("/tree/hosts", response_model=HostPage)
async def endpoint_tree_hosts(
    _current_user: CurrentUser,
    service: Annotated[EndpointService, Depends(get_service)],
    scope: EndpointScope,
    body: EndpointFilter,
):
    return await service.hosts(scope, body)


@router.post("/tree/leaves", response_model=MergedLeafPage)
async def endpoint_tree_leaves(
    _current_user: CurrentUser,
    service: Annotated[EndpointService, Depends(get_service)],
    scope: EndpointScope,
    body: EndpointFilter,
):
    return await service.merged_leaves(scope, body)


@router.post("/verify", response_model=VerifyBranchResponse)
async def endpoint_verify_branch(
    _current_user: CurrentUser,
    service: Annotated[EndpointService, Depends(get_service)],
    scan_id: ScanId,
    body: VerifyBranchRequest,
    _granted: Scanning,
):
    return await service.verify_branch(scan_id, body)


@router.post(
    "/gone",
    summary="Endpoints present in earlier scans but absent from this scan",
    response_model=GonePage,
)
async def endpoint_gone(
    _current_user: CurrentUser,
    service: Annotated[EndpointService, Depends(get_service)],
    scan_id: ScanId,
    body: EndpointFilter,
):
    return await service.gone(scan_id, body)


@router.get(
    "/facets",
    summary="Facet values and counts for endpoints",
    response_model=EndpointFacets,
)
async def endpoint_facets(
    _current_user: CurrentUser,
    service: Annotated[EndpointService, Depends(get_service)],
    scope: EndpointScope,
    q: Annotated[
        str | None, Query(description="Query string", max_length=MAX_QUERY_LENGTH)
    ] = None,
):
    return await lead_cache.cached(
        service.session,
        name="facets:endpoints",
        scans=scope.ids,
        facets=q or "",
        model=EndpointFacets,
        build=lambda: service.facets(scope, EndpointFilter(q=q)),
    )


@router.get(
    "/summary",
    summary="Endpoint counts by class and source",
    response_model=EndpointSummary,
)
async def endpoint_summary(
    _current_user: CurrentUser,
    service: Annotated[EndpointService, Depends(get_service)],
    scope: EndpointScope,
    host: Annotated[
        str | None, Query(description="Host name", max_length=MAX_HOST_LENGTH)
    ] = None,
):
    return await lead_cache.cached(
        service.session,
        name="summary:endpoints",
        scans=scope.ids,
        facets=host or "",
        model=EndpointSummary,
        build=lambda: service.summary(scope, host),
    )


@router.get("/host", response_model=HostBrief)
async def endpoint_host_brief(
    _current_user: CurrentUser,
    service: Annotated[EndpointService, Depends(get_service)],
    scope: EndpointScope,
    host: Annotated[str, Query(description="Hostname", max_length=500)],
    hide_static: Annotated[bool, Query(description="Exclude static files")] = True,
):
    return await service.host_brief(scope, host, hide_static)


@router.get("/coverage", response_model=list[CoverageRead])
async def endpoint_coverage(
    _current_user: CurrentUser,
    service: Annotated[EndpointService, Depends(get_service)],
    scan_id: ScanId,
):
    return await service.coverage(scan_id)


@router.get("/structure", response_model=ScanStructure)
async def endpoint_structure(
    _current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    scan_id: ScanId,
):
    return await lead_cache.cached(
        session,
        name="structure",
        scans=(scan_id,),
        facets="",
        model=ScanStructure,
        build=lambda: EndpointStructureService(session).build(scan_id),
    )


@router.get(
    "/{endpoint_id}",
    summary="One endpoint with its response",
    response_model=EndpointDetail,
)
async def get_endpoint(
    _current_user: CurrentUser,
    service: Annotated[EndpointService, Depends(get_service)],
    scan_id: ScanId,
    endpoint_id: Annotated[UUID, Path(description="Endpoint ID")],
):
    row = await service.detail(scan_id, endpoint_id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Endpoint not found."
        )
    return row
