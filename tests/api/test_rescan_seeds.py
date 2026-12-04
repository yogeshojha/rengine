from __future__ import annotations

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.services.rescan import RescanService
from app.services.vulnerability import VulnerabilityService, seed_value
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
