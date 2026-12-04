from __future__ import annotations

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.services.rescan import RescanService
from app.services.vulnerability import VulnerabilityService, seed_value
from shared.definitions.rescan import ASSET_NOUN, SEED_KIND_NOUN, SeedKind, seed_noun
from shared.definitions.surface import SurfaceDimension
from shared.enums.target import TargetType
from shared.models.scan import RescanCreate
from shared.models.vulnerability import Vulnerability, VulnerabilityFilter
from shared.services.asset_query import QueryScope

pytestmark = pytest.mark.api

ADDRESS = "172.29.0.13"
VULNS = SurfaceDimension.VULNERABILITIES.value


async def _finding_on_a_port(estate, now) -> None:
    await estate.target(ADDRESS, TargetType.IP)
    await estate.scan(ADDRESS, "census", at=now, config={"target_type": "ip"})
    await estate.vulns("census", [("juice", "high")], at=now, host=ADDRESS)
    row = await estate.session.scalar(
        select(Vulnerability).where(Vulnerability.scan_id == estate.scans["census"])
    )
    row.matched_at = f"http://{ADDRESS}:3000/rest/products/search?q=1"
    row.ip = ADDRESS
    row.port = 3000
    await estate.session.flush()


async def test_a_finding_seeds_its_origin_with_the_port(estate, now):
    await _finding_on_a_port(estate, now)
    scan = estate.scans["census"]

    seeds = await VulnerabilityService(estate.session).seeds(
        QueryScope((scan,), project_id=estate.project_id), VulnerabilityFilter(), 10
    )

    assert seeds == [(f"http://{ADDRESS}:3000", scan)]


def test_a_malformed_origin_falls_back_to_the_address():
    assert seed_value("http://[2001:db8::1", None, "2001:db8::1") == "2001:db8::1"
    assert seed_value(None, "a.example.com", None) == "a.example.com"


async def test_a_malformed_origin_does_not_fail_the_selection(estate, now):
    await _finding_on_a_port(estate, now)
    scan = estate.scans["census"]
    await estate.vulns("census", [("manual", "low")], at=now, host=ADDRESS)
    row = await estate.session.scalar(
        select(Vulnerability).where(Vulnerability.fingerprint == "manual")
    )
    row.matched_at = "http://[2001:db8::1"
    await estate.session.flush()

    seeds = await VulnerabilityService(estate.session).seeds(
        QueryScope((scan,), project_id=estate.project_id), VulnerabilityFilter(), 10
    )

    assert sorted(seeds) == sorted([(f"http://{ADDRESS}:3000", scan), (ADDRESS, scan)])


async def test_a_seed_the_launch_refuses_is_refused_by_the_preview(estate, now):
    await _finding_on_a_port(estate, now)
    service = RescanService(estate.session)
    refused = RescanCreate(
        parent_scan_id=estate.scans["census"],
        dimension=VULNS,
        assets=["4b1c0d9e-finding"],
    )

    with pytest.raises(HTTPException) as raised:
        await service.preview(refused, estate.project_id)
    assert raised.value.status_code == 400
    assert "not accepted" in raised.value.detail

    accepted = RescanCreate(
        parent_scan_id=estate.scans["census"],
        dimension=VULNS,
        assets=[f"http://{ADDRESS}:3000"],
    )
    preview = await service.preview(accepted, estate.project_id)
    assert preview.matched == 1


async def test_two_origins_of_one_host_count_as_one_web_asset(estate, now):
    await estate.target("example.com")
    await estate.scan("example.com", "web", at=now)
    await estate.hosts("web", ["a.example.com"], at=now)
    service = RescanService(estate.session)
    both = RescanCreate(
        parent_scan_id=estate.scans["web"],
        dimension=VULNS,
        assets=["http://a.example.com", "https://a.example.com"],
    )

    preview = await service.preview(both, estate.project_id)

    assert preview.asset_count == 1
    assert preview.matched is None
    assert (preview.noun, preview.noun_plural) == ("web asset", "web assets")
    assert [t.count for t in preview.targets] == [1]


async def test_an_address_origin_is_counted_as_an_address(estate, now):
    await _finding_on_a_port(estate, now)
    preview = await RescanService(estate.session).preview(
        RescanCreate(
            parent_scan_id=estate.scans["census"],
            dimension=VULNS,
            assets=[f"http://{ADDRESS}:3000"],
        ),
        estate.project_id,
    )

    assert preview.asset_count == 1
    assert preview.noun == SEED_KIND_NOUN[SeedKind.ADDRESS.value][0]


def test_mixed_seed_kinds_take_the_generic_noun():
    kinds = {SeedKind.HOST.value, SeedKind.ADDRESS.value}
    assert seed_noun(kinds) == ASSET_NOUN
