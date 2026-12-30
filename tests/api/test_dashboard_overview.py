from __future__ import annotations

from datetime import timedelta

import pytest
import sqlalchemy as sa

from app.services.dashboard_overview import DashboardOverviewService
from app.services.surface_scope import SurfaceScopeService
from shared.definitions.new_checks import NEW_CHECKS_KEY
from shared.definitions.surface import SurfaceDimension
from shared.definitions.vulnerabilities import VulnState
from shared.models.scan import Scan
from shared.models.scan_activity import ScanActivity
from shared.models.subdomain import Subdomain
from shared.models.vulnerability import Vulnerability
from shared.services.asset_query import lead_cache

pytestmark = pytest.mark.api

WEB = SurfaceDimension.WEB_ASSETS.value
VULNS = SurfaceDimension.VULNERABILITIES.value


def _metric(overview, key: str):
    return next(m for m in overview.surface if m.key == key)


def _new(overview, key: str) -> int:
    return sum(day.new[key] for day in overview.daily)


async def test_refresh_tracks_status_changes_for_the_same_run(estate, now, monkeypatch):
    cache = {}

    async def cached(session, *, name, scans, facets, build, **kwargs):
        key = (name, scans, facets)
        if key not in cache:
            cache[key] = await build()
        return cache[key]

    monkeypatch.setattr(lead_cache, "cached", cached)
    service = DashboardOverviewService(estate.session)
    sid = await estate.scan("example.com", "first", at=now, status="pending")
    for status in ("pending", "running", "paused", "failed"):
        await estate.session.execute(
            sa.update(Scan).where(Scan.id == sid).values(status=status)
        )
        overview = await service.overview(estate.project_id, "7d")
        assert overview.targets[0].last_status == status


async def test_a_first_scan_contributes_nothing_new(estate, now):
    await estate.scan("example.com", "only", at=now)
    await estate.hosts("only", ["a.example.com", "b.example.com"], at=now)

    out = await DashboardOverviewService(estate.session).overview(
        estate.project_id, "7d"
    )

    web = _metric(out, WEB)
    assert web.value == 2
    assert _new(out, WEB) == 0


async def test_only_the_scan_that_first_saw_a_host_is_credited(estate, now):
    old = now - timedelta(days=3)
    await estate.scan("example.com", "first", at=old)
    await estate.hosts("first", ["a.example.com", "b.example.com"], at=old)
    await estate.scan("example.com", "second", at=now)
    await estate.hosts(
        "second", ["a.example.com", "b.example.com", "c.example.com"], at=now
    )

    out = await DashboardOverviewService(estate.session).overview(
        estate.project_id, "7d"
    )

    web = _metric(out, WEB)
    assert web.value == 3, "the newest covering scan holds three hosts"
    assert _new(out, WEB) == 1, "only c.example.com is new"


async def test_a_repeat_finding_is_never_counted_twice(estate, now):
    for days, name in ((10, "one"), (5, "two"), (0, "three")):
        await estate.scan("example.com", name, at=now - timedelta(days=days))
        await estate.hosts(name, ["a.example.com"], at=now - timedelta(days=days))

    out = await DashboardOverviewService(estate.session).overview(
        estate.project_id, "30d"
    )

    assert _new(out, WEB) == 0


async def test_newness_is_judged_per_target(estate, now):
    old = now - timedelta(days=3)
    await estate.scan("one.com", "one-first", at=old)
    await estate.hosts("one-first", ["a.one.com"], at=old)
    await estate.scan("one.com", "one-second", at=now)
    await estate.hosts("one-second", ["a.one.com", "b.one.com"], at=now)
    await estate.scan("two.com", "two-only", at=now)
    await estate.hosts("two-only", ["a.two.com", "b.two.com"], at=now)

    out = await DashboardOverviewService(estate.session).overview(
        estate.project_id, "7d"
    )

    assert _metric(out, WEB).value == 4
    assert _new(out, WEB) == 1, "two.com has no baseline and contributes nothing"
    rows = {row.target_value: row for row in out.changes}
    assert rows["one.com"].new.get(WEB) == 1
    assert WEB in rows["two.com"].first


async def test_answering_hosts_counts_every_http_answer_not_only_2xx(estate, now):
    await estate.scan("example.com", "run", at=now)
    await estate.hosts("run", ["dead.example.com"], at=now)
    await estate.hosts("run", ["idle.example.com"], at=now, ips=["10.0.0.1"])
    await estate.hosts("run", ["www.example.com"], at=now, ips=["10.0.0.2"], status=200)
    await estate.hosts(
        "run", ["deny.example.com"], at=now, ips=["10.0.0.3"], status=403
    )

    out = await DashboardOverviewService(estate.session).overview(
        estate.project_id, "7d"
    )

    assert out.answering_hosts == 2


async def test_retired_counts_what_the_previous_run_held(estate, now):
    old = now - timedelta(days=2)
    await estate.scan("example.com", "first", at=old)
    await estate.hosts("first", ["a.example.com", "b.example.com"], at=old)
    await estate.scan("example.com", "second", at=now)
    await estate.hosts("second", ["a.example.com"], at=now)

    out = await DashboardOverviewService(estate.session).overview(
        estate.project_id, "7d"
    )

    today = next(d for d in out.daily if d.date == now.date().isoformat())
    assert today.retired[WEB] == 1, "b.example.com left between the runs"
    earlier = next(d for d in out.daily if d.date == old.date().isoformat())
    assert earlier.retired[WEB] == 0


async def test_a_cancelled_run_retires_nothing(estate, now):
    old = now - timedelta(days=2)
    await estate.scan("example.com", "first", at=old)
    await estate.hosts("first", ["a.example.com", "b.example.com"], at=old)
    await estate.scan("example.com", "second", at=now, status="cancelled")
    await estate.hosts("second", ["a.example.com"], at=now)

    out = await DashboardOverviewService(estate.session).overview(
        estate.project_id, "7d"
    )

    today = next(d for d in out.daily if d.date == now.date().isoformat())
    assert today.retired[WEB] == 0
    assert today.outcomes == {"cancelled": 1}


async def test_queue_counts_findings_and_distinct_hosts_separately(estate, now):
    await estate.scan("example.com", "run", at=now)
    await estate.vulns(
        "run",
        [("a", "high"), ("b", "high")],
        at=now - timedelta(hours=1),
        template="shared",
    )
    await estate.vulns(
        "run", [("c", "high")], at=now, template="shared", host="other.example.com"
    )

    out = await DashboardOverviewService(estate.session).overview(
        estate.project_id, "7d"
    )

    (group,) = out.risk.queue
    assert group.finding_count == 3
    assert group.host_count == 2
    assert group.latest_at == now


async def test_queue_tiers_follow_exploitation_then_severity(estate, now):
    await estate.scan("example.com", "run", at=now)
    await estate.vulns("run", [("kev-low", "low")], at=now, kev=True)
    await estate.vulns("run", [("plain-high", "high"), ("plain-low", "low")], at=now)

    out = await DashboardOverviewService(estate.session).overview(
        estate.project_id, "7d"
    )

    assert out.risk.tiers == {"act": 1, "attend": 1, "track": 1}
    tiers = {f.template_id: f.tier for f in out.risk.queue}
    assert tiers == {"kev-low": "act", "plain-high": "attend", "plain-low": "track"}
    cells = {(c.severity, c.evidence): c.count for c in out.risk.evidence}
    assert cells == {("high", "observed"): 1, ("low", "observed"): 2}


async def test_findings_per_day_split_by_severity_need_a_baseline(estate, now):
    old = now - timedelta(days=3)
    await estate.scan("example.com", "first", at=old)
    await estate.vulns("first", [("a", "high")], at=old)
    await estate.scan("example.com", "second", at=now)
    await estate.vulns("second", [("a", "high"), ("b", "critical")], at=now)

    out = await DashboardOverviewService(estate.session).overview(
        estate.project_id, "7d"
    )

    today = next(d for d in out.daily if d.date == now.date().isoformat())
    assert today.findings["critical"] == 1
    assert today.findings["high"] == 0, "a was reported by the first run"
    earlier = next(d for d in out.daily if d.date == old.date().isoformat())
    assert sum(earlier.findings.values()) == 0, "a first run has no baseline"


async def _replayed(estate, scan: str, source: str, replay: str, at) -> None:
    await estate.vulns(scan, [(source, "high")], at=at)
    source_id = await estate.session.scalar(
        sa.select(Vulnerability.id).where(Vulnerability.fingerprint == source)
    )
    await estate.vulns(scan, [(replay, "high")], at=at, host="b.example.com")
    await estate.session.execute(
        sa.update(Vulnerability)
        .where(Vulnerability.fingerprint == replay)
        .values(replayed_from_id=source_id, template_id=source)
    )


async def test_a_replay_of_a_set_aside_finding_is_not_open(estate, now):
    await estate.scan("example.com", "run", at=now)
    await _replayed(estate, "run", "rep", "rep-replay", now)
    await estate.vulns("run", [("other", "low")], at=now)
    await estate.triage("example.com", "rep", VulnState.FALSE_POSITIVE.value)

    out = await DashboardOverviewService(estate.session).overview(
        estate.project_id, "7d"
    )

    assert out.risk.total == 1
    assert out.risk.suppressed == 2
    assert out.risk.tiers == {"act": 0, "attend": 0, "track": 1}
    assert [f.template_id for f in out.risk.queue] == ["other"]
    assert _metric(out, VULNS).value == 1


async def test_findings_count_the_follow_up_runs_the_page_lists(estate, now):
    old = now - timedelta(days=1)
    await estate.scan("example.com", "census", at=old)
    await estate.vulns("census", [("a", "high"), ("b", "low")], at=old)
    await estate.scan(
        "example.com",
        "follow-up",
        at=now,
        scope="focused",
        config={NEW_CHECKS_KEY: {"checks": 1}},
    )
    await estate.vulns("follow-up", [("c", "critical")], at=now)

    out = await DashboardOverviewService(estate.session).overview(
        estate.project_id, "7d"
    )

    page = await SurfaceScopeService(estate.session).coverage(estate.project_id, VULNS)
    assert page.total == 3
    assert out.risk.total == page.total
    assert _metric(out, VULNS).value == page.total
    assert out.risk.targets_scanned == 1
    assert out.risk.tiers["act"] == 1
    totals = {d.date: d.total[VULNS] for d in out.daily}
    assert totals[now.date().isoformat()] == _metric(out, VULNS).value
    assert totals[old.date().isoformat()] == 2


async def test_failed_runs_per_day_match_the_window_count(estate, now):
    await estate.scan("example.com", "failed", at=now, status="failed")
    await estate.scan("example.com", "cancelled", at=now, status="cancelled")

    out = await DashboardOverviewService(estate.session).overview(
        estate.project_id, "7d"
    )

    today = next(d for d in out.daily if d.date == now.date().isoformat())
    assert out.failed_in_window == 1
    assert today.failed == 1


async def test_dashboard_activity_and_deadlines_stay_in_scope(estate, now):
    for target in ("one.example", "two.example"):
        at = now - timedelta(days=2)
        sid = await estate.scan(target, target, at=at)
        await estate.hosts(target, [target], at=at, status=200)
        await estate.session.execute(
            sa.update(Subdomain)
            .where(Subdomain.scan_id == sid)
            .values(tls_not_after=now + timedelta(days=4))
        )
        await estate.scan(
            target, f"{target}-failed", at=now - timedelta(hours=1), status="failed"
        )
    tid = await estate.target("one.example")
    out = await DashboardOverviewService(estate.session).overview(
        estate.project_id, "7d", [tid]
    )
    assert out.targets[0].last_status == "failed"
    assert out.targets[0].last_completed_id == estate.scans["one.example"]
    assert [r.target_id for d in out.briefing for r in d.coverage.examples] == [tid]
    assert out.certs.deadlines_total == 1
    assert out.certs.deadlines[0].name == "one.example"


async def test_briefing_counts_all_runs_before_limiting_examples(estate, now):
    at = now - timedelta(days=1)
    for i in range(102):
        await estate.scan("one.example", str(i), at=at, status="failed")
    await estate.scan("one.example", "cancel", at=at, status="cancelled")
    await estate.scan("two.example", "outside", at=at, status="failed")
    for name in ("skipped", "retried", "no-stage"):
        sid = await estate.scan("one.example", name, at=at)
        for status in {"skipped": ["skipped"], "retried": ["skipped", "success"]}.get(
            name, []
        ):
            estate.session.add(
                ScanActivity(
                    scan_id=sid,
                    project_id=estate.project_id,
                    name="vulnerability_scan",
                    title=name,
                    status=status,
                )
            )
    await estate.session.flush()
    tid = await estate.target("one.example")
    out = await DashboardOverviewService(estate.session).overview(
        estate.project_id, "7d", [tid]
    )
    day = next(d for d in out.briefing if d.runs)
    assert day.runs == 106
    assert (day.failed, day.cancelled, day.skipped) == (102, 1, 1)
    assert day.coverage.count == day.coverage.runs == 104
    assert day.coverage.targets == 1
    assert len(day.coverage.examples) == 5
    assert all(e.target_id == tid for e in day.coverage.examples)


async def test_briefing_groups_new_findings_by_utc_completion(estate, now):
    at = (now - timedelta(days=2)).replace(hour=23, minute=59)
    for target in ("one.example", "two.example"):
        old = at - timedelta(days=1)
        await estate.scan(target, target + "-base", at=old)
        await estate.vulns(target + "-base", [("prior", "critical")], at=old)
        await estate.scan(target, target, at=at)
        await estate.vulns(target, [("prior", "critical"), ("new", "critical")], at=at)
    out = await DashboardOverviewService(estate.session).overview(
        estate.project_id, "7d"
    )
    day = out.briefing[-2]
    assert day.critical.count == day.critical.targets == day.critical.runs == 2
    assert day.critical_title
    assert {r.scan_id for r in day.critical.examples} == {
        estate.scans["one.example"],
        estate.scans["two.example"],
    }
    assert not out.briefing[-3].critical.count
    assert not out.briefing[-1].runs


async def test_setup_counts_completions_instead_of_attempts(estate, now):
    service = DashboardOverviewService(estate.session)
    await estate.scan("waiting.example", "failed", at=now, status="failed")
    await estate.scan("waiting.example", "pending", at=now, status="pending")
    await estate.scan("waiting.example", "paused", at=now, status="paused")
    waiting = await service.overview(estate.project_id, "7d")
    assert waiting.runs_total == 3
    assert waiting.runs_completed == waiting.targets_assessed == 0

    await estate.scan("ready.example", "one", at=now)
    await estate.hosts("one", ["web.ready.example"], at=now)
    ready = await service.overview(estate.project_id, "7d")
    assert ready.runs_completed == ready.targets_assessed == 1
    assert _metric(ready, WEB).covered_targets == 1
    assert _metric(ready, VULNS).covered_targets == 0
    scoped = await service.overview(
        estate.project_id, "7d", [await estate.target("waiting.example")]
    )
    assert scoped.targets_assessed == scoped.runs_completed == 0


async def test_setup_history_survives_recent_failures(estate, now):
    for days in (101, 100):
        await estate.scan("past.example", str(days), at=now - timedelta(days=days))
    for i in range(15):
        await estate.scan("past.example", str(i), at=now, status="failed")
    out = await DashboardOverviewService(estate.session).overview(
        estate.project_id, "7d"
    )
    assert out.runs_completed == 2
    assert out.targets_assessed == 1


async def test_a_cancelled_vulnerability_scan_keeps_its_finding(estate, now):
    await estate.scan("a.example", "discovery", at=now)
    await estate.activity("discovery", {"http_probe": "success"})
    await estate.hosts("discovery", ["www.a.example"], at=now, status=200)
    await estate.scan("b.example", "cut", at=now, status="cancelled")
    await estate.vulns("cut", [("sqli", "high")], at=now, host="www.b.example")

    overview = await DashboardOverviewService(estate.session).overview(
        estate.project_id, "7d"
    )

    assert overview.risk.total == 1
    assert overview.risk.targets_scanned == 1
    assert _metric(overview, VULNS).value == 1
    assert _metric(overview, VULNS).covered_targets == 0
