from __future__ import annotations

import pytest

from app.services.instance_settings import InstanceSettingsService
from shared.enums.instance import InstanceMode
from shared.services.bounty_feed import feed_due
from shared.services.bounty_programs import sync_due
from shared.services.bounty_reports import reports_enabled

pytestmark = pytest.mark.api


@pytest.mark.parametrize("due", [sync_due, feed_due, reports_enabled])
async def test_a_scheduled_sync_runs_in_bug_bounty_mode_only(session, due):
    settings = await InstanceSettingsService(session).get_or_create()
    assert await session.run_sync(due)
    settings.mode = InstanceMode.CORPORATE.value
    await session.flush()
    assert not await session.run_sync(due)
    settings.mode = InstanceMode.BUG_BOUNTY.value
    await session.flush()
    assert await session.run_sync(due)
