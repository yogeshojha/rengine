"""Where a subject stands outside the scan: bounty program scope and filed issues."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.ask.source import Source
from app.services.program_coverage import ProgramCoverageService
from shared.definitions.ask import MAX_SCOPE_PROGRAMS, MAX_TICKETS, AskPart, FactTone
from shared.definitions.issue_trackers import (
    FILING_STATE_LABELS,
    REMOTE_CATEGORY_LABELS,
    FilingState,
)
from shared.models.issue_tracker import TicketRef
from shared.models.relations import ProgramMatch
from shared.utils.text import counted

STATE_LABELS = FILING_STATE_LABELS | REMOTE_CATEGORY_LABELS


async def programs(session: AsyncSession, host: str | None) -> list[ProgramMatch]:
    """Every program whose scope matches the host, strongest first."""
    if not host:
        return []
    found = await ProgramCoverageService(session).every_for_hosts({host})
    return next(iter(found.values()), [])


def source(
    matches: Sequence[ProgramMatch] = (),
    tickets: Sequence[TicketRef] = (),
    *,
    finding: bool = False,
) -> Source | None:
    if not matches and not tickets:
        return None
    inside = [m for m in matches if m.in_scope]
    paid = [m for m in inside if m.eligible_for_bounty]
    filed = [t for t in tickets if t.state == FilingState.FILED.value]
    states = Counter(t.remote_category or t.state for t in filed)
    unfiled = Counter(t.state for t in tickets if t not in filed)
    out = Source(
        AskPart.STANDING.value,
        "standing",
        label="programs and issues",
        recorded={
            "programs_matched": len(matches),
            "in_scope": len(inside),
            "out_of_scope": len(matches) - len(inside),
            "bounty_eligible": len(paid),
            "max_severity": sorted({m.max_severity for m in inside if m.max_severity}),
            "issues": dict(states),
            "issues_not_filed": dict(unfiled),
        },
    )
    for match in list(matches)[:MAX_SCOPE_PROGRAMS]:
        out.write(
            "program",
            " | ".join(
                part
                for part in (
                    match.platform,
                    match.name or match.handle,
                    f"scope {match.scope_identifier}",
                    "in scope" if match.in_scope else "out of scope",
                    "bounty" if match.eligible_for_bounty else "no bounty",
                )
                if part
            ),
        )
    for ticket in list(tickets)[:MAX_TICKETS]:
        out.write(
            "issue",
            " | ".join(
                part
                for part in (
                    ticket.tracker_name,
                    ticket.external_key,
                    ticket.remote_status or ticket.state,
                )
                if part
            ),
        )
    neutral, risk = (
        (FactTone.UNKNOWN, FactTone.UNKNOWN)
        if finding
        else (FactTone.FOR, FactTone.AGAINST)
    )
    if inside:
        out.fact(
            neutral,
            f"In scope of {counted(len(inside), 'bounty program')}",
            f"{len(paid)} {'pays' if len(paid) == 1 else 'pay'} a bounty for it"
            if paid
            else None,
        )
    elif matches:
        out.fact(
            risk,
            f"Out of scope in {counted(len(matches), 'matching program')}",
        )
    if filed:
        out.fact(
            neutral,
            f"Filed as {counted(len(filed), 'issue')}",
            ", ".join(
                f"{n} {STATE_LABELS.get(state, state).lower()}"
                for state, n in states.most_common()
            ),
        )
    elif unfiled.get(FilingState.FAILED.value):
        out.fact(
            FactTone.UNKNOWN,
            "Issue not filed",
            f"{counted(unfiled[FilingState.FAILED.value], 'filing')} failed",
        )
    return out
