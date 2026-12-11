"""How the run that recorded a subject was set up."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.ask.source import Source
from shared.definitions.ask import MAX_SETUP_VALUES, AskPart, FactTone
from shared.definitions.compare import RUN_FACETS, FacetKind
from shared.enums.scan_context import AuthType
from shared.models.scan import Scan
from shared.utils.text import counted

NO_AUTH = frozenset({"", AuthType.NONE.value})
MANUAL = "manual"


@dataclass
class Run:
    engine: str | None
    context: str | None
    schedule: str | None
    scope: str
    status: str
    started_at: datetime | None
    config: dict


async def load(session: AsyncSession, scan_id: uuid.UUID) -> Run | None:
    row = (
        await session.execute(
            select(
                Scan.engine_name,
                Scan.context_name,
                Scan.schedule_type,
                Scan.scope,
                Scan.status,
                Scan.started_at,
                Scan.execution_config,
            ).where(Scan.id == scan_id)
        )
    ).first()
    return Run(*row[:6], dict(row[6] or {})) if row else None


def _dig(config: dict, path: str):
    value = config
    for part in path.split("."):
        if not isinstance(value, dict):
            return None
        value = value.get(part)
    return value


def source(run: Run | None, *, finding: bool = False) -> Source | None:
    if run is None:
        return None
    recorded: dict = {
        "scope": run.scope,
        "status": run.status,
        "started": run.started_at,
        "launched_by": run.schedule or MANUAL,
    }
    out = Source(AskPart.SETUP.value, "run", label="run setup", recorded=recorded)
    for facet in RUN_FACETS:
        raw = _dig(run.config, facet.path)
        if facet.kind == FacetKind.MASKED.value:
            recorded[facet.key] = "set" if raw else "none"
        elif facet.kind in {FacetKind.COUNT.value, FacetKind.LIST.value}:
            recorded[facet.key] = len(raw or ())
            if facet.kind == FacetKind.LIST.value and raw:
                out.write(
                    facet.label.lower(),
                    ", ".join(sorted(str(v) for v in raw)[:MAX_SETUP_VALUES]),
                )
        elif isinstance(raw, (str, int, float, bool)) or raw is None:
            recorded[facet.key] = raw
    headers = run.config.get("headers")
    names = sorted(str(name) for name in headers) if isinstance(headers, dict) else []
    auth = str(recorded.get("auth") or "").lower()
    recorded["authenticated"] = auth not in NO_AUTH
    out.write("engine", run.engine)
    out.write("scan context", run.context)
    out.write("extra header names", ", ".join(names[:MAX_SETUP_VALUES]))
    if recorded["authenticated"]:
        out.fact(FactTone.UNKNOWN, "Recorded by an authenticated run", auth)
    elif names:
        out.fact(FactTone.UNKNOWN, f"Run sent {counted(len(names), 'extra header')}")
    elif finding:
        out.fact(FactTone.FOR, "Found without a session")
    if recorded.get("proxy") == "set":
        out.fact(FactTone.UNKNOWN, "Run went through a proxy")
    return out
