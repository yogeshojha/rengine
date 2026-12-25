from __future__ import annotations

from datetime import timedelta

import pytest

from app.services.dashboard_activity import DashboardActivityService
from shared.definitions.bounty_programs import BountyEvent
from shared.definitions.dashboard import ACTIVITY_LIMIT
from shared.models.bounty_program import BountyEventRow, BountyProgram

pytestmark = pytest.mark.api


async def test_runs_land_on_the_rail_newest_first(estate, now):
    await estate.scan("example.com", "older", at=now - timedelta(days=2))
    await estate.scan(
        "example.com", "broken", at=now - timedelta(hours=1), status="failed"
    )
    await estate.scan("example.com", "fresh", at=now)
    await estate.hosts("fresh", ["a.example.com"], at=now)

    out = await DashboardActivityService(estate.session).activity(
        estate.project_id, "7d", programs=False
    )

    runs = [e for e in out.events if e.kind == "run"]
    assert [e.title for e in runs] == [
        "example.com run completed",
        "example.com run failed",
        "example.com run completed",
    ]
    assert runs[1].tone == "hot"
    assert runs[0].scan_id == estate.scans["fresh"]


async def test_the_window_cuts_the_rail(estate, now):
    await estate.scan("example.com", "old", at=now - timedelta(days=10))

    out = await DashboardActivityService(estate.session).activity(
        estate.project_id, "7d", programs=False
    )

    assert out.events == []


async def test_public_program_updates_can_be_separated_before_timeline_limit(
    estate, now
):
    await estate.scan("example.com", "recent", at=now - timedelta(hours=1))
    program = BountyProgram(
        platform="hackerone",
        handle="example",
        name="Example",
        program_state="public",
        submission_state="open",
    )
    estate.session.add(program)
    await estate.session.flush()
    estate.session.add_all(
        BountyEventRow(
            program_id=program.id,
            platform=program.platform,
            handle=program.handle,
            program_name=program.name,
            kind=BountyEvent.SCOPE_ADDED.value,
            created_at=now,
        )
        for _ in range(ACTIVITY_LIMIT)
    )
    await estate.session.flush()
    service = DashboardActivityService(estate.session)
    combined = await service.activity(estate.project_id, "7d", programs=True)
    assert [e.kind for e in combined.events] == ["program"] * ACTIVITY_LIMIT

    timeline = await service.activity(
        estate.project_id, "7d", programs=True, include_program_updates=False
    )
    assert [e.scan_id for e in timeline.events] == [estate.scans["recent"]]
