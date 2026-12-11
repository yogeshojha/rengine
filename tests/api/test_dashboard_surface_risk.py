from __future__ import annotations

from datetime import timedelta

import pytest
import sqlalchemy as sa

from app.services.dashboard_surface_risk import SurfaceRiskService
from app.services.target_scope import TargetFilter, resolve_targets
from shared.definitions.new_checks import NEW_CHECKS_KEY
from shared.definitions.vulnerabilities import VulnState
from shared.models.tag import Tag, TargetTag
from shared.models.vulnerability import Vulnerability

pytestmark = pytest.mark.api


async def test_rows_read_live_and_open_findings_per_target(estate, now):
    await estate.scan("big.example", "big", at=now)
    await estate.hosts("big", ["a.big.example", "b.big.example"], at=now, status=200)
    await estate.hosts("big", ["c.big.example"], at=now)
    await estate.vulns("big", [("f1", "low")], at=now, host="a.big.example")
    await estate.scan("small.example", "small", at=now)
    await estate.hosts("small", ["www.small.example"], at=now, status=200)
    await estate.vulns(
        "small",
        [("c1", "critical"), ("h1", "high"), ("m1", "medium"), ("l1", "low")],
        at=now,
        host="www.small.example",
        kev=True,
    )
    await estate.target("never.example")

    out = await SurfaceRiskService(estate.session).rows(estate.project_id)

    assert out.targets_total == 3
    assert out.scanned == 2
    assert [r.target_value for r in out.rows] == ["small.example", "big.example"]
    small, big = out.rows
    assert big.names == 3
    assert big.live == 2
    assert big.findings == 1
    assert big.actionable == 0
    assert small.live == 1
    assert small.findings == 4
    assert small.actionable == 3
    assert small.kev == 4
    assert small.act == 4, "every KEV row is act now"
    assert small.by_severity == {"critical": 1, "high": 1, "medium": 1, "low": 1}
    assert out.live == 3
    assert out.findings == 5


async def test_the_newest_covering_scan_speaks_for_a_target(estate, now):
    old = now - timedelta(days=2)
    await estate.scan("example.com", "first", at=old)
    await estate.hosts("first", ["a.example.com", "b.example.com"], at=old, status=200)
    await estate.scan("example.com", "second", at=now)
    await estate.hosts("second", ["a.example.com"], at=now, status=200)

    out = await SurfaceRiskService(estate.session).rows(estate.project_id)

    assert out.rows[0].live == 1
    assert out.rows[0].scan_id == estate.scans["second"]


async def test_a_tag_filter_narrows_the_rows(estate, now):
    await estate.scan("tagged.example", "tagged", at=now)
    await estate.hosts("tagged", ["www.tagged.example"], at=now, status=200)
    await estate.scan("plain.example", "plain", at=now)
    await estate.hosts("plain", ["www.plain.example"], at=now, status=200)
    never = await estate.target("never.example")
    tag = Tag(
        name="prod",
        slug="prod",
        color="#6B7280",
        project_id=estate.project_id,
        created_by=estate.user_id,
    )
    estate.session.add(tag)
    await estate.session.flush()
    estate.session.add(
        TargetTag(target_id=estate.targets["tagged.example"], tag_id=tag.id)
    )
    estate.session.add(TargetTag(target_id=never, tag_id=tag.id))
    await estate.session.flush()

    targets = await resolve_targets(
        estate.session, estate.project_id, TargetFilter(tag_id=tag.id)
    )
    out = await SurfaceRiskService(estate.session).rows(estate.project_id, targets)

    assert out.targets_total == 2
    assert [r.target_value for r in out.rows] == ["tagged.example"]
    assert await estate.session.scalar(sa.select(sa.func.count()).select_from(Tag)) == 1


async def test_a_target_row_counts_follow_ups_and_drops_set_aside_replays(estate, now):
    old = now - timedelta(days=1)
    await estate.scan("example.com", "census", at=old)
    await estate.vulns("census", [("rep", "high"), ("kept", "low")], at=old)
    source = await estate.session.scalar(
        sa.select(Vulnerability.id).where(Vulnerability.fingerprint == "rep")
    )
    await estate.vulns("census", [("rep-replay", "high")], at=old, host="b.example.com")
    await estate.session.execute(
        sa.update(Vulnerability)
        .where(Vulnerability.fingerprint == "rep-replay")
        .values(replayed_from_id=source, template_id="rep")
    )
    await estate.triage("example.com", "rep", VulnState.FALSE_POSITIVE.value)
    await estate.scan(
        "example.com",
        "follow-up",
        at=now,
        scope="focused",
        config={NEW_CHECKS_KEY: {"checks": 1}},
    )
    await estate.vulns("follow-up", [("new", "critical")], at=now, kev=True)

    out = await SurfaceRiskService(estate.session).rows(estate.project_id)

    (row,) = out.rows
    assert row.by_severity == {"low": 1, "critical": 1}
    assert row.findings == 2
    assert row.kev == 1
    assert row.act == 1
