from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import select, update

from app.services.scan import ScanService
from app.services.vulnerability import VulnerabilityService
from shared.models.scan import Scan
from shared.models.scan_surface import ScanSurfaceItem
from shared.models.vulnerability import VulnerabilityCoverage, VulnerabilityTriage
from shared.services.orchestrator.aggregate import DERIVED_COUNTS

pytestmark = pytest.mark.api

RAN_VULNS = {"vulnerability_scan": "success"}


async def _ids(service: ScanService, **filters) -> list:
    query = service.build_list_query(**filters)
    return list((await service.session.execute(query)).scalars())


async def test_row_counts_match_the_vulnerability_page(estate, now):
    sid = await estate.scan("example.com", "run", at=now)
    await estate.activity("run", RAN_VULNS)
    await estate.vulns(
        "run",
        [
            ("rce", "critical"),
            ("sqli", "high"),
            ("redirect", "medium"),
            ("hsts", "low"),
            ("banner", "info"),
        ],
        at=now,
    )
    estate.session.add(
        VulnerabilityTriage(
            project_id=estate.project_id,
            target_id=estate.targets["example.com"],
            fingerprint="sqli",
            template_id="sqli",
            matched_at="https://www.example.com/",
            state="false_positive",
        )
    )
    await estate.session.flush()

    counts = (await ScanService(estate.session).finding_counts([sid]))[sid]
    page = await VulnerabilityService(estate.session).overview(sid)
    by_page = {s.severity: s.count for s in page.by_severity}

    assert (counts.critical, counts.high, counts.medium) == (1, 0, 1)
    assert counts.critical == by_page.get("critical", 0)
    assert counts.high == by_page.get("high", 0)
    assert counts.medium == by_page.get("medium", 0)
    assert counts.covered is True


async def test_overview_counts_checks_run_and_each_dropped_target_once(estate, now):
    sid = await estate.scan("example.com", "run", at=now)
    tid = estate.targets["example.com"]

    def row(tier, *, selected, loaded, dropped, status="partial"):
        return VulnerabilityCoverage(
            scan_id=sid,
            target_id=tid,
            project_id=estate.project_id,
            group="Standard rate",
            tier=tier,
            status=status,
            templates_selected=selected,
            templates_loaded=loaded,
            hosts_total=2,
            hosts_dropped=[{"host": h, "reason": "no route"} for h in dropped],
        )

    estate.session.add_all(
        [
            row("one_request", selected=20, loaded=20, dropped=["a:443", "b:80"]),
            row("blind", selected=300, loaded=298, dropped=["a:443"]),
            row(None, selected=900, loaded=None, dropped=[], status="skipped"),
        ]
    )
    await estate.session.flush()

    out = await VulnerabilityService(estate.session).overview(sid)

    assert out.templates_run == 298
    assert out.targets_dropped == 2
    assert out.headline == "Incomplete scan coverage"
    assert out.headline_detail == "No findings recorded."
    assert out.headline_tone == "warning"


@pytest.mark.parametrize(
    ("selected", "loaded", "expected"),
    [(None, None, None), (12, 0, 0), (12, None, None), (12, 9, 9)],
)
async def test_overview_template_counts(estate, now, selected, loaded, expected):
    sid = await estate.scan("example.com", "run", at=now)
    estate.session.add(
        VulnerabilityCoverage(
            scan_id=sid,
            target_id=estate.targets["example.com"],
            project_id=estate.project_id,
            group="Standard rate",
            templates_selected=selected,
            templates_loaded=loaded,
        )
    )
    await estate.session.flush()

    out = await VulnerabilityService(estate.session).overview(sid)
    assert out.templates_run == expected
    assert out.headline == "No findings"
    assert out.headline_tone == "success"
    assert ("Max templates per batch" in out.headline_detail) is bool(expected)


def _batch(estate, sid, status, **fields):
    return VulnerabilityCoverage(
        scan_id=sid,
        target_id=estate.targets["example.com"],
        project_id=estate.project_id,
        group="Standard rate",
        status=status,
        **fields,
    )


async def test_a_failed_vulnerability_scan_is_not_an_empty_result(estate, now):
    sid = await estate.scan("example.com", "run", at=now)
    estate.session.add(
        _batch(
            estate,
            sid,
            "failed",
            templates_selected=7,
            templates_loaded=0,
            hosts_total=1,
            hosts_scanned=0,
        )
    )
    await estate.session.flush()

    out = await VulnerabilityService(estate.session).overview(sid)
    assert out.headline == "Vulnerability scan failed"
    assert out.headline_detail == "No targets tested."
    assert out.headline_tone == "destructive"
    assert out.templates_run == 0


async def test_findings_from_a_failed_scan_keep_their_headline(estate, now):
    sid = await estate.scan("example.com", "run", at=now)
    estate.session.add_all(
        [
            _batch(estate, sid, "completed", templates_loaded=5, hosts_total=1),
            _batch(estate, sid, "failed", templates_selected=7, hosts_total=1),
        ]
    )
    await estate.vulns("run", [("sqli", "high")], at=now)

    out = await VulnerabilityService(estate.session).overview(sid)
    assert out.headline == "1 high-severity finding"
    assert out.headline_detail == "Incomplete scan coverage."
    assert out.templates_run is None


async def test_a_skipped_scanner_reports_its_reason(estate, now):
    sid = await estate.scan("example.com", "run", at=now)
    reason = "nuclei is not installed. Scan skipped for this scanner."
    estate.session.add(_batch(estate, sid, "skipped", error=reason))
    await estate.session.flush()

    out = await VulnerabilityService(estate.session).overview(sid)
    assert out.ran is False
    assert out.headline == "Vulnerability scan not run"
    assert out.headline_detail == reason


async def test_a_completed_scan_with_no_findings_reports_its_coverage(estate, now):
    sid = await estate.scan("example.com", "run", at=now)
    estate.session.add_all(
        [
            _batch(estate, sid, "completed", templates_loaded=40, hosts_total=3),
            _batch(estate, sid, "completed", templates_loaded=12, hosts_total=3),
        ]
    )
    await estate.session.flush()

    out = await VulnerabilityService(estate.session).overview(sid)
    assert out.headline == "No findings"
    assert out.headline_detail == "Max templates per batch · 40 · 6 targets tested"
    assert out.headline_tone == "success"


async def test_scanned_hosts_counts_the_hosts_a_batch_tested(estate, now):
    sid = await estate.scan("example.com", "run", at=now)
    estate.session.add_all(
        [
            _batch(estate, sid, "partial", hosts_total=3, hosts_scanned=2),
            _batch(estate, sid, "failed", hosts_total=3, hosts_scanned=0),
            _batch(estate, sid, "failed", hosts_total=3),
        ]
    )
    await estate.session.flush()

    out = await VulnerabilityService(estate.session).overview(sid)
    assert out.scanned_hosts == 2


async def test_scanned_hosts_leaves_out_planned_hosts_no_tier_tested(estate, now):
    sid = await estate.scan("example.com", "run", at=now)
    estate.session.add(_batch(estate, sid, "partial", hosts_total=2))
    await estate.surface("run", ["a.example.com", "b.example.com"])
    await estate.session.execute(
        update(ScanSurfaceItem)
        .where(ScanSurfaceItem.scan_id == sid, ScanSurfaceItem.host == "b.example.com")
        .values(tiers_done={"universal": "failed@2026-12-30T00:00:00+00:00"})
    )
    await estate.session.flush()

    out = await VulnerabilityService(estate.session).overview(sid)
    assert out.scanned_hosts == 1


async def test_a_run_that_never_scanned_is_not_covered(estate, now):
    sid = await estate.scan("example.com", "recon", at=now)
    await estate.activity("recon", {"subdomain_discovery": "success"})
    counts = (await ScanService(estate.session).finding_counts([sid]))[sid]
    assert counts.covered is False


async def test_a_partial_vulnerability_stage_with_nothing_found_covered(estate, now):
    sid = await estate.scan("example.com", "cut", at=now)
    await estate.activity("cut", {"vulnerability_scan": "partial"})
    counts = (await ScanService(estate.session).finding_counts([sid]))[sid]
    assert counts.covered is True
    assert counts.critical == counts.high == counts.medium == 0


async def test_severity_filter_ignores_suppressed_findings(estate, now):
    await estate.scan("example.com", "a", at=now)
    await estate.vulns("a", [("rce", "critical")], at=now)
    await estate.scan("example.com", "b", at=now - timedelta(hours=1))
    await estate.vulns("b", [("sqli", "high")], at=now)
    estate.session.add(
        VulnerabilityTriage(
            project_id=estate.project_id,
            target_id=estate.targets["example.com"],
            fingerprint="rce",
            template_id="rce",
            matched_at="https://www.example.com/",
            state="accepted",
        )
    )
    await estate.session.flush()
    service = ScanService(estate.session)

    crit = await _ids(service, project_id=estate.project_id, severities=["critical"])
    high = await _ids(service, project_id=estate.project_id, severities=["high"])

    assert crit == []
    assert [s.id for s in high] == [estate.scans["b"]]


async def test_latest_keeps_the_newest_run_of_each_target(estate, now):
    await estate.scan("a.com", "a-old", at=now - timedelta(days=2))
    await estate.scan("a.com", "a-new", at=now)
    await estate.scan("b.com", "b-only", at=now - timedelta(days=1))
    service = ScanService(estate.session)

    rows = await _ids(service, project_id=estate.project_id, latest=True)
    assert {s.id for s in rows} == {estate.scans["a-new"], estate.scans["b-only"]}

    items = [service.to_read(s) for s in rows]
    await service.attach_target_runs(items)
    runs = {i.id: i.target_runs for i in items}
    assert runs[estate.scans["a-new"]] == 2
    assert runs[estate.scans["b-only"]] == 1


async def test_short_flags_a_partial_or_failed_stage(estate, now):
    await estate.scan("example.com", "clean", at=now)
    await estate.activity("clean", {"http_probe": "success"})
    await estate.scan("example.com", "cut", at=now - timedelta(hours=1))
    await estate.activity("cut", {"http_probe": "partial"})
    service = ScanService(estate.session)

    short = await _ids(service, project_id=estate.project_id, short=True)
    clean = await _ids(service, project_id=estate.project_id, short=False)

    assert [s.id for s in short] == [estate.scans["cut"]]
    assert [s.id for s in clean] == [estate.scans["clean"]]


async def test_added_leaves_out_a_first_run(durable_estate, now):
    estate = durable_estate
    await estate.scan("example.com", "first", at=now - timedelta(days=1))
    await estate.hosts("first", ["a.example.com"], at=now - timedelta(days=1))
    await estate.scan("example.com", "second", at=now)
    await estate.hosts("second", ["a.example.com", "b.example.com"], at=now)
    await estate.scan("example.org", "only", at=now)
    await estate.hosts("only", ["a.example.org"], at=now)
    await estate.session.commit()
    service = ScanService(estate.session)
    await service.prepare_growth(estate.project_id)

    added = await _ids(service, project_id=estate.project_id, added=True)
    rest = await _ids(service, project_id=estate.project_id, added=False)

    assert [s.id for s in added] == [estate.scans["second"]]
    assert {s.id for s in rest} == {estate.scans["first"], estate.scans["only"]}


async def test_daily_counts_runs_with_each_severity(estate, now):
    today = now.replace(hour=12, minute=0, second=0, microsecond=0)
    await estate.scan("example.com", "x", at=today)
    await estate.vulns("x", [("rce", "critical"), ("sqli", "high")], at=today)
    await estate.scan(
        "example.com", "y", at=today - timedelta(minutes=5), status="failed"
    )
    service = ScanService(estate.session)

    daily = await service.daily(estate.project_id, 3)
    last = daily.days[-1]

    assert len(daily.days) == 4, "the three-day window touches four calendar days"
    assert (last.runs, last.failed, last.critical, last.high, last.medium) == (
        2,
        1,
        1,
        1,
        0,
    )
    assert (daily.window.runs, daily.window.critical) == (2, 1)
    crit = await _ids(
        service,
        project_id=estate.project_id,
        severities=["critical"],
        started_from=daily.since,
    )
    assert len(crit) == daily.window.critical


async def test_the_daily_totals_slide_with_the_clock(estate, now):
    await estate.scan("example.com", "inside", at=now - timedelta(days=2, hours=23))
    await estate.scan("example.com", "outside", at=now - timedelta(days=3, hours=1))
    service = ScanService(estate.session)

    daily = await service.daily(estate.project_id, 3)
    listed = await _ids(service, project_id=estate.project_id, started_from=daily.since)

    assert daily.window.runs == len(listed) == 1
    assert sum(d.runs for d in daily.days) >= daily.window.runs


async def test_trends_are_oldest_first_and_capped(estate, now):
    for i in range(12):
        await estate.scan("example.com", f"r{i}", at=now - timedelta(days=12 - i))
    await estate.vulns("r11", [("rce", "critical")], at=now)
    service = ScanService(estate.session)

    [trend] = await service.finding_trends(
        estate.project_id, [estate.targets["example.com"]]
    )

    assert len(trend.points) == 10
    assert trend.points[-1].scan_id == estate.scans["r11"]
    assert trend.points[-1].critical == 1
    started = [p.started_at for p in trend.points]
    assert started == sorted(started)
    assert await estate.session.scalar(
        select(Scan.id).where(Scan.id == trend.points[0].scan_id)
    )


async def test_latest_for_targets_returns_one_run_per_target(estate, now):
    await estate.scan("example.com", "old", at=now - timedelta(days=2))
    await estate.scan("example.com", "new", at=now)
    await estate.activity("new", RAN_VULNS)
    await estate.vulns("new", [("rce", "critical")], at=now)
    await estate.scan("other.com", "only", at=now - timedelta(days=1))

    service = ScanService(estate.session)
    runs = await service.latest_for_targets(
        estate.project_id,
        [estate.targets["example.com"], estate.targets["other.com"]],
        None,
    )
    by_target = {r.target_id: r for r in runs}

    assert len(runs) == 2
    assert by_target[estate.targets["example.com"]].id == estate.scans["new"]
    assert by_target[estate.targets["example.com"]].findings.critical == 1
    assert by_target[estate.targets["example.com"]].target_runs == 2
    assert by_target[estate.targets["other.com"]].id == estate.scans["only"]


async def test_a_read_carries_every_count_of_the_run(estate, now):
    sid = await estate.scan("example.com", "run", at=now)
    scan = await estate.session.get(Scan, sid)
    stored = {column: n for n, column in enumerate(DERIVED_COUNTS, start=1)}
    for column, value in stored.items():
        setattr(scan, column, value)

    read = ScanService(estate.session).to_read(scan)

    assert {column: getattr(read, column) for column in stored} == stored
