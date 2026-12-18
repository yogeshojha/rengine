from __future__ import annotations

from typing import Annotated

import httpx
import pytest
from fastapi import Depends, FastAPI
from sqlalchemy.exc import TimeoutError as SATimeoutError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import database
from app.core.db_errors import timeout_handler

pytestmark = pytest.mark.api


def test_connect_args_carries_lock_timeout():
    args = database.connect_args("api")
    assert args["server_settings"]["lock_timeout"] == str(
        database.LOCK_TIMEOUT_SECONDS * 1000
    )


async def test_every_api_connection_carries_a_client_timeout():
    async with database.engine.connect() as conn:
        raw = await conn.get_raw_connection()
        config = raw.driver_connection._config

    assert config.command_timeout == database.COMMAND_TIMEOUT_SECONDS


async def test_a_database_that_does_not_answer_is_a_503():
    app = FastAPI()

    @app.get("/hung")
    async def hung(session: Annotated[AsyncSession, Depends(database.get_session)]):
        raise TimeoutError

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
        response = await client.get("/hung")

    assert response.status_code == 503
    assert response.json()["detail"] == database.DATABASE_UNAVAILABLE


async def test_a_session_that_cannot_close_keeps_the_answer(monkeypatch):
    class _Hung:
        async def close(self):
            raise TimeoutError

    monkeypatch.setattr(database, "async_db_session", _Hung)
    app = FastAPI()

    @app.get("/done")
    async def done(session: Annotated[object, Depends(database.get_session)]):
        return {"ok": True}

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
        response = await client.get("/done")

    assert response.status_code == 200


async def test_a_route_with_its_own_session_answers_503_on_a_timeout():
    app = FastAPI()
    app.add_exception_handler(TimeoutError, timeout_handler)

    @app.get("/own-session")
    async def own_session():
        raise TimeoutError

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
        response = await client.get("/own-session")

    assert response.status_code == 503
    assert response.json()["detail"] == database.DATABASE_UNAVAILABLE


async def test_pool_exhaustion_timeout_answers_503():
    app = FastAPI()
    app.add_exception_handler(SATimeoutError, timeout_handler)

    @app.get("/pool-timeout")
    async def pool_timeout(
        session: Annotated[AsyncSession, Depends(database.get_session)],
    ):
        raise SATimeoutError("QueuePool limit of size 10 overflow 20 reached")

    @app.get("/own-pool-timeout")
    async def own_pool_timeout():
        raise SATimeoutError("QueuePool limit of size 10 overflow 20 reached")

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
        r1 = await client.get("/pool-timeout")
        r2 = await client.get("/own-pool-timeout")

    assert r1.status_code == 503
    assert r1.json()["detail"] == database.DATABASE_UNAVAILABLE
    assert r2.status_code == 503
    assert r2.json()["detail"] == database.DATABASE_UNAVAILABLE
