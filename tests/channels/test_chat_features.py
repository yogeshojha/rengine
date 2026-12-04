from __future__ import annotations

import uuid

import pytest

from channels import commands, dispatch, settings, stepup
from channels.base import Inbound
from channels.dispatch import Dispatcher
from channels.identity import identity_for
from channels.models import ChannelChat
from mcp.capabilities import Capability
from shared.definitions.features import DEFAULT_FEATURES, Feature, label, offered
from shared.models.user import User
from shared.services.project_access import EVERY_PROJECT


class _Channel:
    kind = "telegram"

    def __init__(self):
        self.sent: list[list[str]] = []

    async def reply(self, _external_id, lines):
        self.sent.append(["".join(s.text for s in ln) for ln in lines])


@pytest.fixture
def calls(monkeypatch) -> list:
    recorded: list = []

    async def record(call):
        recorded.append(call)

    async def take(_kind, _external_id):
        return None

    async def remaining(_kind, _external_id):
        return 0

    monkeypatch.setattr(dispatch.telemetry, "record", record)
    monkeypatch.setattr(stepup, "take", take)
    monkeypatch.setattr(stepup, "grace_remaining", remaining)
    return recorded


async def _say(estate, user: User, text: str) -> list[str]:
    channel = _Channel()
    chat = ChannelChat(
        channel="telegram",
        external_id=f"x{uuid.uuid4().hex[:8]}",
        user_id=user.id,
        project_id=estate.project_id,
        capabilities=[Capability.READ.value],
    )
    inbound = Inbound(
        external_id=chat.external_id,
        username=None,
        first_name=None,
        text=text,
        message_id=None,
        private=True,
    )
    parsed = commands.parse(text)
    await Dispatcher(channel, None, "http://ui")._run(
        estate.session, settings.read(None), chat, user, inbound, parsed
    )
    return channel.sent[-1]


async def test_a_command_without_remote_control_is_refused(estate, flush_only, calls):
    member = await estate.member(estate.project_id)

    assert await _say(estate, member, "/scan example.com") == [
        "Remote control is not granted to this account."
    ]
    assert await _say(estate, member, "/projects") == [
        "Remote control is not granted to this account."
    ]
    assert calls[0].refused is True
    assert calls[0].tool == "start_scan"
    assert calls[0].detail == "Remote control is not granted to this account."


async def test_help_whoami_and_unpair_answer_without_remote_control(
    estate, flush_only, calls
):
    member = await estate.member(estate.project_id)

    shown = await _say(estate, member, "/help")
    usages = {text.split(" · ")[0] for text in shown if text.startswith("/")}
    assert usages == {"/help", "/start", "/whoami", "/unpair"}

    whoami = await _say(estate, member, "/whoami")
    features = ", ".join(label(f) for f in DEFAULT_FEATURES)
    assert f"Features: {features}" in whoami

    assert await _say(estate, member, "/help scan") == [
        "Remote control is not granted to this account."
    ]


async def test_a_command_names_the_feature_the_account_lacks(estate, flush_only, calls):
    member = await estate.member(estate.project_id, features=[Feature.REMOTE_CONTROL])

    assert await _say(estate, member, "/scan example.com") == [
        "/scan is not available. Scanning is not granted to this account."
    ]
    assert await _say(estate, member, "/whois example.com") == [
        "/whois is not available. Toolbox is not granted to this account."
    ]
    assert await _say(estate, member, "/add a.example") == [
        "/add is not available. Target editing is not granted to this account."
    ]
    assert [c.detail for c in calls] == [
        "/scan is not available. Scanning is not granted to this account.",
        "/whois is not available. Toolbox is not granted to this account.",
        "/add is not available. Target editing is not granted to this account.",
    ]
    assert all(c.refused for c in calls)


async def test_a_lookup_that_sends_traffic_needs_scanning(estate, flush_only, calls):
    member = await estate.member(
        estate.project_id, features=[Feature.REMOTE_CONTROL, Feature.TOOLBOX]
    )
    assert await _say(estate, member, "/http example.com") == [
        "/http is not available. Scanning is not granted to this account."
    ]


async def test_an_administrator_reaches_the_capability_check(estate, flush_only, calls):
    admin = await estate.session.get(User, estate.user_id)

    reply = await _say(estate, admin, "/scan example.com")

    assert reply[0].startswith("/scan needs the launch capability.")
    whoami = await _say(estate, admin, "/whoami")
    every = ", ".join(spec.label for spec in offered(None))
    assert f"Features: {every}" in whoami


async def test_the_chat_identity_carries_the_account_features(estate):
    member = await estate.member(estate.project_id, features=[Feature.SCANS])
    admin = await estate.session.get(User, estate.user_id)
    chat = ChannelChat(
        channel="telegram",
        external_id="1",
        user_id=member.id,
        project_id=estate.project_id,
        capabilities=[Capability.READ.value],
    )

    held = identity_for(chat, member, {"read": True}, EVERY_PROJECT).features
    assert held == frozenset({Feature.SCANS.value})
    every = identity_for(chat, admin, {"read": True}, EVERY_PROJECT).features
    assert every == frozenset(spec.key.value for spec in offered(None))
