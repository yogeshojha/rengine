from __future__ import annotations

from datetime import timedelta

import pytest

from shared.models.target import Target
from shared.services.new_checks import covering_scans, waiting_targets

pytestmark = pytest.mark.api


async def _follow(estate, value: str) -> None:
    target = await estate.session.get(Target, await estate.target(value))
    target.new_checks = True
    await estate.session.flush()


async def _covering(estate, value: str) -> list:
    tid = estate.targets[value]
    scans = await estate.session.run_sync(covering_scans)
    return [s.id for s in scans if s.target_id == tid]


async def test_a_holding_run_alone_leaves_the_target_waiting(estate, now):
    before = await estate.session.run_sync(waiting_targets)
    await estate.scan(
        "example.com", "watching", at=now, config={"manual": True, "watch": "w"}
    )
    await _follow(estate, "example.com")
    assert await _covering(estate, "example.com") == []
    assert await estate.session.run_sync(waiting_targets) == before + 1


async def test_a_newer_holding_run_does_not_replace_the_census_run(estate, now):
    earlier = now - timedelta(days=1)
    await estate.scan("example.com", "census", at=earlier)
    await estate.activity("census", {"http_probe": "success"}, at=earlier)
    await estate.scan(
        "example.com", "browsing", at=now, config={"manual": True, "connector": "c"}
    )
    before = await estate.session.run_sync(waiting_targets)
    await _follow(estate, "example.com")
    assert await _covering(estate, "example.com") == [estate.scans["census"]]
    assert await estate.session.run_sync(waiting_targets) == before
