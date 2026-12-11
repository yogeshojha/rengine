"""The one place a tool result becomes a stored run."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from pydantic import ValidationError

from shared.definitions.toolbox import Block, BlockKind, RunStatus, ToolRunRead
from shared.logging import get_logger
from shared.models.user import User
from shared.services.features import refusal_sync
from shared.services.project_access import may_open, member_projects_sync
from shared.utils.datetime import utc_now
from shared.utils.net import redact_url_queries
from shared.utils.text import strip_control
from toolbox.base import ToolContext, ToolError, ToolInput, ToolOutcome
from toolbox.registry import ToolSpec

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

logger = get_logger(__name__)

MAX_ERROR_LENGTH = 400
PROJECT_MISSING = "Project not found."
UNEXPECTED = (
    "The run failed with an unexpected error. It is recorded in the worker log."
)
QUEUE_DEADLINE_SECONDS = 120
RUN_DEADLINE_SECONDS = 420


def validate(spec: ToolSpec, payload: dict) -> ToolInput:
    try:
        return spec.tool_cls.Input.model_validate(payload)
    except ValidationError as exc:
        raise ToolError(_readable(exc)) from exc


def _readable(exc: ValidationError) -> str:
    parts = []
    for error in exc.errors()[:3]:
        field = ".".join(str(p) for p in error.get("loc", ()) if p != "body")
        message = error.get("msg", "is invalid")
        parts.append(f"{field}: {message}" if field else message)
    return ". ".join(parts) or "The input is not valid."


def _elapsed(run: ToolRunRead) -> int:
    start = run.started_at or run.queued_at
    try:
        began = datetime.fromisoformat(start)
    except (TypeError, ValueError):
        return 0
    return max(0, int((utc_now() - began).total_seconds() * 1000))


_SELF_CARRYING = frozenset({BlockKind.HERO.value, BlockKind.IMAGE.value})


def _worth_showing(block: Block) -> bool:
    """An empty block with no empty-state text is not rendered."""
    if block.kind in _SELF_CARRYING:
        return bool(block.headline or block.src)
    if block.facts or block.rows or block.tags or block.text:
        return True
    return bool(block.empty)


def _age(stamp: str | None) -> float:
    try:
        return (utc_now() - datetime.fromisoformat(stamp or "")).total_seconds()
    except (TypeError, ValueError):
        return 0.0


def expire(run: ToolRunRead) -> ToolRunRead:
    """A run past its deadline is recorded as failed."""
    if (
        run.status == RunStatus.QUEUED.value
        and _age(run.queued_at) > QUEUE_DEADLINE_SECONDS
    ):
        return fail(run, "No worker accepted this run.")
    if (
        run.status == RunStatus.RUNNING.value
        and _age(run.started_at) > RUN_DEADLINE_SECONDS
    ):
        return fail(run, "The worker stopped reporting on this run.")
    return run


def complete(run: ToolRunRead, outcome: ToolOutcome) -> ToolRunRead:
    run.status = RunStatus.COMPLETED.value
    run.summary = outcome.summary
    run.blocks = [b for b in outcome.blocks if _worth_showing(b)]
    run.caveats = outcome.caveats
    run.pivot = outcome.pivot
    run.raw = outcome.raw
    run.finished_at = utc_now().isoformat()
    run.duration_ms = _elapsed(run)
    return run


def fail(run: ToolRunRead, message: str) -> ToolRunRead:
    run.status = RunStatus.FAILED.value
    run.error = strip_control(str(message))[:MAX_ERROR_LENGTH] or "The run failed."
    run.finished_at = utc_now().isoformat()
    run.duration_ms = _elapsed(run)
    return run


def _opens(session: Session, user_id: uuid.UUID, project_id: uuid.UUID | None) -> bool:
    user = session.get(User, user_id)
    if user is None or not user.is_active:
        return False
    if project_id is None:
        return True
    return may_open(member_projects_sync(session, user), project_id)


def run_refusal(session: Session, user_id: uuid.UUID, spec: ToolSpec) -> str | None:
    """Why the user may not run the tool, or None."""
    for feature in spec.features:
        refused = refusal_sync(session, user_id, feature)
        if refused:
            return refused
    return None


def run_queued(
    session: Session,
    run: ToolRunRead,
    spec: ToolSpec,
    *,
    user_id: uuid.UUID,
    project_id: uuid.UUID | None,
    payload: dict,
) -> ToolRunRead:
    """Run a queued tool as its caller, checked again at run time."""
    if not _opens(session, user_id, project_id):
        return fail(run, PROJECT_MISSING)
    refused = run_refusal(session, user_id, spec)
    if refused:
        return fail(run, refused)
    ctx = ToolContext(session=session, project_id=project_id)
    try:
        return complete(run, spec.tool_cls().run(ctx, validate(spec, payload)))
    except ToolError as exc:
        return fail(run, str(exc))
    except Exception as exc:
        logger.warning(
            "toolbox run failed",
            tool=spec.name,
            error=redact_url_queries(f"{type(exc).__name__}: {exc}"),
        )
        return fail(run, UNEXPECTED)
