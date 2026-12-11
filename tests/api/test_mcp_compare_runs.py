from __future__ import annotations

import uuid
from datetime import timedelta

import pytest

from mcp.capabilities import Capability
from mcp.context import TokenIdentity, ToolContext
from mcp.tools.compare_runs import CompareRuns, Input
from shared.definitions.compare import Comparability
from shared.definitions.surface import SurfaceDimension

pytestmark = pytest.mark.api

VULNS = SurfaceDimension.VULNERABILITIES.value


async def test_a_dimension_one_run_did_not_scan_lists_no_changes(estate, now):
    old = now - timedelta(hours=2)
    a = await estate.scan("example.com", "first", at=old)
    b = await estate.scan("example.com", "second", at=now)
    await estate.vulns("second", [("cve-a", "high")], at=now)
    await estate.activity("first", {"http_probe": "success"})
    await estate.activity(
        "second", {"http_probe": "success", "vulnerability_scan": "success"}
    )
    token = TokenIdentity(
        id=uuid.uuid4(),
        name="agent",
        project_id=estate.project_id,
        capabilities=frozenset({Capability.READ.value}),
        issued_by=estate.user_id,
    )
    ctx = ToolContext(session=estate.session, token=token, ui_base_url="")

    result = await CompareRuns().run(
        ctx, Input(current=str(b), baseline=str(a), dimension=VULNS)
    )

    read = next(d for d in result.data["dimensions"] if d["dimension"] == VULNS)
    assert read["comparability"] == Comparability.NOT_COVERED.value
    assert result.data["changes"] == []
    assert result.data["changes_total"] == 0
