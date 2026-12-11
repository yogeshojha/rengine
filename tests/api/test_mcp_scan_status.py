from __future__ import annotations

import uuid

import pytest

from mcp.capabilities import Capability
from mcp.context import TokenIdentity, ToolContext
from mcp.tools.scan_runs import ROLLUP, ScanStatus, StatusInput
from shared.definitions.surface import (
    SURFACE_COUNT_COLUMNS,
    SURFACE_LABELS,
    SurfaceDimension,
)
from shared.models.scan import Scan

pytestmark = pytest.mark.api

SECRETS = SURFACE_LABELS[SurfaceDimension.SECRETS.value]


def test_the_rollup_reads_one_count_column_of_every_counted_dimension():
    assert set(ROLLUP) == set(SURFACE_COUNT_COLUMNS)
    for key, column in ROLLUP.items():
        assert column in SURFACE_COUNT_COLUMNS[key]


async def test_scan_status_counts_the_secrets_of_the_run(estate, now):
    sid = await estate.scan("example.com", "run", at=now)
    scan = await estate.session.get(Scan, sid)
    scan.secrets_found = 7
    await estate.session.flush()
    token = TokenIdentity(
        id=uuid.uuid4(),
        name="agent",
        project_id=estate.project_id,
        capabilities=frozenset({Capability.READ.value}),
        issued_by=estate.user_id,
    )
    ctx = ToolContext(session=estate.session, token=token, ui_base_url="")

    result = await ScanStatus().run(ctx, StatusInput(scan=str(sid)))

    assert result.data["found_so_far"][SECRETS] == 7
    found = next(block for block in result.blocks if block.title == "Found so far")
    assert [(fact.label, fact.value) for fact in found.facts] == [(SECRETS, "7")]
