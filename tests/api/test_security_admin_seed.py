from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import DEFAULT_ADMIN_PASSWORD, settings
from app.utils import helpers
from shared.models.user import User

pytestmark = pytest.mark.api


@pytest.mark.parametrize("password", [DEFAULT_ADMIN_PASSWORD, "short", ""])
def test_the_first_admin_needs_a_real_password(monkeypatch, password):
    monkeypatch.setattr(settings, "DEBUG", False)
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", password)
    with pytest.raises(RuntimeError, match="ADMIN_PASSWORD"):
        helpers.check_admin_password()


def test_a_generated_admin_password_is_accepted(monkeypatch):
    monkeypatch.setattr(settings, "DEBUG", False)
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", "f3a9c1d27be84e05")
    helpers.check_admin_password()


async def test_two_api_processes_seed_one_admin(durable, engine, monkeypatch):
    monkeypatch.setattr(settings, "DEBUG", False)
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", "f3a9c1d27be84e05")
    monkeypatch.setattr(
        helpers,
        "async_db_session",
        async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False),
    )
    hashed: list[str] = []
    real = helpers.hash_password
    monkeypatch.setattr(
        helpers, "hash_password", lambda value: hashed.append(value) or real(value)
    )
    await asyncio.gather(helpers.create_initial_admin(), helpers.create_initial_admin())
    assert await durable.scalar(select(func.count()).select_from(User)) == 1
    assert len(hashed) == 1
