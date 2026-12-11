from __future__ import annotations

import asyncio

import pytest

from app.core.database import (
    COMMAND_TIMEOUT_SECONDS,
    CONNECT_TIMEOUT_SECONDS,
    connect_args,
)
from channels.telegram.listener import TelegramListener

pytestmark = pytest.mark.channels


def test_the_channels_engine_bounds_its_database_calls():
    args = connect_args("channels")
    assert args["timeout"] == CONNECT_TIMEOUT_SECONDS
    assert args["command_timeout"] == COMMAND_TIMEOUT_SECONDS
    assert args["server_settings"]["application_name"].endswith("-channels")


async def test_the_listener_survives_settings_it_cannot_read(monkeypatch):
    listener = TelegramListener(sessions=None, ui_base="")
    stop = asyncio.Event()
    published: list[bool] = []
    reads = 0

    async def config():
        nonlocal reads
        reads += 1
        if reads == 2:
            stop.set()
        raise TimeoutError

    async def publish(enabled: bool) -> None:
        published.append(enabled)

    async def no_wait(*_args) -> None:
        return None

    monkeypatch.setattr(listener, "_config", config)
    monkeypatch.setattr(listener, "_publish", publish)
    monkeypatch.setattr(listener, "_sleep", no_wait)

    await listener.run(stop)

    assert reads == 2
    assert published == [True, True]
    assert listener._last_error == "TimeoutError"
