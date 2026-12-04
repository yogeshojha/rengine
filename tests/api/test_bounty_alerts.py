from __future__ import annotations

import pytest
from sqlalchemy import select

from shared.definitions.bounty_programs import BountyEvent
from shared.models.bounty_program import BountyEventRow, BountyProgram
from shared.services.bounty_programs import event_row, recording_events, written

pytestmark = pytest.mark.api


async def test_a_sync_alerts_on_the_events_it_wrote_and_no_other(estate, flush_only):
    program = BountyProgram(
        platform="intigriti",
        source="feed",
        handle="acme",
        name="Acme",
        program_state="public",
        submission_state="open",
    )
    estate.session.add(program)
    await estate.session.flush()

    def run(s):
        s.add(event_row(program, BountyEvent.PROGRAM_ADDED.value))
        s.flush()
        with recording_events(s) as ids:
            s.add(event_row(program, BountyEvent.SCOPE_ADDED.value))
            s.commit()
        s.add(event_row(program, BountyEvent.SCOPE_REMOVED.value))
        s.flush()
        kinds = s.execute(select(BountyEventRow.kind).where(written(ids))).scalars()
        return list(ids), list(kinds)

    ids, kinds = await estate.session.run_sync(run)
    assert len(ids) == 1
    assert kinds == [BountyEvent.SCOPE_ADDED.value]
