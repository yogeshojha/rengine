from __future__ import annotations

import uuid

import pytest

from channels import commands, pairing
from channels import service as channel_service
from channels.models import (
    BotInfo,
    ChannelChatUpdate,
    ChannelSettingsUpdate,
    PairingApprove,
)
from channels.service import ChannelConfigError, ChannelService
from mcp import telemetry
from mcp.models import McpCeiling
from shared.definitions.channels import ChannelKind, ChatState
from shared.definitions.features import DEFAULT_FEATURES, Feature, stored
from shared.enums.api_key import APIProvider
from shared.models.api_key import APIKey
from shared.utils.crypto import encrypt_secret

CHANNEL = ChannelKind.TELEGRAM.value
REMOTE_CONTROL = (*DEFAULT_FEATURES, Feature.REMOTE_CONTROL)


@pytest.fixture
def quiet(monkeypatch):
    """No Redis pairing state, no Telegram calls."""

    async def take(_channel, code):
        return {
            "code": code,
            "external_id": "424242",
            "display": "@operator",
            "username": "operator",
            "first_name": "Op",
        }

    async def notify(*_args, **_kwargs):
        return None

    monkeypatch.setattr(pairing, "take", take)
    monkeypatch.setattr(channel_service.telegram_driver, "notify", notify)


async def test_approve_pairs_the_chat_to_an_account(estate, quiet):
    service = ChannelService(estate.session, CHANNEL)
    chat = await service.approve(
        "H7K2-Q9XZ",
        PairingApprove(
            user_id=estate.user_id,
            project_id=estate.project_id,
            capabilities=["read", "plan"],
        ),
        estate.user_id,
    )
    assert chat.state == ChatState.ACTIVE.value
    assert chat.external_id == "424242"
    assert chat.capabilities == ["read", "plan"]
    assert chat.project_id == estate.project_id
    assert chat.totp_enabled is False
    assert chat.effective_capabilities == ["read"]


async def test_approve_refuses_a_capability_above_the_ceiling(estate, quiet):
    service = ChannelService(estate.session, CHANNEL)
    with pytest.raises(
        ChannelConfigError, match="Launch is off in the channel ceiling"
    ):
        await service.approve(
            "H7K2-Q9XZ",
            PairingApprove(
                user_id=estate.user_id,
                project_id=estate.project_id,
                capabilities=["read", "launch"],
            ),
            estate.user_id,
        )


async def test_approve_refuses_an_unknown_account_or_project(estate, quiet):
    service = ChannelService(estate.session, CHANNEL)
    with pytest.raises(ChannelConfigError, match="account"):
        await service.approve(
            "H7K2-Q9XZ",
            PairingApprove(user_id=uuid.uuid4(), project_id=estate.project_id),
            estate.user_id,
        )
    with pytest.raises(ChannelConfigError, match="project"):
        await service.approve(
            "H7K2-Q9XZ",
            PairingApprove(user_id=estate.user_id, project_id=uuid.uuid4()),
            estate.user_id,
        )


async def test_approve_refuses_a_project_the_account_does_not_open(estate, quiet):
    other = await estate.sibling()
    user = await estate.member(features=REMOTE_CONTROL)
    service = ChannelService(estate.session, CHANNEL)
    with pytest.raises(ChannelConfigError, match="project"):
        await service.approve(
            "H7K2-Q9XZ",
            PairingApprove(user_id=user.id, project_id=other.project_id),
            estate.user_id,
        )
    chat = await service.approve(
        "H7K2-Q9XZ",
        PairingApprove(user_id=user.id, project_id=estate.project_id),
        estate.user_id,
    )
    with pytest.raises(ChannelConfigError, match="project"):
        await service.update_chat(
            chat.id, ChannelChatUpdate(project_id=other.project_id)
        )


async def test_approve_refuses_an_account_without_remote_control(estate, quiet):
    user = await estate.member()
    service = ChannelService(estate.session, CHANNEL)
    with pytest.raises(ChannelConfigError) as refused:
        await service.approve(
            "H7K2-Q9XZ",
            PairingApprove(user_id=user.id, project_id=estate.project_id),
            estate.user_id,
        )
    assert str(refused.value) == f"Remote control is not granted to {user.username}."
    assert await service.chats() == []


async def test_a_chat_reads_whether_its_account_holds_remote_control(estate, quiet):
    user = await estate.member(features=REMOTE_CONTROL)
    service = ChannelService(estate.session, CHANNEL)
    chat = await service.approve(
        "H7K2-Q9XZ",
        PairingApprove(user_id=user.id, project_id=estate.project_id),
        estate.user_id,
    )
    assert chat.remote_control is True
    user.features = stored(DEFAULT_FEATURES)
    await estate.session.flush()
    assert [row.remote_control for row in await service.chats()] == [False]


async def test_lowering_the_ceiling_narrows_every_chat(estate, quiet):
    service = ChannelService(estate.session, CHANNEL)
    await service.update(
        ChannelSettingsUpdate(ceiling=McpCeiling(plan=True, write=True, launch=False)),
        estate.user_id,
    )
    chat = await service.approve(
        "H7K2-Q9XZ",
        PairingApprove(
            user_id=estate.user_id,
            project_id=estate.project_id,
            capabilities=["read", "plan", "write"],
        ),
        estate.user_id,
    )
    assert chat.capabilities == ["read", "plan", "write"]
    await service.update(
        ChannelSettingsUpdate(ceiling=McpCeiling(plan=True, write=False, launch=False)),
        estate.user_id,
    )
    rows = await service.chats()
    assert rows[0].capabilities == ["read", "plan"]


def test_the_command_catalog_names_each_command_feature():
    rows = {row.name: row for row in ChannelService.commands()}
    assert rows["scan"].features == [Feature.SCANS.value]
    assert rows["http"].features == [Feature.TOOLBOX.value, Feature.SCANS.value]
    assert rows["help"].features == []


async def test_revoke_and_delete(estate, quiet):
    service = ChannelService(estate.session, CHANNEL)
    chat = await service.approve(
        "H7K2-Q9XZ",
        PairingApprove(user_id=estate.user_id, project_id=estate.project_id),
        estate.user_id,
    )
    revoked = await service.revoke_chat(chat.id)
    assert revoked.state == ChatState.REVOKED.value
    with pytest.raises(ChannelConfigError, match="active"):
        await service.update_chat(chat.id, ChannelChatUpdate(capabilities=["read"]))
    await service.delete_chat(chat.id)
    assert await service.chats() == []


async def test_the_api_key_is_the_bot_token_and_never_returned(estate):
    token = "1234567890:AAFxYz0123456789abcdefghijklmnopqrst"
    estate.session.add(
        APIKey(provider=APIProvider.TELEGRAM, key_value=encrypt_secret(token))
    )
    await estate.session.flush()
    service = ChannelService(estate.session, CHANNEL)
    status = await service.status()
    assert status.configured is True
    assert status.secret_masked == "1234567890:••••••••"
    assert token not in status.model_dump_json()


async def test_starting_needs_a_token(estate):
    service = ChannelService(estate.session, CHANNEL)
    with pytest.raises(ChannelConfigError, match="API key"):
        await service.update(ChannelSettingsUpdate(enabled=True), estate.user_id)


def test_the_command_catalog_is_served():
    rows = ChannelService.commands()
    names = {row.name for row in rows}
    assert {"help", "scan", "progress", "vulns", "whois"} <= names
    scan = next(r for r in rows if r.name == "scan")
    assert scan.usage.startswith("/scan <target>")
    assert scan.group == "scans"
    assert any(
        a["name"] == "target" and a["required"] for a in commands.get("scan").args()
    )


async def test_a_chat_call_is_found_behind_newer_calls_from_other_clients(
    estate, monkeypatch
):
    mark = uuid.uuid4().hex[:8]
    monkeypatch.setattr(telemetry, "CALLS_KEY", f"test:mcp:calls:{mark}")
    record = telemetry.CallRecord(
        token_id=uuid.uuid4(),
        token_name="chat",
        client=CHANNEL,
        tool=mark,
        ok=True,
        duration_ms=1,
    )
    await telemetry.record(record)
    for _ in range(20):
        await telemetry.record(
            telemetry.CallRecord(
                token_id=uuid.uuid4(),
                token_name="agent",
                client="http",
                tool="query_assets",
                ok=True,
                duration_ms=1,
            )
        )

    rows = await ChannelService(estate.session, CHANNEL).calls(limit=5)
    await telemetry.async_client().delete(telemetry.CALLS_KEY)

    assert any(row.tool == mark for row in rows), "a cut before the filter hides it"


BOT_A = BotInfo(id="1001", username="ops_bot", name="Ops")
BOT_B = BotInfo(id="2002", username="other_bot", name="Other")
TOKEN = "100100:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"


@pytest.fixture
def bot(monkeypatch):
    current = {"info": BOT_A}

    async def verify(_token):
        return current["info"]

    async def clear(_channel):
        return None

    monkeypatch.setattr(channel_service.telegram_driver, "verify", verify)
    monkeypatch.setattr(pairing, "clear", clear)
    return current


async def _paired(service, estate):
    return await service.approve(
        "H7K2-Q9XZ",
        PairingApprove(user_id=estate.user_id, project_id=estate.project_id),
        estate.user_id,
    )


async def test_connect_stores_the_token_and_starts_the_listener(estate, quiet, bot):
    service = ChannelService(estate.session, CHANNEL)
    status = await service.connect(TOKEN, estate.user_id)
    assert status.configured
    assert status.enabled
    assert status.bot == BOT_A
    assert await service._token() == TOKEN


async def test_connect_refuses_a_malformed_token(estate, quiet, bot):
    service = ChannelService(estate.session, CHANNEL)
    with pytest.raises(ChannelConfigError, match="Not a Telegram bot token"):
        await service.connect("not-a-token", estate.user_id)


async def test_a_different_bot_drops_every_pairing(estate, quiet, bot):
    service = ChannelService(estate.session, CHANNEL)
    await service.connect(TOKEN, estate.user_id)
    await _paired(service, estate)
    await service.connect(TOKEN, estate.user_id)
    assert len(await service.chats()) == 1
    bot["info"] = BOT_B
    await service.connect(TOKEN, estate.user_id)
    assert await service.chats() == []


async def test_disconnect_removes_the_key_and_the_chats(estate, quiet, bot):
    service = ChannelService(estate.session, CHANNEL)
    await service.connect(TOKEN, estate.user_id)
    await _paired(service, estate)
    status = await service.disconnect(estate.user_id)
    assert not status.configured
    assert not status.enabled
    assert status.bot is None
    assert await service.chats() == []
    assert await service._token() is None
