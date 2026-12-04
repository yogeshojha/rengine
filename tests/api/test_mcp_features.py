from __future__ import annotations

import uuid

import pytest

from mcp import registry, server, telemetry
from mcp.capabilities import CAPABILITY_ORDER, Capability
from mcp.context import TokenIdentity, ToolContext
from mcp.errors import CapabilityError, FeatureError, InvalidParamsError
from mcp.tools.base import Tool
from mcp.tools.start_scan import _target_of
from shared.definitions.features import Feature, not_granted

pytestmark = pytest.mark.api

FEATURE_PINNED: dict[str, Feature | None] = {
    "add_target": Feature.TARGETS,
    "cancel_scan": Feature.SCANS,
    "compare_runs": None,
    "cve_exposure": None,
    "delete_target": Feature.DELETE,
    "describe_query_language": None,
    "domain_posture": None,
    "explain_finding": None,
    "focused_rescan": Feature.SCANS,
    "group_assets": None,
    "list_contexts": None,
    "list_engines": None,
    "list_projects": None,
    "list_targets": None,
    "pause_scan": Feature.SCANS,
    "plan_scan": None,
    "query_assets": None,
    "record_triage": Feature.TRIAGE,
    "resolve_target": None,
    "resume_scan": Feature.SCANS,
    "scan_coverage": None,
    "scan_status": None,
    "start_scan": Feature.SCANS,
    "surface_brief": None,
    "update_target": Feature.TARGETS,
    "what_changed": None,
}

READ_ONLY = {Capability.READ.value, Capability.PLAN.value}
EVERY_CAPABILITY = frozenset(CAPABILITY_ORDER)


def test_every_tool_is_pinned_to_its_feature():
    assert set(FEATURE_PINNED) == set(registry.registry())
    for name, spec in registry.registry().items():
        pinned = FEATURE_PINNED[name]
        assert spec.feature == (pinned.value if pinned else None), name


def test_every_writing_tool_names_a_feature():
    for name, spec in registry.registry().items():
        if spec.capability in READ_ONLY:
            continue
        assert spec.feature in {f.value for f in Feature}, name


def test_the_registry_refuses_a_writing_tool_without_a_feature():
    class Unmarked(Tool):
        name = "unmarked"
        title = "Unmarked"
        description = "Writes."
        capability = Capability.WRITE.value

        async def run(self, _ctx, _args):
            return None

    with pytest.raises(registry.ToolRegistrationError, match="feature"):
        registry._validate(Unmarked)

    class Misnamed(Unmarked):
        feature = "launch_everything"

    with pytest.raises(registry.ToolRegistrationError, match="unknown feature"):
        registry._validate(Misnamed)


def _token(features: frozenset[str] | None) -> TokenIdentity:
    return TokenIdentity(
        id=uuid.uuid4(),
        name="telegram:@op",
        project_id=None,
        capabilities=EVERY_CAPABILITY,
        features=features,
    )


def _ctx(features: frozenset[str] | None, session=None) -> ToolContext:
    return ToolContext(
        session=session, token=_token(features), ui_base_url="", client="telegram"
    )


@pytest.fixture
def recorded(monkeypatch) -> list[telemetry.CallRecord]:
    calls: list[telemetry.CallRecord] = []

    async def record(call):
        calls.append(call)

    async def touch(**_kwargs):
        return None

    monkeypatch.setattr(telemetry, "record", record)
    monkeypatch.setattr(telemetry, "touch", touch)
    return calls


async def test_invoke_refuses_a_tool_whose_feature_the_account_lacks(recorded):
    ctx = _ctx(frozenset({Feature.TARGETS.value}))
    with pytest.raises(FeatureError) as raised:
        await server.invoke(ctx, "start_scan", {})

    assert raised.value.message == "Scanning is not granted to this account."
    assert len(recorded) == 1
    entry = recorded[0]
    assert entry.refused is True
    assert entry.ok is False
    assert entry.tool == "start_scan"
    assert entry.detail == not_granted(Feature.SCANS)
    assert entry.capability == Capability.LAUNCH.value


@pytest.mark.parametrize("features", [None, frozenset({Feature.SCANS.value})])
async def test_a_held_feature_reaches_argument_validation(recorded, features):
    with pytest.raises(InvalidParamsError):
        await server.invoke(_ctx(features), "start_scan", {})
    assert recorded[0].refused is False


async def test_the_capability_is_judged_before_the_feature(recorded):
    token = TokenIdentity(
        id=uuid.uuid4(),
        name="agent",
        project_id=None,
        capabilities=frozenset({Capability.READ.value}),
        features=frozenset(),
    )
    ctx = ToolContext(session=None, token=token, ui_base_url="", client="http")
    with pytest.raises(CapabilityError) as raised:
        await server.invoke(ctx, "delete_target", {})
    assert "write capability" in raised.value.message


def test_tools_list_hides_tools_the_account_lacks():
    listed = {t["name"] for t in server._tools(_ctx(frozenset()))}
    assert listed == {n for n, f in FEATURE_PINNED.items() if f is None}

    scans = {t["name"] for t in server._tools(_ctx(frozenset({Feature.SCANS.value})))}
    assert "start_scan" in scans
    assert "add_target" not in scans

    assert {t["name"] for t in server._tools(_ctx(None))} == set(FEATURE_PINNED)


def test_an_agent_token_holds_every_feature():
    token = _token(None)
    assert all(token.holds(f.value) for f in Feature)
    assert token.holds(None)
    assert not _token(frozenset()).holds(Feature.SCANS.value)


def _operator(estate, capabilities, features) -> ToolContext:
    token = TokenIdentity(
        id=uuid.uuid4(),
        name="telegram:@op",
        project_id=estate.project_id,
        capabilities=capabilities,
        issued_by=estate.user_id,
        features=features,
    )
    return ToolContext(
        session=estate.session, token=token, ui_base_url="", client="telegram"
    )


async def test_start_scan_adds_a_target_only_with_target_editing(estate, recorded):
    existing = await estate.target("known.example")
    scans_only = _ctx(frozenset({Feature.SCANS.value}), estate.session)

    assert await _target_of(scans_only, "known.example", estate.project_id) == {
        "target_id": existing
    }
    with pytest.raises(FeatureError) as raised:
        await _target_of(scans_only, "fresh.example", estate.project_id)
    assert raised.value.message == (
        "fresh.example is not a target in this project. "
        "Target editing is not granted to this account."
    )

    both = _ctx(frozenset({Feature.SCANS.value, Feature.TARGETS.value}), estate.session)
    assert await _target_of(both, "fresh.example", estate.project_id) == {
        "target_value": "fresh.example"
    }

    invoked = _operator(estate, EVERY_CAPABILITY, frozenset({Feature.SCANS.value}))
    with pytest.raises(FeatureError) as refused:
        await server.invoke(invoked, "start_scan", {"target": "fresh.example"})
    assert refused.value.message == raised.value.message
    entry = recorded[-1]
    assert entry.tool == "start_scan"
    assert entry.refused is True
    assert entry.ok is False
    assert entry.detail == raised.value.message


async def test_a_capability_refused_inside_a_tool_is_recorded_as_refused(
    estate, recorded
):
    read_launch = frozenset({Capability.READ.value, Capability.LAUNCH.value})
    invoked = _operator(estate, read_launch, None)
    with pytest.raises(CapabilityError) as refused:
        await server.invoke(invoked, "start_scan", {"target": "fresh.example"})
    assert "write capability" in refused.value.message
    assert recorded[-1].refused is True
