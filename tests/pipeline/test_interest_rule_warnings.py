from __future__ import annotations

from datetime import timedelta

import pytest

from interest.context import InterestContext
from interest.providers.rules import provider as rules
from shared.definitions.interest import InterestKind
from shared.models.interest import InterestRule
from shared.models.scan import Scan

pytestmark = pytest.mark.pipeline


async def test_cap_warnings_belong_to_one_evaluation(estate, now, monkeypatch):
    monkeypatch.setattr(rules, "MAX_HOSTS_PER_RULE", 1)
    await estate.scan("example.com", "wide", at=now - timedelta(days=1))
    await estate.hosts("wide", ["a.example.com", "b.example.com"], at=now)
    await estate.scan("example.com", "narrow", at=now)
    await estate.hosts("narrow", ["a.example.com"], at=now)
    rule = InterestRule(
        name="every host", query="host:example", kind=InterestKind.ADMIN_INTERFACE.value
    )
    provider = rules.RulesProvider()

    def run(session, scan: str) -> list[str]:
        ctx = InterestContext(
            session=session, scan=session.get(Scan, estate.scans[scan]), rules=[rule]
        )
        list(provider.evaluate(ctx))
        return list(provider.warnings)

    wide = await estate.session.run_sync(run, "wide")
    narrow = await estate.session.run_sync(run, "narrow")

    assert len(wide) == 1
    assert "every host" in wide[0]
    assert narrow == []
