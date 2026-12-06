"""A subject across the census runs of its target."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import func, select

from app.services.ask.source import Source, day
from app.services.finding_timeline import FindingTimelineService
from app.services.render_timeline import RenderTimelineService
from app.services.timeline import TimelineService
from shared.definitions.ask import (
    MAX_HISTORY_CHANGES,
    MAX_HISTORY_RUNS,
    AskPart,
    FactTone,
)
from shared.definitions.timeline import (
    CAPTURED_STATES,
    PRESENT_STATES,
    FindingState,
    RenderState,
    TimelineFlag,
)
from shared.enums.scan import SCAN_TERMINAL_STATUSES
from shared.models.scan import Scan
from shared.models.software import SoftwareCve
from shared.models.timeline import FindingTimelineFilter, RenderFilter, TimelineFilter
from shared.services.scan_scope import census_only, staged_census
from shared.utils.text import counted

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

LABEL = "history"
_STARTED = func.coalesce(Scan.started_at, Scan.created_at)
MIN_RUNS = 2
_UNTESTED = frozenset({FindingState.NOT_TESTED.value, FindingState.UNOBSERVED.value})


async def anchor(session: AsyncSession, target_id: uuid.UUID) -> uuid.UUID | None:
    """The target's newest settled census run that started a stage."""
    return await session.scalar(
        select(Scan.id)
        .where(
            Scan.target_id == target_id,
            staged_census(),
            Scan.status.in_(SCAN_TERMINAL_STATUSES),
        )
        .order_by(_STARTED.desc())
        .limit(1)
    )


def _host_query(name: str) -> str | None:
    return None if '"' in name or "\\" in name else f'host="{name}"'


def _runs(scans, states: list[str], extra=None) -> list[dict]:
    rows = []
    for index, (scan, state) in enumerate(zip(scans, states, strict=False)):
        row = {
            "run_started": scan.started_at.date() if scan.started_at else None,
            "state": state,
        }
        if extra:
            row.update(extra(index))
        rows.append(row)
    return rows


def _moved(rows: list[dict]) -> list[dict]:
    """The runs where a row differs from the one before it, and the last."""
    kept = [
        row
        for index, row in enumerate(rows)
        if index == 0 or row["state"] != rows[index - 1]["state"] or row.get("changed")
    ]
    if rows and rows[-1] not in kept:
        kept.append(rows[-1])
    return kept[-MAX_HISTORY_CHANGES:]


async def finding(
    session: AsyncSession,
    *,
    project_id: uuid.UUID,
    target_id: uuid.UUID,
    template_id: str,
    host: str | None,
    fingerprint: str,
) -> Source | None:
    scan_id = await anchor(session, target_id)
    if scan_id is None or not host or not template_id:
        return None
    result = await FindingTimelineService(session).search(
        project_id,
        scan_id,
        FindingTimelineFilter(
            templates=[template_id], hosts=[host], window=MAX_HISTORY_RUNS
        ),
    )
    life = next((i for i in result.items if i.finding.fingerprint == fingerprint), None)
    if result.error or life is None or len(result.scans) < MIN_RUNS:
        return None
    states = [cell.state for cell in life.cells]
    found = sum(state in PRESENT_STATES for state in states)
    absent = states.count(FindingState.FIXED.value)
    untested = sum(state in _UNTESTED for state in states)
    out = Source(
        AskPart.HISTORY.value,
        LABEL,
        recorded={
            "census_runs_read": len(result.scans),
            "first_found": life.first_seen_at,
            "state_at_latest_run": life.state,
            "open_days": life.open_days,
            "runs_found": found,
            "runs_tested_and_absent": absent,
            "runs_not_tested": untested,
            "absent_since": life.fixed_at,
            "times_came_back": life.regressions,
            "came_back_on": life.returned_at,
            "by_run": _moved(_runs(result.scans, states)),
        },
    )
    if life.regressions:
        out.fact(
            FactTone.FOR,
            f"Came back {counted(life.regressions, 'time')} after a run did not find it",
            f"Found again on {day(life.returned_at)}" if life.returned_at else None,
        )
    if found > 1:
        out.fact(
            FactTone.FOR,
            f"Found in {found} of {found + absent} runs that tested for it",
            f"First found on {day(life.first_seen_at)}" if life.first_seen_at else None,
        )
    if life.state == FindingState.FIXED.value:
        out.fact(
            FactTone.AGAINST,
            "Latest run tested for it and did not find it",
            day(life.fixed_at) or None,
        )
    elif life.state in _UNTESTED:
        out.fact(FactTone.UNKNOWN, "Latest run did not test for it")
    return out


async def web_asset(
    session: AsyncSession,
    *,
    project_id: uuid.UUID,
    target_id: uuid.UUID,
    name: str,
) -> Source | None:
    scan_id = await anchor(session, target_id)
    query = _host_query(name)
    if scan_id is None or query is None:
        return None
    result = await TimelineService(session).search(
        project_id, scan_id, TimelineFilter(q=query, window=MAX_HISTORY_RUNS)
    )
    row = next((i for i in result.items if i.host.name == name), None)
    if result.error or row is None or len(result.scans) < MIN_RUNS:
        return None
    runs = _runs(
        result.scans,
        [cell.state for cell in row.cells],
        lambda i: {"status": row.cells[i].status, "changed": row.cells[i].changed},
    )
    out = Source(
        AskPart.HISTORY.value,
        LABEL,
        recorded={
            "census_runs_read": len(result.scans),
            "first_seen": row.first_seen_at,
            "state_at_latest_run": row.state,
            "flags": row.flags,
            "state_changes": row.transitions,
            "runs_with_changed_attributes": row.attribute_changes,
            "by_run": _moved(runs),
        },
    )
    if TimelineFlag.NEW.value in row.flags:
        out.fact(FactTone.FOR, "New in the latest run")
    if TimelineFlag.GONE.value in row.flags:
        out.fact(FactTone.UNKNOWN, "Gone in the latest run")
    if TimelineFlag.FLAPPING.value in row.flags:
        out.fact(
            FactTone.UNKNOWN,
            "Present in some runs and absent in others",
            f"{counted(row.transitions, 'state change')} over "
            f"{counted(len(result.scans), 'run')}",
        )
    changed = [r for r in runs if r.get("changed")]
    if changed:
        last = changed[-1]
        out.fact(
            FactTone.FOR,
            f"Changed in {len(changed)} of {counted(len(result.scans), 'run')}",
            f"{', '.join(last['changed'])} on {day(last['run_started'])}",
        )
    return out


async def screenshot(
    session: AsyncSession,
    *,
    project_id: uuid.UUID,
    target_id: uuid.UUID,
    name: str,
) -> dict | None:
    """The screenshot of one web asset over the runs, as recorded values."""
    scan_id = await anchor(session, target_id)
    query = _host_query(name)
    if scan_id is None or query is None:
        return None
    result = await RenderTimelineService(session).search(
        project_id, scan_id, RenderFilter(q=query, window=MAX_HISTORY_RUNS)
    )
    row = next((i for i in result.items if i.host.name == name), None)
    if result.error or row is None:
        return None
    states = [cell.state for cell in row.cells]
    changed = [
        scan.started_at
        for scan, state in zip(result.scans, states, strict=False)
        if state == RenderState.CHANGED.value and scan.started_at
    ]
    return {
        "census_runs_read": len(result.scans),
        "runs_captured": sum(state in CAPTURED_STATES for state in states),
        "first_captured": row.first_capture_at,
        "times_changed": row.changes,
        "last_changed": changed[-1] if changed else None,
        "flags": row.flags,
    }


async def software(
    session: AsyncSession, *, target_id: uuid.UUID, row: SoftwareCve
) -> Source | None:
    matched = (
        await session.execute(
            select(func.count(), func.min(_STARTED), func.max(_STARTED))
            .select_from(SoftwareCve)
            .join(Scan, Scan.id == SoftwareCve.scan_id)
            .where(
                SoftwareCve.target_id == target_id,
                SoftwareCve.fingerprint == row.fingerprint,
                census_only(),
            )
        )
    ).one()
    runs, first, last = int(matched[0] or 0), matched[1], matched[2]
    if not runs:
        return None
    here = (
        SoftwareCve.target_id == target_id,
        SoftwareCve.host == row.host,
        SoftwareCve.port == row.port,
        SoftwareCve.name == row.name,
        census_only(),
    )
    versions = (
        await session.execute(
            select(SoftwareCve.version, func.min(_STARTED))
            .join(Scan, Scan.id == SoftwareCve.scan_id)
            .where(*here)
            .group_by(SoftwareCve.version)
            .order_by(func.min(_STARTED).desc())
            .limit(MAX_HISTORY_CHANGES)
        )
    ).all()[::-1]
    reported = int(
        await session.scalar(
            select(func.count(func.distinct(SoftwareCve.version)))
            .select_from(SoftwareCve)
            .join(Scan, Scan.id == SoftwareCve.scan_id)
            .where(*here)
        )
        or 0
    )
    since = int(
        await session.scalar(
            select(func.count())
            .select_from(Scan)
            .where(
                Scan.target_id == target_id,
                staged_census(),
                Scan.status.in_(SCAN_TERMINAL_STATUSES),
                first <= _STARTED,
            )
        )
        or 0
    )
    out = Source(
        AskPart.HISTORY.value,
        LABEL,
        recorded={
            "census_runs_matched": runs,
            "census_runs_since_first_match": since,
            "first_matched": first,
            "last_matched": last,
            "versions_reported_here": reported,
            "newest_versions": [
                {"version": version, "first_reported": at} for version, at in versions
            ],
        },
    )
    if runs > 1:
        out.fact(
            FactTone.FOR,
            f"Matched in {runs} of {counted(max(since, runs), 'run')} since "
            f"{day(first)}",
        )
    if reported > 1:
        out.fact(
            FactTone.UNKNOWN,
            f"{counted(reported, 'version')} of this component reported here",
            f"Latest first reported on {day(versions[-1][1])}",
        )
    return out
