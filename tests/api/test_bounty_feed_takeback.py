from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from shared.definitions.bounty_feed import FEEDS_BY_PLATFORM
from shared.definitions.bounty_programs import BountyPlatform, ProgramSource
from shared.models.bounty_program import BountyProgram, BountyScope
from shared.services import bounty_feed
from shared.utils.datetime import utc_now

pytestmark = pytest.mark.api

SPEC = FEEDS_BY_PLATFORM[BountyPlatform.INTIGRITI.value]


async def _api_program(session, handle: str) -> BountyProgram:
    program = BountyProgram(
        platform=SPEC.platform,
        source=ProgramSource.API.value,
        sources=[ProgramSource.API.value, ProgramSource.FEED.value],
        handle=handle,
        name="Acme",
        program_state="public",
        submission_state="open",
        bookmarked=True,
        scopes_synced_at=utc_now(),
        scope_access="denied",
    )
    session.add(program)
    await session.flush()
    session.add(
        BountyScope(
            program_id=program.id,
            asset_type="URL",
            asset_identifier="old.acme.test",
            scope_state="in_scope",
        )
    )
    await session.flush()
    return program


def _feed(monkeypatch, handle: str, provider) -> None:
    entry = {
        "handle": handle,
        "name": "Acme",
        "targets": {"in_scope": [{"endpoint": "app.acme.test", "type": "url"}]},
    }
    monkeypatch.setattr(bounty_feed, "_download", lambda _spec: [entry])
    monkeypatch.setattr(bounty_feed, "provider_for", lambda _s, _p: provider)


async def _scope(session, program) -> set[str]:
    rows = await session.execute(
        select(BountyScope.asset_identifier).where(BountyScope.program_id == program.id)
    )
    return {r for (r,) in rows}


async def test_the_feed_leaves_a_program_the_api_still_reads(flush_only, monkeypatch):
    handle = f"acme-{uuid.uuid4().hex[:8]}"
    program = await _api_program(flush_only, handle)
    _feed(monkeypatch, handle, object())
    await flush_only.run_sync(bounty_feed.sync_platform, SPEC)
    assert program.source == ProgramSource.API.value
    assert await _scope(flush_only, program) == {"old.acme.test"}


async def test_the_feed_takes_back_a_program_once_its_key_is_gone(
    flush_only, monkeypatch
):
    handle = f"acme-{uuid.uuid4().hex[:8]}"
    program = await _api_program(flush_only, handle)
    _feed(monkeypatch, handle, None)
    await flush_only.run_sync(bounty_feed.sync_platform, SPEC)
    assert program.source == ProgramSource.FEED.value
    assert program.sources == [ProgramSource.FEED.value]
    assert program.scope_access is None
    assert program.bookmarked is True
    assert program.scopes_synced_at is not None
    assert await _scope(flush_only, program) == {"app.acme.test"}


@pytest.mark.parametrize(
    ("source", "keyed", "platform", "feed"),
    [
        (ProgramSource.API.value, True, BountyPlatform.INTIGRITI.value, False),
        (ProgramSource.API.value, False, BountyPlatform.INTIGRITI.value, True),
        (ProgramSource.FEED.value, True, BountyPlatform.INTIGRITI.value, True),
        (ProgramSource.API.value, False, BountyPlatform.HACKERONE.value, False),
    ],
)
def test_refresh_reads_the_feed_once_the_key_is_gone(
    monkeypatch, source, keyed, platform, feed
):
    monkeypatch.setattr(
        bounty_feed, "provider_for", lambda _s, _p: object() if keyed else None
    )
    program = BountyProgram(
        platform=platform, source=source, handle="acme", name="Acme"
    )
    assert bounty_feed.feed_refreshes(None, program) is feed
