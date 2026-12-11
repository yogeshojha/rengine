from __future__ import annotations

import pytest

from channels import pairing
from channels import service as channel_service
from channels.models import PairingApprove
from channels.service import ChannelService
from shared.definitions.channels import ChannelKind
from shared.definitions.features import DEFAULT_FEATURES, Feature, stored

CHANNEL = ChannelKind.TELEGRAM.value


@pytest.fixture
def quiet(monkeypatch):
    async def take(_channel, code):
        return {
            "code": code,
            "external_id": "515151",
            "display": "@analyst",
            "username": "analyst",
            "first_name": "An",
        }

    async def notify(*_args, **_kwargs):
        return None

    monkeypatch.setattr(pairing, "take", take)
    monkeypatch.setattr(channel_service.telegram_driver, "notify", notify)


async def _pair(estate, user_id):
    service = ChannelService(estate.session, CHANNEL)
    await service.approve(
        "K3M8-P2QW",
        PairingApprove(user_id=user_id, project_id=estate.project_id),
        estate.user_id,
    )
    return service


async def test_a_chat_of_an_administrator_holds_remote_control(estate, quiet):
    service = await _pair(estate, estate.user_id)
    assert [chat.remote_control for chat in await service.chats()] == [True]


async def test_a_chat_reads_the_stored_grant_of_its_account(estate, quiet):
    user = await estate.member(
        features=[*DEFAULT_FEATURES, Feature.REMOTE_CONTROL],
    )
    service = await _pair(estate, user.id)
    assert [chat.remote_control for chat in await service.chats()] == [True]

    user.features = stored(DEFAULT_FEATURES)
    await estate.session.flush()
    assert [chat.remote_control for chat in await service.chats()] == [False]


async def test_a_chat_of_a_deactivated_account_holds_no_remote_control(estate, quiet):
    user = await estate.member(
        features=[*DEFAULT_FEATURES, Feature.REMOTE_CONTROL],
    )
    service = await _pair(estate, user.id)

    user.is_active = False
    await estate.session.flush()
    assert [chat.remote_control for chat in await service.chats()] == [False]
