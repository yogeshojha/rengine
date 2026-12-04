from __future__ import annotations

from datetime import timedelta

import pytest

from shared.enums.activity import ActivityEvent
from shared.models import ActivityLog
from shared.services.orchestrator import resumed_at

pytestmark = pytest.mark.api


def _log(estate, scan_id, event: ActivityEvent, at) -> ActivityLog:
    return ActivityLog(
        event_type=event,
        title=event.value,
        project_id=estate.project_id,
        scan_id=scan_id,
        timestamp=at,
    )


async def test_a_run_never_resumed_has_no_resume_time(estate, now):
    scan_id = await estate.scan("example.com", "run", at=now, status="running")

    assert await estate.session.run_sync(lambda s: resumed_at(s, scan_id)) is None


async def test_the_reaper_reads_the_last_resume_of_the_run(estate, now):
    scan_id = await estate.scan("example.com", "run", at=now, status="running")
    other_id = await estate.scan("example.com", "other", at=now, status="running")
    first = now + timedelta(hours=1)
    last = now + timedelta(hours=9)
    estate.session.add_all(
        [
            _log(estate, scan_id, ActivityEvent.SCAN_PAUSED, now),
            _log(estate, scan_id, ActivityEvent.SCAN_RESUMED, first),
            _log(estate, scan_id, ActivityEvent.SCAN_RESUMED, last),
            _log(estate, scan_id, ActivityEvent.SCAN_PAUSED, last + timedelta(hours=1)),
            _log(
                estate, other_id, ActivityEvent.SCAN_RESUMED, last + timedelta(hours=2)
            ),
        ]
    )
    await estate.session.flush()

    assert await estate.session.run_sync(lambda s: resumed_at(s, scan_id)) == last
