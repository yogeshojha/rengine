from __future__ import annotations

import json
import uuid
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.services.ask import engine
from shared.definitions.ai import AIFeatureKey, AITask
from shared.definitions.ask import ENGINE_HISTORY_TURNS, MessageRole, StreamEvent
from shared.enums.instance import AIProvider
from shared.enums.scan import Intensity
from shared.models.ask import EngineDraft, EngineQuestion, EngineTurn
from shared.services.ai import AIError, agent
from shared.services.ai.agent import CALL, DONE, RESULT, TEXT, AgentEvent
from shared.services.ai.config import AIConfig
from stages.presets import Preset

pytestmark = pytest.mark.api

CFG = AIConfig(
    provider=AIProvider.OPENAI.value,
    api_key="fake",
    model="test-model",
    features={AIFeatureKey.ASK.value: True},
)
USER = SimpleNamespace(id=uuid.uuid4())
REFUSED = "The provider refused the key."


def work(**draft) -> engine.Workspace:
    return engine.Workspace(EngineDraft(name="Recon", **draft))


def changed(space: engine.Workspace) -> dict:
    return {(c.stage, c.field): (c.before, c.after) for c in space.changes()}


def test_update_stage_enables_and_sets_a_list():
    space = work()
    text, ok, label = space.call(
        engine.UPDATE_STAGE,
        {"stage": "port_scan", "settings": '{"enabled": true, "profile": "top-1000"}'},
    )
    assert ok
    assert label == "Port scan updated"
    assert "top-1000" in text
    space.call(
        engine.UPDATE_STAGE,
        {"stage": "subdomain_discovery", "settings": {"passive_tools": ["subfinder"]}},
    )
    assert changed(space) == {
        ("port_scan", "enabled"): (False, True),
        ("port_scan", "profile"): ("exposure", "top-1000"),
        ("subdomain_discovery", "passive_tools"): (
            ["subfinder", "crtname"],
            ["subfinder"],
        ),
    }


def test_toggle_is_labelled_by_its_state():
    space = work()
    args = {"stage": "screenshot", "settings": '{"enabled": false}'}
    assert space.call(engine.UPDATE_STAGE, args)[2] == "Screenshots disabled"
    assert space.call(engine.UPDATE_STAGE, args) == (
        "Screenshots already has these values.",
        True,
        "",
    )


@pytest.mark.parametrize(
    "args",
    [
        {"stage": "nope", "settings": "{}"},
        {"stage": "port_scan", "settings": "not json"},
        {"stage": "port_scan", "settings": "[]"},
        {"stage": "port_scan", "settings": '{"speed": 3}'},
        {"stage": "port_scan", "settings": '{"profile": "everything"}'},
        {"stage": "http_probe", "settings": '{"enabled": false}'},
    ],
)
def test_a_refused_update_changes_nothing(args):
    space = work()
    _text, ok, label = space.call(engine.UPDATE_STAGE, args)
    assert (ok, label) == (False, "")
    assert space.changes() == []


def test_reset_returns_a_stage_to_defaults():
    space = work(stages={"port_scan": {"enabled": True, "profile": "full"}})
    assert (
        space.call(engine.RESET_STAGE, {"stage": "port_scan"})[2] == "Port scan reset"
    )
    assert changed(space) == {
        ("port_scan", "enabled"): (True, False),
        ("port_scan", "profile"): ("full", "exposure"),
    }


def test_set_engine_cleans_text_and_checks_intensity():
    space = work()
    assert not space.call(engine.SET_ENGINE, {"intensity": "loud"})[1]
    assert not space.call(engine.SET_ENGINE, {"name": "  "})[1]
    assert not space.call(engine.SET_ENGINE, {})[1]
    _text, ok, label = space.call(
        engine.SET_ENGINE,
        {"name": "Quiet\n recon", "intensity": Intensity.PASSIVE.value},
    )
    assert ok
    assert label == "Engine name and intensity set"
    assert changed(space) == {
        (None, "name"): ("Recon", "Quiet recon"),
        (None, "intensity"): (Intensity.NORMAL.value, Intensity.PASSIVE.value),
    }


def test_preset_replaces_every_stage():
    space = work(stages={"port_scan": {"enabled": True}})
    assert space.call(engine.USE_PRESET, {"preset": Preset.BLANK.value})[1]
    summary = space.summary()
    assert summary["stages_on"] == ["http_probe", "ip_enrichment"]
    assert ("port_scan", "enabled") in changed(space)
    assert not space.call(engine.USE_PRESET, {"preset": "nope"})[1]


def test_plan_names_what_runs_and_why_not():
    space = work(intensity=Intensity.PASSIVE.value)
    text, ok, label = space.call(engine.PREVIEW_PLAN, {"target_type": "domain"})
    assert ok
    assert label == "Plan checked for domain targets"
    assert "subdomain_discovery" in text.split("\n", 1)[0]
    assert "port_scan: Skipped at passive intensity." in text
    assert not space.call(engine.PREVIEW_PLAN, {"target_type": "planet"})[1]


def test_an_invalid_draft_is_refused():
    with pytest.raises(HTTPException):
        work(stages={"nope": {}})
    with pytest.raises(HTTPException):
        work(intensity="loud")
    with pytest.raises(ValidationError):
        EngineDraft(name="x", tool_options={"nuclei": "-x"})


def test_history_alternates_and_starts_on_a_question():
    turns = [
        EngineTurn(role=MessageRole.ASSISTANT, text="stray"),
        EngineTurn(role=MessageRole.USER, text="enable port scan"),
        EngineTurn(role=MessageRole.ASSISTANT, text=""),
        EngineTurn(role=MessageRole.USER, text="and screenshots"),
        EngineTurn(role=MessageRole.ASSISTANT, text="Both are on."),
        EngineTurn(role=MessageRole.USER, text="unanswered"),
    ]
    assert engine.history(turns) == [
        {"role": "user", "content": "enable port scan\n\nand screenshots"},
        {"role": "assistant", "content": "Both are on."},
    ]


def test_question_caps_history():
    turn = {"role": "user", "text": "x"}
    with pytest.raises(ValidationError):
        EngineQuestion(
            text="x", draft={"name": "x"}, history=[turn] * (ENGINE_HISTORY_TURNS + 1)
        )


def test_the_catalog_names_every_stage_and_tool():
    text = engine.system()
    for entry in engine._entries().values():
        assert f"{entry.name}: {entry.title}" in text
        for tool in entry.tools:
            assert tool in text


def test_every_engine_tool_fits_gemini():
    def bad(schema, path="") -> list[str]:
        out = []
        if isinstance(schema, dict):
            for key, value in schema.items():
                if key in {"title", "default", "additionalProperties", "anyOf"}:
                    out.append(f"{path}.{key}")
                out += bad(value, f"{path}.{key}")
        elif isinstance(schema, list):
            for item in schema:
                out += bad(item, path)
        return out

    for tool in engine.agent_tools():
        assert bad(agent.google_schema(tool.schema)) == [], tool.name


# ---------- stream ----------


def frames(chunks: list[str]) -> list[tuple[str, dict]]:
    out = []
    for chunk in chunks:
        event, data = chunk.strip().split("\n", 1)
        out.append((event.removeprefix("event: "), json.loads(data[6:])))
    return out


@pytest.fixture
def provider(monkeypatch):
    @asynccontextmanager
    async def session():
        yield None

    monkeypatch.setattr(engine, "async_db_session", session)
    monkeypatch.setattr(engine, "load_config_async", AsyncMock(return_value=CFG))
    monkeypatch.setattr(engine.limits, "exceeded", AsyncMock(return_value=False))
    monkeypatch.setattr(engine.budget, "over_daily", AsyncMock(return_value=False))
    seen: dict = {}

    def install(script):
        async def converse(cfg, **kwargs):
            seen.update(kwargs)
            async for event in script(kwargs["call_tool"]):
                yield event

        monkeypatch.setattr(engine, "converse", converse)
        return seen

    return install


async def ask(question: EngineQuestion) -> list[tuple[str, dict]]:
    space = engine.Workspace(question.draft)
    return frames(
        [c async for c in engine.reply(user=USER, question=question, work=space)]
    )


QUESTION = EngineQuestion(text="turn on port scanning", draft={"name": "Recon"})


async def test_reply_streams_steps_and_returns_the_net_changes(provider):
    async def script(call_tool):
        yield AgentEvent(TEXT, text="Enabling it now.")
        args = {"stage": "port_scan", "settings": '{"enabled": true}'}
        yield AgentEvent(CALL, name=engine.UPDATE_STAGE, args=args)
        text, ok = await call_tool(engine.UPDATE_STAGE, args)
        yield AgentEvent(RESULT, name=engine.UPDATE_STAGE, text=text, ok=ok)
        yield AgentEvent(TEXT, text="Port scan is on.")
        yield AgentEvent(DONE, model="test-model")

    seen = provider(script)
    out = await ask(QUESTION)
    assert [event for event, _ in out] == [
        StreamEvent.DELTA.value,
        StreamEvent.TRACE.value,
        StreamEvent.DELTA.value,
        StreamEvent.DONE.value,
    ]
    assert out[1][1] == {"index": 0, "label": "Port scan enabled", "ok": True}
    assert out[-1][1] == {
        "text": "Port scan is on.",
        "changes": [
            {"stage": "port_scan", "field": "enabled", "before": False, "after": True}
        ],
        "model": "test-model",
    }
    assert seen["task"] == AITask.ASK.value
    assert seen["stable_system"] is True
    assert seen["messages"][-1]["content"].endswith("turn on port scanning")
    assert '"stages_off"' in seen["messages"][-1]["content"]


async def test_a_refused_call_is_shown_and_changes_nothing(provider):
    async def script(call_tool):
        args = {"stage": "http_probe", "settings": '{"enabled": false}'}
        yield AgentEvent(CALL, name=engine.UPDATE_STAGE, args=args)
        text, ok = await call_tool(engine.UPDATE_STAGE, args)
        yield AgentEvent(RESULT, name=engine.UPDATE_STAGE, text=text, ok=ok)
        yield AgentEvent(TEXT, text="HTTP probe runs in every scan.")
        yield AgentEvent(DONE)

    provider(script)
    out = await ask(QUESTION)
    assert out[0] == (
        StreamEvent.TRACE.value,
        {"index": 0, "label": "Change not applied", "ok": False},
    )
    assert out[-1][1]["changes"] == []


async def test_cross_check_uses_the_deep_task(provider):
    async def script(_call_tool):
        yield AgentEvent(TEXT, text="It lists subdomains.")
        yield AgentEvent(DONE)

    seen = provider(script)
    await ask(QUESTION.model_copy(update={"intelligent": True}))
    assert seen["task"] == AITask.ASK_DEEP.value


async def test_no_text_and_no_change_is_an_error(provider):
    async def script(_call_tool):
        yield AgentEvent(DONE)

    provider(script)
    assert await ask(QUESTION) == [
        (StreamEvent.ERROR.value, {"message": engine.NO_ANSWER})
    ]


async def test_a_provider_error_reaches_the_stream(provider):
    async def script(_call_tool):
        raise AIError(REFUSED)
        yield

    provider(script)
    assert await ask(QUESTION) == [(StreamEvent.ERROR.value, {"message": REFUSED})]


async def test_the_daily_budget_refuses(provider, monkeypatch):
    provider(None)
    monkeypatch.setattr(engine.budget, "over_daily", AsyncMock(return_value=True))
    out = await ask(QUESTION)
    assert out[0][0] == StreamEvent.ERROR.value
    assert "questions a day" in out[0][1]["message"]


def test_update_stage_adds_and_removes_list_values():
    space = work()
    space.call(
        engine.UPDATE_STAGE,
        {
            "stage": "subdomain_discovery",
            "settings": '{"passive_tools": {"add": ["amass"], "remove": ["subfinder"]}}',
        },
    )
    assert changed(space) == {
        ("subdomain_discovery", "passive_tools"): (
            ["subfinder", "crtname"],
            ["crtname", "amass"],
        )
    }
    _text, ok, _label = space.call(
        engine.UPDATE_STAGE,
        {"stage": "subdomain_discovery", "settings": {"passive_tools": {"add": ["x"]}}},
    )
    assert not ok
    assert space.stages["subdomain_discovery"]["passive_tools"] == ["crtname", "amass"]


def test_always_on_stage_refuses_a_falsy_enabled():
    space = work()
    for value in (0, "false", "off"):
        _text, ok, _label = space.call(
            engine.UPDATE_STAGE, {"stage": "http_probe", "settings": {"enabled": value}}
        )
        assert not ok
    assert space.changes() == []


def test_oversized_draft_is_refused():
    stages = {"subdomain_discovery": {"passive_tools": ["subfinder"] * 5000}}
    with pytest.raises(HTTPException) as caught:
        work(stages=stages)
    assert caught.value.status_code == 400


async def test_changes_with_no_text_are_described_by_their_steps(provider):
    async def script(call_tool):
        for stage, on in (("port_scan", True), ("screenshot", False)):
            args = {"stage": stage, "settings": {"enabled": on}}
            yield AgentEvent(CALL, name=engine.UPDATE_STAGE, args=args)
            text, ok = await call_tool(engine.UPDATE_STAGE, args)
            yield AgentEvent(RESULT, name=engine.UPDATE_STAGE, text=text, ok=ok)
        yield AgentEvent(DONE)

    provider(script)
    out = await ask(QUESTION)
    assert out[-1][0] == StreamEvent.DONE.value
    assert out[-1][1]["text"] == "Port scan enabled. Screenshots disabled."
    assert len(out[-1][1]["changes"]) == 2
