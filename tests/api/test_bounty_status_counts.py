from __future__ import annotations

import uuid
from datetime import datetime, timedelta

import pytest

from app.services.bounty_program import BountyProgramService
from app.services.instance_settings import InstanceSettingsService
from shared.definitions.bounty_programs import BountyEvent
from shared.models.bounty_program import BountyEventRow, BountyProgram
from shared.utils.datetime import utc_now

pytestmark = pytest.mark.api


async def _program(session) -> BountyProgram:
    program = BountyProgram(
        platform="intigriti",
        source="feed",
        handle=f"acme-{uuid.uuid4().hex[:8]}",
        name="Acme",
        program_state="public",
        submission_state="open",
    )
    session.add(program)
    await session.flush()
    return program


def _change(program: BountyProgram, created_at: datetime) -> BountyEventRow:
    return BountyEventRow(
        platform=program.platform,
        program_id=program.id,
        handle=program.handle,
        program_name=program.name,
        kind=BountyEvent.SCOPE_ADDED.value,
        asset_type="URL",
        asset_identifier="app.example.com",
        created_at=created_at,
    )


async def test_status_counts_every_change_beside_the_unseen_ones(session):
    settings = await InstanceSettingsService(session).get_or_create()
    service = BountyProgramService(session)
    now = utc_now()
    settings.bounty_events_seen_at = now - timedelta(hours=1)
    await session.flush()
    before = await service.status()

    program = await _program(session)
    session.add_all([_change(program, now - timedelta(hours=2)), _change(program, now)])
    await session.flush()

    read = await service.status()
    assert read.events_recorded == before.events_recorded + 2
    assert read.unseen_events == before.unseen_events + 1

    settings.bounty_events_seen_at = None
    await session.flush()

    unread = await service.status()
    assert unread.events_recorded == read.events_recorded
    assert unread.unseen_events == unread.events_recorded
