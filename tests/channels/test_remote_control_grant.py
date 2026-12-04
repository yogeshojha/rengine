from __future__ import annotations

import pytest

from channels import commands, settings, stepup
from channels.base import Inbound
from channels.dispatch import Dispatcher
from channels.models import ChannelChat
from mcp import limits, telemetry
from mcp.capabilities import Capability
from shared.definitions.channels import UNGATED_COMMANDS, CommandSource
from shared.definitions.features import DEFAULT_FEATURES, Feature
from toolbox import registry

REFUSED = "Remote control is not granted to this account."


class _Channel:
    kind = "telegram"

    def __init__(self) -> None:
        self.sent: list[str] = []

    async def reply(self, _external_id, lines) -> None:
        self.sent.append(" ".join(s.text for ln in lines for s in ln))


@pytest.fixture
def quiet(monkeypatch):
    async def nothing(*_args, **_kwargs):
        return None

    monkeypatch.setattr(stepup, "take", nothing)
    monkeypatch.setattr(Dispatcher, "_touch", staticmethod(nothing))


async def _send(
    estate, user, text: str, capability: str = Capability.READ.value
) -> list[str]:
    channel = _Channel()
    chat = ChannelChat(
        channel="telegram",
        external_id="1",
        user_id=user.id,
        project_id=estate.project_id,
        capabilities=[capability],
    )
    inbound = Inbound(
        external_id="1",
        username=None,
        first_name=None,
        text=text,
        message_id=None,
        private=True,
    )
    await Dispatcher(channel, None, "http://ui")._run(
        estate.session,
        settings.ChannelSettings(ceiling={capability: True}),
        chat,
        user,
        inbound,
        commands.parse(text),
    )
    return channel.sent


def test_the_ungated_commands_are_served():
    assert set(commands.catalog()) >= UNGATED_COMMANDS


@pytest.mark.parametrize("text", ["/scans", "/vulns", "/progress"])
async def test_a_command_needs_remote_control(estate, quiet, text):
    member = await estate.member()
    assert await _send(estate, member, text) == [REFUSED]


async def test_help_answers_without_remote_control(estate, quiet):
    member = await estate.member()
    sent = await _send(estate, member, "/help")
    assert sent
    assert REFUSED not in sent


async def test_an_administrator_holds_remote_control(estate, quiet):
    from shared.models.user import User  # noqa: PLC0415

    admin = await estate.session.get(User, estate.user_id)
    granted = await estate.member(features=(*DEFAULT_FEATURES, Feature.REMOTE_CONTROL))
    for user in (admin, granted):
        sent = await _send(estate, user, "/help")
        assert sent
        assert REFUSED not in sent


def _lookup_command(*, touches: bool):
    return next(
        spec
        for spec in commands.catalog().values()
        if spec.source == CommandSource.TOOLBOX.value
        and registry.get(spec.tool or "").touches_target is touches
    )


@pytest.fixture
def spent(monkeypatch):
    calls: list[str] = []

    async def counted(*_args, **_kwargs):
        calls.append("rate")
        return False

    async def held(*_args, **_kwargs):
        calls.append("step-up")

    async def nothing(*_args, **_kwargs):
        return None

    monkeypatch.setattr(limits, "exceeded", counted)
    monkeypatch.setattr(stepup, "in_grace", nothing)
    monkeypatch.setattr(stepup, "hold", held)
    monkeypatch.setattr(telemetry, "record", nothing)
    return calls


@pytest.mark.parametrize(
    ("touches", "features", "missing"),
    [
        (False, (), "Toolbox"),
        (True, (Feature.TOOLBOX,), "Scanning"),
    ],
)
async def test_a_chat_lookup_needs_the_toolbox_features(
    estate, quiet, spent, touches, features, missing
):
    spec = _lookup_command(touches=touches)
    member = await estate.member(features=(Feature.REMOTE_CONTROL, *features))
    member.totp_enabled = True
    await estate.session.flush()
    sent = await _send(
        estate,
        member,
        f"/{spec.name} example.com",
        capability=spec.capability,
    )
    assert sent == [
        f"/{spec.name} is not available. {missing} is not granted to this account."
    ]
    assert spent == []
