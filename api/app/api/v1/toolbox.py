import asyncio
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import Access, check_open
from app.api.deps import CurrentUser
from app.api.features import FeatureGate, held_features, require_held
from app.core.database import get_session
from shared.definitions.features import Feature
from shared.definitions.toolbox import (
    RunStatus,
    ToolboxCatalog,
    ToolRunRead,
    ToolRunRequest,
)
from shared.logging import get_logger
from shared.models.user import User
from shared.services.celery_dispatch import dispatch_toolbox_run
from shared.services.project_access import ProjectSet, may_open
from shared.utils.net import redact_url_queries
from toolbox import registry, store
from toolbox.base import ToolContext, ToolError
from toolbox.registry import ToolSpec
from toolbox.runner import complete, fail, validate

logger = get_logger(__name__)

router = APIRouter(prefix="/toolbox", tags=["toolbox"])

INLINE_TIMEOUT = 45
REJECTED_VALUE_CHARS = 200
UNEXPECTED_FAILURE = (
    "The lookup failed with an unexpected error. It is recorded in the api log."
)


Session = Annotated[AsyncSession, Depends(get_session)]


@router.get("/catalog", response_model=ToolboxCatalog)
async def toolbox_catalog(
    request: Request, current_user: CurrentUser, session: Session
):
    return registry.catalog(await held_features(request, session, current_user))


def _opens(access: ProjectSet, run: ToolRunRead) -> bool:
    if not run.project_id:
        return True
    try:
        return may_open(access, uuid.UUID(run.project_id))
    except ValueError:
        return False


@router.get("/runs", response_model=list[ToolRunRead])
async def toolbox_runs(current_user: CurrentUser, access: Access):
    return [
        await store.expire_run(current_user.id, run)
        for run in await store.recent(current_user.id)
        if _opens(access, run)
    ]


@router.get("/runs/{run_id}", response_model=ToolRunRead)
async def toolbox_run(
    current_user: CurrentUser,
    access: Access,
    run_id: Annotated[str, Path()],
):
    run = await store.get(current_user.id, run_id)
    if run is None or not _opens(access, run):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Run expired."
        )
    return await store.expire_run(current_user.id, run)


@router.delete("/runs", status_code=status.HTTP_204_NO_CONTENT)
async def clear_toolbox_runs(current_user: CurrentUser):
    await store.clear(current_user.id)


@router.post("/run", response_model=ToolRunRead)
async def run_tool(
    request: Request,
    body: ToolRunRequest,
    current_user: CurrentUser,
    access: Access,
    session: Session,
    _toolbox: Annotated[None, Depends(FeatureGate(Feature.TOOLBOX))],
):
    project_id = _project_id(body.project_id)
    if project_id is not None:
        check_open(access, project_id)
    spec = registry.get(body.tool)
    if spec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No tool called {body.tool!r}.",
        )
    require_held(await held_features(request, session, current_user), *spec.features)
    await _check_rate(current_user)
    ctx = ToolContext(session=session, project_id=project_id)
    return await _start(spec, body.input, ctx, current_user)


async def _start(
    spec: ToolSpec, payload: dict, ctx: ToolContext, current_user: User
) -> ToolRunRead:
    try:
        args = validate(spec, payload)
    except ToolError as exc:
        kept = _kept_input(spec, payload)
        rejected = store.new_run(
            tool=spec.name,
            title=spec.title,
            label=_first_value(kept) or spec.title,
            payload=kept,
            status=RunStatus.FAILED.value,
        )
        fail(rejected, str(exc))
        await store.save(current_user.id, rejected)
        return rejected

    run = store.new_run(
        tool=spec.name,
        title=spec.title,
        label=spec.tool_cls.label_for(args),
        payload=args.model_dump(mode="json"),
        status=RunStatus.QUEUED.value,
        project_id=ctx.project_id,
    )

    if spec.queued:
        await store.save(current_user.id, run)
        accepted = await asyncio.to_thread(
            dispatch_toolbox_run,
            run_id=run.id,
            user_id=str(current_user.id),
            tool=spec.name,
            payload=run.input,
            project_id=str(ctx.project_id) if ctx.project_id else None,
        )
        if not accepted:
            fail(run, "Run not queued. Check that the worker service is running.")
            await store.save(current_user.id, run)
        return run

    run.status = RunStatus.RUNNING.value
    try:
        outcome = await asyncio.wait_for(
            spec.tool_cls().run(ctx, args), timeout=INLINE_TIMEOUT
        )
        complete(run, outcome)
    except TimeoutError:
        fail(run, f"The lookup did not answer within {INLINE_TIMEOUT} seconds.")
    except ToolError as exc:
        fail(run, str(exc))
    except Exception as exc:
        logger.warning(
            "toolbox run failed",
            tool=spec.name,
            error=redact_url_queries(f"{type(exc).__name__}: {exc}"),
        )
        fail(run, UNEXPECTED_FAILURE)

    await store.save(current_user.id, run)
    return run


async def _check_rate(current_user: User) -> None:
    if not await store.within_rate(current_user.id):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many toolbox runs. Try again in a minute.",
        )


def _kept_input(spec: ToolSpec, payload: dict) -> dict:
    fields = spec.tool_cls.Input.model_fields
    return {
        key: value[:REJECTED_VALUE_CHARS] if isinstance(value, str) else value
        for key, value in payload.items()
        if key in fields and (value is None or isinstance(value, str | int | float))
    }


def _first_value(payload: dict) -> str:
    return next(
        (v.strip() for v in payload.values() if isinstance(v, str) and v.strip()), ""
    )


def _project_id(raw: str | None) -> uuid.UUID | None:
    if not raw:
        return None
    try:
        return uuid.UUID(raw)
    except ValueError:
        return None
