from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.services.rescan import RescanService
from shared.definitions.new_checks import NEW_CHECKS_KEY
from shared.definitions.rescan import SeedKind
from shared.definitions.scan_surface import ROOT_TIERS, SurfaceState
from shared.definitions.surface import SurfaceDimension
from shared.definitions.vulnerabilities import CoverageStatus, Protocol
from shared.enums.scan import ScanScope
from shared.models.recheck import AssetRecheck
from shared.models.scan import Scan
from shared.models.scan_surface import ScanSurfaceItem
from shared.models.vuln_template import VulnTemplate
from shared.services.recheck import compute_rechecks, seed_key, seed_keys

pytestmark = pytest.mark.api

HOST = "a.example.com"


async def _rescan(
    estate, now, *, scanned: bool, seed: dict | None = None
) -> AssetRecheck:
    await estate.scan("example.com", "census", at=now)
    await estate.vulns("census", [("a", "critical")], at=now, host=HOST)
    estate.session.add(
        VulnTemplate(
            template_id="a",
            path="http/test-rechecks/a.yaml",
            name="A",
            severity="critical",
            protocol=Protocol.HTTP.value,
            tags=["cve"],
        )
    )
    sid = await estate.scan(
        "example.com",
        "again",
        at=now,
        scope=ScanScope.FOCUSED.value,
        config={
            "seed_assets": [seed or {"kind": SeedKind.HOST.value, "value": HOST}],
            "_dimension": SurfaceDimension.VULNERABILITIES.value,
        },
    )
    scan = await estate.session.get(Scan, sid)
    scan.parent_scan_id = estate.scans["census"]
    await estate.activity("again", {"vulnerability_scan": "success"}, at=now)
    if scanned:
        estate.session.add(
            ScanSurfaceItem(
                scan_id=sid,
                target_id=scan.target_id,
                project_id=estate.project_id,
                value=f"https://{HOST}",
                host=HOST,
                state=SurfaceState.SCANNED.value,
                tiers_done=dict.fromkeys(ROOT_TIERS, CoverageStatus.COMPLETED.value),
            )
        )
    await estate.session.flush()
    await estate.session.run_sync(lambda s: compute_rechecks(s, s.get(Scan, sid)))
    return await estate.session.scalar(
        select(AssetRecheck).where(AssetRecheck.scan_id == sid)
    )


async def test_a_finding_the_rescan_did_not_test_is_not_gone(estate, now):
    row = await _rescan(estate, now, scanned=False)
    [findings] = [c for c in row.changes if c["field"] == "findings"]
    assert findings["after"] == "1 not tested"
    assert row.changed is False


async def test_the_api_marks_a_finding_the_rescan_did_not_test(estate, now):
    await _rescan(estate, now, scanned=False)
    [read] = await RescanService(estate.session).rechecks(
        estate.scans["census"], estate.project_id
    )
    [findings] = [c for c in read.changes if c.field == "findings"]
    assert findings.untested is True
    assert read.changed is False


async def test_a_finding_the_rescan_tested_and_missed_is_gone(estate, now):
    row = await _rescan(estate, now, scanned=True)
    [findings] = [c for c in row.changes if c["field"] == "findings"]
    assert findings["after"] == "1 gone"
    assert row.changed is True


async def test_a_url_seed_is_rechecked_as_its_host(estate, now):
    seed = {"kind": SeedKind.URL.value, "value": f"http://{HOST}:3000"}
    row = await _rescan(estate, now, scanned=True, seed=seed)
    assert (row.asset_kind, row.asset_key) == (SeedKind.HOST.value, HOST)
    [findings] = [c for c in row.changes if c["field"] == "findings"]
    assert findings["after"] == "1 gone"


def test_a_url_seed_on_an_address_is_rechecked_as_the_address():
    seed = {"kind": SeedKind.URL.value, "value": "http://172.29.0.13:3000"}
    assert seed_key(seed) == (SeedKind.ADDRESS.value, "172.29.0.13")
    assert seed_keys([seed, {**seed, "value": "https://172.29.0.13:8443"}]) == [
        (SeedKind.ADDRESS.value, "172.29.0.13")
    ]


async def test_a_finding_a_follow_up_found_is_not_new(estate, now):
    census = await estate.scan("example.com", "census", at=now - timedelta(hours=3))
    follow_up = await estate.scan(
        "example.com",
        "follow-up",
        at=now - timedelta(hours=2),
        scope=ScanScope.FOCUSED.value,
        config={NEW_CHECKS_KEY: True},
    )
    (await estate.session.get(Scan, follow_up)).parent_scan_id = census
    await estate.vulns("follow-up", [("b", "high")], at=now, host=HOST)
    sid = await estate.scan(
        "example.com",
        "again",
        at=now,
        scope=ScanScope.FOCUSED.value,
        config={
            "seed_assets": [{"kind": SeedKind.HOST.value, "value": HOST}],
            "_dimension": SurfaceDimension.VULNERABILITIES.value,
        },
    )
    (await estate.session.get(Scan, sid)).parent_scan_id = census
    await estate.vulns("again", [("b", "high")], at=now, host=HOST)
    await estate.activity("again", {"vulnerability_scan": "success"}, at=now)
    await estate.session.flush()

    await estate.session.run_sync(lambda s: compute_rechecks(s, s.get(Scan, sid)))
    row = await estate.session.scalar(
        select(AssetRecheck).where(AssetRecheck.scan_id == sid)
    )

    assert row.changed is False
    assert not [c for c in row.changes if c["field"] == "findings"]


async def test_a_follow_up_of_a_newer_run_is_not_the_baseline(estate, now):
    older = await estate.scan("example.com", "older", at=now - timedelta(hours=5))
    newer = await estate.scan("example.com", "newer", at=now - timedelta(hours=3))
    follow_up = await estate.scan(
        "example.com",
        "follow-up",
        at=now - timedelta(hours=2),
        scope=ScanScope.FOCUSED.value,
        config={NEW_CHECKS_KEY: True},
    )
    (await estate.session.get(Scan, follow_up)).parent_scan_id = newer
    await estate.vulns("follow-up", [("b", "high")], at=now, host=HOST)
    sid = await estate.scan(
        "example.com",
        "again",
        at=now,
        scope=ScanScope.FOCUSED.value,
        config={
            "seed_assets": [{"kind": SeedKind.HOST.value, "value": HOST}],
            "_dimension": SurfaceDimension.VULNERABILITIES.value,
        },
    )
    (await estate.session.get(Scan, sid)).parent_scan_id = older
    await estate.vulns("again", [("b", "high")], at=now, host=HOST)
    await estate.activity("again", {"vulnerability_scan": "success"}, at=now)
    await estate.session.flush()

    await estate.session.run_sync(lambda s: compute_rechecks(s, s.get(Scan, sid)))
    row = await estate.session.scalar(
        select(AssetRecheck).where(AssetRecheck.scan_id == sid)
    )

    [findings] = [c for c in row.changes if c["field"] == "findings"]
    assert findings["after"] == "+1 new"
