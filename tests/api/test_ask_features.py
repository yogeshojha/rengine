from __future__ import annotations

import json
import uuid

import pytest

from app.services.ask import tools
from app.services.ask.estate import service as estate_service
from app.services.ask.estate.service import reply as estate_reply
from app.services.ask.service import reply as asset_reply
from mcp import registry, telemetry
from mcp.capabilities import Capability
from mcp.context import TokenIdentity, ToolContext
from shared.definitions.ask import TraceStatus
from shared.definitions.features import DEFAULT_FEATURES, Feature, not_granted, offered
from shared.models.ask import AskQuestion, EstateQuestion
from shared.models.user import User
from tests.conftest import ask_threads

pytestmark = pytest.mark.api

AI_REFUSED = "AI is not granted to this account."


async def _frames(stream) -> list[tuple[str, dict]]:
    out = []
    async for chunk in stream:
        head, data = chunk.strip().split("\n", 1)
        out.append((head.removeprefix("event: "), json.loads(data[len("data: ") :])))
    return out


@pytest.fixture
def unlocked(monkeypatch):
    async def free(_thread_id):
        return "t"

    async def release(_thread_id, _token):
        return None

    monkeypatch.setattr(estate_service.busy, "claim", free)
    monkeypatch.setattr(estate_service.busy, "release", release)


async def _replies(estate, user: User) -> tuple[list, list]:
    target = await estate.target("ask.example")
    threads = await ask_threads(estate, "feat", user.id, target)
    asked = await _frames(
        asset_reply(
            estate.session,
            thread_id=threads["thread_id"],
            user=user,
            question=AskQuestion(text="why?", scan_id=uuid.uuid4()),
        )
    )
    across = await _frames(
        estate_reply(
            estate.session,
            thread_id=threads["estate_thread_id"],
            user=user,
            question=EstateQuestion(text="why?"),
        )
    )
    return asked, across


async def test_ask_refuses_an_account_without_ai(estate, unlocked):
    member = await estate.member(estate.project_id)
    assert not_granted(Feature.AI) == AI_REFUSED

    asked, across = await _replies(estate, member)

    assert asked == [("error", {"message": AI_REFUSED})]
    assert across == [("error", {"message": AI_REFUSED})]


async def test_ask_lets_an_account_with_ai_past_the_feature(estate, unlocked):
    member = await estate.member(
        estate.project_id, features=[*DEFAULT_FEATURES, Feature.AI]
    )

    asked, across = await _replies(estate, member)

    assert asked[0][0] == "error"
    assert asked[0][1]["message"] != AI_REFUSED
    assert across[0][0] == "error"
    assert across[0][1]["message"] != AI_REFUSED


async def test_an_unknown_thread_is_not_found_before_the_feature(estate, unlocked):
    member = await estate.member(estate.project_id)
    asked = await _frames(
        asset_reply(
            estate.session,
            thread_id=uuid.uuid4(),
            user=member,
            question=AskQuestion(text="why?", scan_id=uuid.uuid4()),
        )
    )
    assert asked == [("error", {"message": "Thread not found."})]


async def test_the_ask_identity_carries_the_account_features(estate):
    member = await estate.member(estate.project_id)
    admin = await estate.session.get(User, estate.user_id)

    held = tools.identity_for(member, estate.project_id, uuid.uuid4()).features
    assert held == frozenset(f.value for f in DEFAULT_FEATURES)
    assert Feature.AI.value not in held

    every = tools.identity_for(admin, estate.project_id, uuid.uuid4()).features
    assert every == frozenset(spec.key.value for spec in offered(None))


def test_ask_offers_no_tool_that_needs_a_feature():
    assert all(spec.feature is None for spec in tools.offered())
    assert [s.name for s in tools.offered(frozenset())] == [
        s.name for s in tools.offered()
    ]


async def test_ask_refuses_a_tool_the_account_lacks(monkeypatch):
    async def record(_call):
        return None

    async def touch(**_kwargs):
        return None

    monkeypatch.setattr(telemetry, "record", record)
    monkeypatch.setattr(telemetry, "touch", touch)
    widened = registry.specs_for({Capability.READ.value, Capability.WRITE.value})
    monkeypatch.setattr(tools, "offered", lambda _features=None: widened)
    token = TokenIdentity(
        id=uuid.uuid4(),
        name="ask",
        project_id=uuid.uuid4(),
        capabilities=frozenset({Capability.READ.value, Capability.WRITE.value}),
        targets=frozenset({uuid.uuid4()}),
        features=frozenset(),
    )
    ctx = ToolContext(session=None, token=token, ui_base_url="", client="ask")

    text, step = await tools.call(ctx, "record_triage", {})

    assert text == "Triage is not granted to this account."
    assert step.status == TraceStatus.FAILED.value
    assert step.detail == text
