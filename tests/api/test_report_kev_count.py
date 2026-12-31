from __future__ import annotations

from dataclasses import replace

import pytest

from reports.analysis.engine import _MAX_RISKS, build_brief
from reports.data.source import ReportSource
from reports.narrate.deterministic import PlainNarrator
from shared.definitions.reports import ReportScope
from shared.definitions.vulnerabilities import VulnState
from shared.models.scan import Scan
from shared.models.target import Target

pytestmark = pytest.mark.api

RAN_VULNS = {"vulnerability_scan": "success"}


async def _brief(estate, name: str):
    sid = estate.scans[name]

    def build(sync):
        scan = sync.get(Scan, sid)
        target = sync.get(Target, scan.target_id)
        return build_brief(
            ReportSource(sync, scope=ReportScope.SCAN.value, scan=scan, target=target)
        )

    return await estate.session.run_sync(build)


async def test_one_template_on_three_assets_is_three_kev_findings(estate, now):
    await estate.scan("example.com", "run", at=now)
    await estate.activity("run", RAN_VULNS)
    for host in ("a", "b", "c"):
        await estate.vulns(
            "run",
            [(f"log4j-{host}", "critical")],
            at=now,
            host=f"{host}.example.com",
            kev=True,
            template="log4j",
        )

    brief = await _brief(estate, "run")

    assert brief.kev_count == 3
    assert brief.ranked_kev == 1
    assert brief.headline == "3 findings are linked to CISA KEV."
    summary = PlainNarrator().executive_summary(brief)
    assert summary.count("3 findings are linked to CISA KEV.") == 1


async def test_the_kev_count_is_not_capped_by_the_ranked_risks(estate, now):
    await estate.scan("example.com", "run", at=now)
    await estate.activity("run", RAN_VULNS)
    total = _MAX_RISKS + 1
    await estate.vulns(
        "run", [(f"kev-{n}", "high") for n in range(total)], at=now, kev=True
    )

    brief = await _brief(estate, "run")

    assert len(brief.risks) == _MAX_RISKS
    assert brief.headline == f"{total} findings are linked to CISA KEV."


async def test_a_suppressed_kev_finding_is_not_counted(estate, now):
    await estate.scan("example.com", "run", at=now)
    await estate.activity("run", RAN_VULNS)
    await estate.vulns(
        "run", [("kept", "high"), ("set-aside", "high")], at=now, kev=True
    )
    await estate.triage("example.com", "set-aside", VulnState.FALSE_POSITIVE.value)

    brief = await _brief(estate, "run")

    assert brief.kev_count == 1
    assert brief.headline == "1 finding is linked to CISA KEV."


async def test_no_kev_finding_leaves_the_headline_to_severity(estate, now):
    await estate.scan("example.com", "run", at=now)
    await estate.activity("run", RAN_VULNS)
    await estate.vulns("run", [("sqli", "high")], at=now)

    brief = await _brief(estate, "run")

    assert brief.kev_count == 0
    assert brief.headline == "1 high-severity finding was identified."


async def test_the_kev_count_is_stated_once_in_the_summary(estate, now):
    await estate.scan("example.com", "run", at=now)
    await estate.activity("run", RAN_VULNS)
    await estate.vulns("run", [("log4shell", "critical")], at=now, kev=True)

    brief = await _brief(estate, "run")
    summary = PlainNarrator().executive_summary(brief)

    assert summary.count("linked to CISA KEV") == 1


async def test_findings_without_a_known_severity_are_counted(estate, now):
    await estate.scan("example.com", "run", at=now)
    await estate.activity("run", RAN_VULNS)
    await estate.vulns("run", [("sqli", "high")], at=now)

    brief = await _brief(estate, "run")
    narrator = PlainNarrator()

    unrated = narrator._position(replace(brief, severity={"unknown": 1}))
    assert unrated.startswith("The scan recorded 1 finding of unknown severity.")
    mixed = narrator._position(replace(brief, severity={"high": 2, "unknown": 1}))
    assert mixed.startswith("The scan recorded 2 high and 1 unknown-severity findings.")


async def test_a_scan_without_web_asset_coverage_does_not_report_zero(estate, now):
    await estate.scan("example.com", "run", at=now)

    brief = await _brief(estate, "run")

    assert brief.headline == "Web assets were not assessed."
