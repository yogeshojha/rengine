from __future__ import annotations

from datetime import timedelta

import pytest
import sqlalchemy as sa

from reports.analysis.engine import _changes
from reports.data.source import ReportSource
from shared.definitions.reports import ReportScope
from shared.definitions.scan_surface import ROOT_TIERS, SurfaceState, Tier
from shared.definitions.surface import SurfaceDimension
from shared.definitions.vulnerabilities import CoverageStatus, Protocol, VulnState
from shared.models.scan import Scan
from shared.models.scan_surface import ScanSurfaceItem
from shared.models.target import Target
from shared.models.vuln_template import VulnTemplate
from shared.models.vulnerability import Vulnerability

pytestmark = pytest.mark.api

WEB = SurfaceDimension.WEB_ASSETS.value
VULNS = SurfaceDimension.VULNERABILITIES.value


async def _source(estate, name: str) -> ReportSource:
    sid = estate.scans[name]

    def build(sync):
        scan = sync.get(Scan, sid)
        target = sync.get(Target, scan.target_id)
        return ReportSource(
            sync, scope=ReportScope.SCAN.value, scan=scan, target=target
        )

    return await estate.session.run_sync(build)


async def test_a_replay_of_a_set_aside_finding_is_not_reported(estate, now):
    await estate.scan("example.com", "run", at=now)
    await estate.vulns("run", [("rep", "high"), ("other", "low")], at=now)
    source_id = await estate.session.scalar(
        sa.select(Vulnerability.id).where(Vulnerability.fingerprint == "rep")
    )
    await estate.vulns("run", [("rep-replay", "high")], at=now, host="b.example.com")
    await estate.session.execute(
        sa.update(Vulnerability)
        .where(Vulnerability.fingerprint == "rep-replay")
        .values(replayed_from_id=source_id, template_id="rep")
    )
    await estate.triage("example.com", "rep", VulnState.FALSE_POSITIVE.value)
    source = await _source(estate, "run")

    findings, severity, suppressed, count = await estate.session.run_sync(
        lambda _: (
            [f.template_id for f in source.findings],
            source.severity_counts,
            source.suppressed_count,
            source.count_of(VULNS),
        )
    )

    assert findings == ["other"]
    assert severity["high"] == 0
    assert severity["low"] == 1
    assert suppressed == 2
    assert count == 1


async def _two_runs(estate, now, *, status: str) -> ReportSource:
    old = now - timedelta(days=1)
    await estate.scan("example.com", "first", at=old)
    await estate.hosts("first", ["a.example.com", "b.example.com"], at=old)
    await estate.scan("example.com", "second", at=now, status=status)
    await estate.hosts("second", ["a.example.com", "c.example.com"], at=now)
    return await _source(estate, "second")


def _web(lines):
    return next(line for line in lines if line.dimension == WEB)


async def test_a_name_a_clean_run_lacks_is_removed(estate, now):
    source = await _two_runs(estate, now, status="completed")
    await estate.activity(
        "second", {"subdomain_discovery": "success", "netblock_sweep": "success"}
    )

    line = _web(await estate.session.run_sync(lambda _: _changes(source)))

    assert (line.added, line.gone, line.unconfirmed) == (1, 1, 0)
    assert (line.gone_sample, line.unconfirmed_sample) == (["b.example.com"], [])


@pytest.mark.parametrize(
    ("status", "stages"),
    [
        ("cancelled", {}),
        ("completed", {"subdomain_discovery": "partial"}),
        ("running", {"subdomain_discovery": "success"}),
        (
            "completed",
            {"subdomain_discovery": "partial", "netblock_sweep": "success"},
        ),
        ("completed", {"subdomain_discovery": "success", "vhost": "failed"}),
    ],
)
async def test_a_name_an_unfinished_run_lacks_is_unconfirmed(
    estate, now, status, stages
):
    source = await _two_runs(estate, now, status=status)
    await estate.activity("second", stages)

    line = _web(await estate.session.run_sync(lambda _: _changes(source)))

    assert (line.added, line.gone, line.unconfirmed) == (1, 0, 1)
    assert (line.gone_sample, line.unconfirmed_sample) == ([], ["b.example.com"])


# ---------- findings follow the not-observed rule ----------

FINDING_HOST = "a.example.com"
DONE = CoverageStatus.COMPLETED.value


async def _finding_runs(estate, now, tiers_done: dict | None) -> ReportSource:
    old = now - timedelta(days=1)
    await estate.scan("example.com", "first", at=old)
    await estate.vulns("first", [("a", "critical")], at=old, host=FINDING_HOST)
    estate.session.add(
        VulnTemplate(
            template_id="a",
            path="http/test-report-removals/a.yaml",
            name="A",
            severity="critical",
            protocol=Protocol.HTTP.value,
            tags=["cve"],
        )
    )
    sid = await estate.scan("example.com", "second", at=now)
    await estate.activity("second", {"vulnerability_scan": "success"}, at=now)
    if tiers_done is not None:
        scan = await estate.session.get(Scan, sid)
        estate.session.add(
            ScanSurfaceItem(
                scan_id=sid,
                target_id=scan.target_id,
                project_id=estate.project_id,
                value=f"https://{FINDING_HOST}",
                host=FINDING_HOST,
                state=SurfaceState.SCANNED.value,
                tiers_done=tiers_done,
            )
        )
    await estate.session.flush()
    return await _source(estate, "second")


def _vulns(lines):
    return next(line for line in lines if line.dimension == VULNS)


async def test_a_finding_the_run_retested_and_missed_is_removed(estate, now):
    source = await _finding_runs(estate, now, dict.fromkeys(ROOT_TIERS, DONE))

    line = _vulns(await estate.session.run_sync(lambda _: _changes(source)))

    assert (line.gone, line.unconfirmed) == (1, 0)
    assert line.gone_sample == [f"https://{FINDING_HOST}/"]


@pytest.mark.parametrize(
    "tiers_done",
    [
        None,
        {**dict.fromkeys(ROOT_TIERS, DONE), Tier.DEEP.value: "budget@2026-11-01"},
    ],
)
async def test_a_finding_a_clean_run_did_not_retest_is_unconfirmed(
    estate, now, tiers_done
):
    source = await _finding_runs(estate, now, tiers_done)

    line = _vulns(await estate.session.run_sync(lambda _: _changes(source)))

    assert (line.gone, line.unconfirmed) == (0, 1)
    assert line.unconfirmed_sample == [f"https://{FINDING_HOST}/"]


async def test_set_aside_findings_count_on_neither_side(estate, now):
    old = now - timedelta(days=1)
    source = await _finding_runs(estate, now, dict.fromkeys(ROOT_TIERS, DONE))
    await estate.vulns("first", [("old-aside", "high")], at=old, host=FINDING_HOST)
    await estate.vulns(
        "second", [("new-aside", "high"), ("new", "low")], at=now, host=FINDING_HOST
    )
    for fingerprint in ("old-aside", "new-aside"):
        await estate.triage("example.com", fingerprint, VulnState.FALSE_POSITIVE.value)

    line = _vulns(await estate.session.run_sync(lambda _: _changes(source)))

    assert (line.added, line.gone, line.unconfirmed) == (1, 1, 0)
    assert line.added_sample == [f"https://{FINDING_HOST}/"]
