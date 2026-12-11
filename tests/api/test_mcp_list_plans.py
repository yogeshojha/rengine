from __future__ import annotations

import uuid

import pytest

from mcp.capabilities import Capability
from mcp.context import TokenIdentity, ToolContext
from mcp.tools.list_plans import ContextsInput, ListContexts
from shared.models.scan_context import ScanContext

pytestmark = pytest.mark.api


async def test_list_contexts_names_the_rate_limit_by_its_unit(estate):
    estate.session.add(
        ScanContext(
            project_id=estate.project_id,
            created_by=estate.user_id,
            name="Throttled",
            global_rate_limit_override=20,
        )
    )
    await estate.session.flush()
    token = TokenIdentity(
        id=uuid.uuid4(),
        name="agent",
        project_id=estate.project_id,
        capabilities=frozenset({Capability.READ.value}),
        issued_by=estate.user_id,
    )
    ctx = ToolContext(session=estate.session, token=token, ui_base_url="")

    result = await ListContexts().run(ctx, ContextsInput())

    assert [row["rate_limit_per_second"] for row in result.data] == [20]
