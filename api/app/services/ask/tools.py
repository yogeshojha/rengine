"""The read-only tools the agent may call, and how a result reaches it."""

from __future__ import annotations

import json
import time
import uuid
from typing import Any

from mcp import registry, server, telemetry
from mcp.capabilities import Capability
from mcp.context import TokenIdentity, ToolContext
from mcp.errors import McpError
from shared.definitions.ask import ASK_CLIENT, TOOL_TEXT_CHARS, TraceStatus
from shared.definitions.asset_query import VULN_QUERY
from shared.definitions.surface import SurfaceDimension
from shared.models.ask import TraceStep
from shared.models.user import User
from shared.services.ai.agent import AgentTool
from shared.services.asset_query import QuerySyntaxError
from shared.services.asset_query.parser import tokenize
from shared.services.features import effective
from shared.services.tool_output import hide_extracted as _hide_extracted
from shared.services.tool_output import reads_secret_values, scrub

EXCLUDED = frozenset({"list_projects"})
EXTRACTED_QUERY_FIELD = "extracted"
COUNT_KEYS = ("total", "count", "occurrences", "matched")
MAX_DETAIL = 200
SECRETS_REFUSED = "Secret values are not read through Ask."
FREE_TEXT_REFUSED = (
    "Free text in a findings query also searches extracted values. Name a field."
)
NOT_OFFERED = "The tool is not available in Ask."
NO_THREAD = "The tool call is not tied to an Ask thread."


def identity_for(
    user: User,
    project_id: Any,
    target_id: uuid.UUID | None = None,
    *,
    targets: frozenset[uuid.UUID] | None = None,
    mode: str | None = None,
) -> TokenIdentity:
    if targets is None and target_id:
        targets = frozenset({target_id})
    return TokenIdentity(
        id=user.id,
        name=ASK_CLIENT,
        project_id=project_id,
        capabilities=frozenset({Capability.READ.value}),
        issued_by=user.id,
        targets=targets,
        features=frozenset(f.value for f in effective(user, mode)),
    )


def offered(features: frozenset[str] | None = None) -> list[registry.ToolSpec]:
    return [
        spec
        for spec in registry.specs_for({Capability.READ.value}, features)
        if spec.name not in EXCLUDED
    ]


def agent_tools(features: frozenset[str] | None = None) -> list[AgentTool]:
    return [
        AgentTool(spec.name, spec.description, spec.schema)
        for spec in offered(features)
    ]


def label(name: str) -> str:
    spec = registry.get(name)
    return spec.title if spec else name


def rows_in(data: Any) -> int | None:
    if isinstance(data, list):
        return len(data)
    if isinstance(data, dict):
        for key in COUNT_KEYS:
            if isinstance(data.get(key), int):
                return data[key]
        for value in data.values():
            if isinstance(value, list):
                return len(value)
    return None


def _finding_query_refusal(query: object) -> str | None:
    """Why a findings query could read extracted values, or None."""
    if not isinstance(query, str) or not query.strip():
        return None
    try:
        tokens = tokenize(query, VULN_QUERY)
    except QuerySyntaxError:
        return SECRETS_REFUSED
    if any(t.field == EXTRACTED_QUERY_FIELD for t in tokens):
        return SECRETS_REFUSED
    if any(t.kind == "TERM" for t in tokens):
        return FREE_TEXT_REFUSED
    return None


def refusal(name: str, args: dict) -> str | None:
    """Why Ask refuses a tool call that could read secret values, or None."""
    dimension = args.get("dimension")
    if dimension == SurfaceDimension.VULNERABILITIES.value:
        if args.get("group_by") == EXTRACTED_QUERY_FIELD:
            return SECRETS_REFUSED
        return _finding_query_refusal(args.get("query"))
    if reads_secret_values(name, args):
        return SECRETS_REFUSED
    return None


def reads_secrets(name: str, args: dict) -> bool:
    return refusal(name, args) is not None


def hide_extracted(name: str, payload: dict) -> dict:
    """Replace extracted values a credential check found, and every compared one."""
    if isinstance(payload.get("data"), dict):
        payload["data"] = _hide_extracted(name, payload["data"])
    return payload


def _text(name: str, payload: dict) -> str:
    text = json.dumps(hide_extracted(name, scrub(payload)), indent=2, default=str)
    if len(text) > TOOL_TEXT_CHARS:
        text = f"{text[:TOOL_TEXT_CHARS]}\nTruncated."
    return text


def _failed(name: str, started: float, detail: str, args: dict) -> TraceStep:
    return TraceStep(
        tool=name,
        label=label(name),
        status=TraceStatus.FAILED.value,
        ms=int((time.monotonic() - started) * 1000),
        detail=detail[:MAX_DETAIL],
        args=telemetry.phrase_args(args),
    )


async def call(ctx: ToolContext, name: str, args: dict) -> tuple[str, TraceStep]:
    started = time.monotonic()
    if name not in {spec.name for spec in offered()}:
        return NOT_OFFERED, _failed(name, started, NOT_OFFERED, args)
    if refused := refusal(name, args):
        return refused, _failed(name, started, refused, args)
    if ctx.token.targets is None:
        return NO_THREAD, _failed(name, started, NO_THREAD, args)
    try:
        result = await server.invoke(ctx, name, args)
    except McpError as exc:
        return exc.message, _failed(name, started, exc.message, args)
    except Exception as exc:
        await ctx.session.rollback()
        message = server.failed(label(name), exc)
        return message, _failed(name, started, message, args)
    return _text(name, result.payload()), TraceStep(
        tool=name,
        label=label(name),
        status=TraceStatus.DONE.value,
        rows=rows_in(result.data),
        pivot=result.pivot,
        ms=int((time.monotonic() - started) * 1000),
        args=telemetry.phrase_args(args),
    )
