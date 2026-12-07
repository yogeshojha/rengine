import asyncio
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from fastapi_pagination.ext.sqlalchemy import apaginate
from pydantic import AfterValidator, BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import Access, ProjectId, check_open
from app.api.capability import BountyHub, require_capability
from app.api.deps import CurrentSuperuser, CurrentUser
from app.api.features import FeatureGate
from app.api.pagination import Page
from app.core.database import get_session
from app.services.bounty_program import BountyProgramService
from app.services.watch import WatchService, validate_alert_query
from shared.definitions.bounty_programs import (
    ASSET_TYPES,
    EVENTS,
    MAX_SEVERITIES,
    PLATFORMS,
    PLATFORMS_BY_KEY,
    AssetGroup,
    ProgramState,
    ScopeState,
    SubmissionState,
    SyncInterval,
)
from shared.definitions.bounty_reports import REPORT_STAGE_LABELS, REPORT_STATES
from shared.definitions.features import Feature
from shared.definitions.mode_features import CAP_BOUNTY_PROGRAMS, CAP_PROGRAM_WATCHES
from shared.definitions.watch import MAX_ALERT_QUERY
from shared.models.bounty_program import (
    BountyEventRead,
    BountyImportRequest,
    BountyImportResult,
    BountyProgramDetail,
    BountyProgramRead,
    BountySettingsRead,
    BountySettingsUpdate,
    BountyStatus,
)
from shared.models.watch import (
    StreamStatus,
    WatchCreate,
    WatchEventRead,
    WatchHostCounts,
    WatchHostRead,
    WatchPreview,
    WatchRead,
    WatchUpdate,
)
from shared.services.celery_dispatch import (
    dispatch_bounty_feed_sync,
    dispatch_bounty_program_sync,
    dispatch_bounty_sync,
)
from shared.utils.datetime import normalize_datetime

router = APIRouter(prefix="/bounty-programs", tags=["bounty-programs"])

Importing = Annotated[None, Depends(FeatureGate(Feature.TARGETS))]
Watching = Annotated[None, Depends(FeatureGate(Feature.SCANS, Feature.TARGETS))]


def get_service(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> BountyProgramService:
    return BountyProgramService(session)


ServiceDep = Annotated[BountyProgramService, Depends(get_service)]


def get_watches(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> WatchService:
    return WatchService(session)


WatchDep = Annotated[WatchService, Depends(get_watches)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]
PlatformPath = Annotated[str, Path(description="Bug bounty platform key")]


_OUT_OF_RANGE = "Date is out of range."


def _utc(value: datetime | None) -> datetime | None:
    try:
        return normalize_datetime(value)
    except OverflowError:
        raise ValueError(_OUT_OF_RANGE) from None


Since = Annotated[datetime | None, AfterValidator(_utc)]


@router.get("/vocabulary")
async def vocabulary(_current_user: CurrentUser, _bounty_hub: BountyHub) -> dict:
    """Bounty program vocabulary."""
    return {
        "platforms": [
            {
                "key": p.key,
                "label": p.label,
                "url": p.url,
                "supports_private": p.supports_private,
                "note": p.note,
                "source": p.source,
                "api_provider": p.api_provider,
                "credential": p.credential,
                "tracks_reports": p.tracks_reports,
            }
            for p in PLATFORMS
        ],
        "asset_types": [
            {
                "key": a.key,
                "label": a.label,
                "group": a.group.value,
                "icon": a.icon,
                "note": a.note,
                "targetable": a.targetable,
                "target_type": a.target_type.value if a.target_type else None,
            }
            for a in ASSET_TYPES
        ],
        "asset_groups": [g.value for g in AssetGroup],
        "program_states": [s.value for s in ProgramState],
        "submission_states": [s.value for s in SubmissionState],
        "scope_states": [s.value for s in ScopeState],
        "max_severities": list(MAX_SEVERITIES),
        "events": [
            {
                "kind": e.kind,
                "label": e.label,
                "description": e.description,
                "icon": e.icon,
                "tone": e.tone,
                "actionable": e.actionable,
            }
            for e in EVENTS
        ],
        "sync_intervals": [i.value for i in SyncInterval],
        "report_states": [
            {"key": r.key, "label": r.label, "stage": r.stage.value}
            for r in REPORT_STATES
        ],
        "report_stages": [
            {"key": k, "label": v} for k, v in REPORT_STAGE_LABELS.items()
        ],
    }


@router.get("/events")
async def list_events(
    session: SessionDep,
    service: ServiceDep,
    _current_user: CurrentUser,
    _bounty_hub: BountyHub,
    kind: str | None = Query(None),
) -> Page[BountyEventRead]:
    """Program library events, newest first."""
    await require_capability(session, CAP_BOUNTY_PROGRAMS)
    query = await service.events(kind=kind)
    page = await apaginate(session, query)
    page.items = [BountyProgramService.event_read(r) for r in page.items]
    return page


@router.post("/events/seen")
async def mark_events_seen(
    session: SessionDep,
    service: ServiceDep,
    _bounty_hub: BountyHub,
    _current_user: CurrentSuperuser,
) -> dict:
    """Mark every event seen."""
    await require_capability(session, CAP_BOUNTY_PROGRAMS)
    await service.mark_events_seen()
    return {"ok": True}


@router.get("/settings")
async def read_settings(
    session: SessionDep,
    service: ServiceDep,
    _current_user: CurrentUser,
    _bounty_hub: BountyHub,
) -> BountySettingsRead:
    """Sync interval and alert settings."""
    await require_capability(session, CAP_BOUNTY_PROGRAMS)
    return await service.read_settings()


@router.put("/settings")
async def write_settings(
    session: SessionDep,
    service: ServiceDep,
    _current_user: CurrentSuperuser,
    data: BountySettingsUpdate,
    _bounty_hub: BountyHub,
) -> BountySettingsRead:
    await require_capability(session, CAP_BOUNTY_PROGRAMS)
    return await service.write_settings(data)


@router.get("/status")
async def get_status(
    session: SessionDep,
    service: ServiceDep,
    _current_user: CurrentUser,
    _bounty_hub: BountyHub,
) -> BountyStatus:
    await require_capability(session, CAP_BOUNTY_PROGRAMS)
    return await service.status()


def _not_connected(platform: str | None) -> str:
    spec = PLATFORMS_BY_KEY.get(platform or "")
    if spec and not spec.api_provider:
        return (
            f"{spec.label} has no researcher API. Public programs come from the feed."
        )
    if spec:
        return (
            f"{spec.label} is not connected. Add the {spec.credential} under API keys."
        )
    return "No bug bounty platform is connected. Add a platform API key."


@router.post("/sync")
async def sync(
    session: SessionDep,
    service: ServiceDep,
    _current_user: CurrentSuperuser,
    _bounty_hub: BountyHub,
    platform: str | None = Query(
        None, description="One platform, or every connected one"
    ),
    scopes: bool = Query(True, description="Refresh every program's scope"),
) -> dict:
    """Queue a refresh of the program library."""
    await require_capability(session, CAP_BOUNTY_PROGRAMS)
    if platform:
        BountyProgramService.require_platform(platform)
    counts = await service.platform_counts()
    connected = [
        c for c in counts if c.configured and (not platform or c.platform == platform)
    ]
    if not connected:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=_not_connected(platform),
        )
    return {
        "queued": await asyncio.to_thread(
            dispatch_bounty_sync, scopes=scopes, platform=platform
        )
    }


@router.post("/sync-feed")
async def sync_feed(
    session: SessionDep,
    _current_user: CurrentSuperuser,
    _bounty_hub: BountyHub,
) -> dict:
    """Queue a refresh of the public program feed."""
    await require_capability(session, CAP_BOUNTY_PROGRAMS)
    return {"queued": await asyncio.to_thread(dispatch_bounty_feed_sync)}


@router.get("")
async def list_programs(
    session: SessionDep,
    service: ServiceDep,
    access: Access,
    _current_user: CurrentUser,
    _bounty_hub: BountyHub,
    platform: str | None = Query(None, description="Platform key"),
    platforms: Annotated[list[str] | None, Query()] = None,
    sources: Annotated[list[str] | None, Query()] = None,
    q: str | None = Query(None, max_length=200),
    state: str | None = Query(None, description="public or private"),
    submission: str | None = Query(None, description="open, paused or closed"),
    bounty: bool | None = Query(None),
    bookmarked: bool | None = Query(None),
    joined: bool | None = Query(None, description="Member programs only"),
    scope: str | None = Query(None, description="importable or none"),
    sort: str = Query("age"),
    project_id: Annotated[UUID | None, Query()] = None,
) -> Page[BountyProgramRead]:
    await require_capability(session, CAP_BOUNTY_PROGRAMS)
    if project_id is not None:
        check_open(access, project_id)
    if platform:
        BountyProgramService.require_platform(platform)
    query = service.list_query(
        platform,
        sort=sort,
        platforms=platforms,
        sources=sources,
        q=q,
        state=state,
        submission=submission,
        bounty=bounty,
        bookmarked=bookmarked,
        joined=joined,
        scope=scope,
    )
    page = await apaginate(session, query)
    page.items = await service.to_read(list(page.items), project_id)
    return page


# ---------- watches ----------


class AlertQueryCheck(BaseModel):
    query: str = Field(default="", max_length=MAX_ALERT_QUERY)


@router.post("/watches/validate-query")
async def validate_query(
    body: AlertQueryCheck,
    _current_user: CurrentUser,
    session: SessionDep,
    _bounty_hub: BountyHub,
) -> dict:
    await require_capability(session, CAP_PROGRAM_WATCHES)
    return {"error": validate_alert_query(body.query)}


@router.get("/watches/stream", response_model=StreamStatus)
async def stream_status(
    _current_user: CurrentUser,
    access: Access,
    session: SessionDep,
    _bounty_hub: BountyHub,
) -> StreamStatus:
    await require_capability(session, CAP_PROGRAM_WATCHES)
    return await WatchService(session).stream_status_for(access)


@router.get("/watches", response_model=list[WatchRead])
async def list_watches(
    project_id: ProjectId,
    current_user: CurrentUser,
    watches: WatchDep,
    session: SessionDep,
    _bounty_hub: BountyHub,
) -> list[WatchRead]:
    await require_capability(session, CAP_PROGRAM_WATCHES)
    return await watches.list(project_id, current_user.id)


@router.get("/watches/{watch_id}", response_model=WatchRead)
async def get_watch(
    watch_id: UUID,
    project_id: ProjectId,
    current_user: CurrentUser,
    watches: WatchDep,
    session: SessionDep,
    _bounty_hub: BountyHub,
) -> WatchRead:
    await require_capability(session, CAP_PROGRAM_WATCHES)
    return await watches.get(watch_id, project_id, current_user.id)


@router.patch("/watches/{watch_id}", response_model=WatchRead)
async def update_watch(
    watch_id: UUID,
    project_id: ProjectId,
    data: WatchUpdate,
    current_user: CurrentUser,
    _watching: Watching,
    watches: WatchDep,
    session: SessionDep,
    _bounty_hub: BountyHub,
) -> WatchRead:
    await require_capability(session, CAP_PROGRAM_WATCHES)
    return await watches.update(watch_id, project_id, data, current_user.id)


@router.delete("/watches/{watch_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_watch(
    watch_id: UUID,
    project_id: ProjectId,
    _current_user: CurrentUser,
    watches: WatchDep,
    session: SessionDep,
    _bounty_hub: BountyHub,
) -> None:
    await require_capability(session, CAP_PROGRAM_WATCHES)
    await watches.delete(watch_id, project_id)


@router.post("/watches/{watch_id}/seen")
async def mark_watch_seen(
    watch_id: UUID,
    project_id: ProjectId,
    current_user: CurrentUser,
    watches: WatchDep,
    session: SessionDep,
    _bounty_hub: BountyHub,
) -> dict:
    await require_capability(session, CAP_PROGRAM_WATCHES)
    at = await watches.mark_seen(watch_id, project_id, current_user.id)
    return {"seen_at": at}


@router.get("/watches/{watch_id}/hosts", response_model=Page[WatchHostRead])
async def list_watch_hosts(
    watch_id: UUID,
    project_id: ProjectId,
    _current_user: CurrentUser,
    watches: WatchDep,
    session: SessionDep,
    _bounty_hub: BountyHub,
    state: Annotated[str | None, Query(max_length=32)] = None,
    since: Since = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
) -> Page[WatchHostRead]:
    await require_capability(session, CAP_PROGRAM_WATCHES)
    await watches.ensure(watch_id, project_id)
    return await apaginate(
        session,
        watches.hosts_query(watch_id, state=state, since=since, q=q),
        transformer=lambda rows: [WatchService.host_read(r) for r in rows],
    )


@router.get("/watches/{watch_id}/hosts/counts", response_model=WatchHostCounts)
async def watch_host_counts(
    watch_id: UUID,
    project_id: ProjectId,
    _current_user: CurrentUser,
    watches: WatchDep,
    session: SessionDep,
    _bounty_hub: BountyHub,
    since: Since = None,
) -> WatchHostCounts:
    await require_capability(session, CAP_PROGRAM_WATCHES)
    return await watches.host_counts(watch_id, project_id, since)


@router.post("/watches/{watch_id}/hosts/{host_id}/mute", response_model=WatchHostRead)
async def mute_watch_host(
    watch_id: UUID,
    host_id: UUID,
    project_id: ProjectId,
    _current_user: CurrentUser,
    watches: WatchDep,
    session: SessionDep,
    _bounty_hub: BountyHub,
) -> WatchHostRead:
    await require_capability(session, CAP_PROGRAM_WATCHES)
    return await watches.mute_host(watch_id, host_id, project_id)


@router.get("/watches/{watch_id}/events", response_model=Page[WatchEventRead])
async def list_watch_events(
    watch_id: UUID,
    project_id: ProjectId,
    _current_user: CurrentUser,
    watches: WatchDep,
    session: SessionDep,
    _bounty_hub: BountyHub,
    kind: Annotated[str | None, Query(max_length=32)] = None,
    since: Since = None,
) -> Page[WatchEventRead]:
    await require_capability(session, CAP_PROGRAM_WATCHES)
    await watches.ensure(watch_id, project_id)
    return await apaginate(
        session,
        watches.events_query(watch_id, kind=kind, since=since),
        transformer=lambda rows: [WatchService.event_read(r) for r in rows],
    )


@router.get("/{platform}/{handle}/watch/preview", response_model=WatchPreview)
async def watch_preview(
    platform: PlatformPath,
    handle: str,
    project_id: ProjectId,
    _current_user: CurrentUser,
    watches: WatchDep,
    session: SessionDep,
    _bounty_hub: BountyHub,
) -> WatchPreview:
    await require_capability(session, CAP_PROGRAM_WATCHES)
    return await watches.preview(
        BountyProgramService.require_platform(platform), handle, project_id
    )


@router.post("/{platform}/{handle}/watch", response_model=WatchRead)
async def create_watch(
    platform: PlatformPath,
    handle: str,
    data: WatchCreate,
    current_user: CurrentUser,
    access: Access,
    _watching: Watching,
    watches: WatchDep,
    session: SessionDep,
    _bounty_hub: BountyHub,
) -> WatchRead:
    await require_capability(session, CAP_PROGRAM_WATCHES)
    check_open(access, data.project_id)
    return await watches.create(
        BountyProgramService.require_platform(platform), handle, data, current_user.id
    )


@router.get("/{platform}/{handle}")
async def program_detail(
    session: SessionDep,
    service: ServiceDep,
    access: Access,
    _current_user: CurrentUser,
    platform: PlatformPath,
    handle: str,
    _bounty_hub: BountyHub,
    project_id: Annotated[UUID | None, Query()] = None,
) -> BountyProgramDetail:
    await require_capability(session, CAP_BOUNTY_PROGRAMS)
    if project_id is not None:
        check_open(access, project_id)
    BountyProgramService.require_platform(platform)
    return await service.detail(platform, handle, project_id=project_id)


@router.post("/{platform}/{handle}/sync")
async def sync_program(
    session: SessionDep,
    service: ServiceDep,
    _current_user: CurrentSuperuser,
    platform: PlatformPath,
    handle: str,
    _bounty_hub: BountyHub,
) -> dict:
    """Refresh one program's scope."""
    await require_capability(session, CAP_BOUNTY_PROGRAMS)
    BountyProgramService.require_platform(platform)
    await service.get_program(platform, handle)
    return {
        "queued": await asyncio.to_thread(
            dispatch_bounty_program_sync, handle, platform
        )
    }


@router.post("/{platform}/{handle}/import")
async def import_program(
    session: SessionDep,
    service: ServiceDep,
    current_user: CurrentUser,
    access: Access,
    _importing: Importing,
    platform: PlatformPath,
    handle: str,
    request: BountyImportRequest,
    _bounty_hub: BountyHub,
) -> BountyImportResult:
    """Add the program's scannable assets to a project as targets."""
    await require_capability(session, CAP_BOUNTY_PROGRAMS)
    check_open(access, request.project_id)
    BountyProgramService.require_platform(platform)
    return await service.import_scopes(platform, handle, request, current_user.id)
