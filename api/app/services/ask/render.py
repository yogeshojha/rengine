"""A web asset's screenshot as recorded values: what it looks like and when it changed."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.ask.source import Source, day
from app.services.subdomain import SubdomainService
from shared.definitions.ask import AskPart, FactTone
from shared.services.asset_query import QueryScope
from shared.utils.text import counted


async def alike(
    session: AsyncSession, scan_id: uuid.UUID, phash: int | None
) -> tuple[int, int]:
    """Other web assets of the scan that render like this hash, and their targets."""
    if phash is None:
        return 0, 0
    counts = await SubdomainService(session).render_counts(
        QueryScope.of(scan_id), {int(phash)}
    )
    rows, targets = counts.get(int(phash), (0, 0))
    return max(0, rows - 1), targets


def source(
    *, captured: bool, others: int = 0, targets: int = 0, over_runs: dict | None = None
) -> Source | None:
    if not captured and not over_runs:
        return None
    recorded = {
        "captured_in_this_run": captured,
        "renders_like_other_web_assets": others,
    }
    if over_runs:
        recorded.update(over_runs)
    out = Source(AskPart.SCREENSHOT.value, "screenshot", recorded=recorded)
    if others:
        out.fact(
            FactTone.FOR,
            f"Renders like {counted(others, 'other web asset')}",
            f"On {counted(targets, 'target')}" if targets > 1 else None,
        )
    if over_runs and over_runs.get("last_changed"):
        out.fact(
            FactTone.FOR,
            f"Screenshot changed on {day(over_runs['last_changed'])}",
            f"{counted(over_runs.get('times_changed') or 1, 'change')} over "
            f"{counted(over_runs.get('census_runs_read') or 0, 'run')}",
        )
    return out
