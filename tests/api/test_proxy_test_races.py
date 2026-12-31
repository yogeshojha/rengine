from __future__ import annotations

import uuid

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.services.proxy import ProxyService, _encrypt_endpoints
from shared.models.proxy import Proxy, ProxyEndpoint, ProxyTestResult

pytestmark = pytest.mark.api


def _endpoints(host: str) -> list[ProxyEndpoint]:
    return [ProxyEndpoint(scheme="http", host=host, port=8080)]


async def _seed(durable: AsyncSession, user_id: uuid.UUID) -> uuid.UUID:
    proxy_id = uuid.uuid4()
    durable.add(
        Proxy(
            id=proxy_id,
            name=f"Pool-{proxy_id.hex[:6]}",
            is_active=True,
            is_default=False,
            endpoints_encrypted=_encrypt_endpoints(_endpoints("198.51.100.1")),
            endpoint_count=1,
            created_by=user_id,
        )
    )
    await durable.commit()
    durable.expunge_all()
    return proxy_id


async def _answer_after(engine, statement) -> ProxyTestResult:
    """What a probe does: another request changes the pool while it is in flight."""
    async with async_sessionmaker(engine, expire_on_commit=False)() as other:
        await other.execute(statement)
        await other.commit()
    return ProxyTestResult(success=True, message="Proxy reachable.")


async def test_a_pool_deleted_during_the_test_is_not_an_error(
    engine, durable_estate, durable, monkeypatch
):
    proxy_id = await _seed(durable, durable_estate.user_id)

    async def _probe(self, ep, url):
        return await _answer_after(engine, sa.delete(Proxy).where(Proxy.id == proxy_id))

    monkeypatch.setattr(ProxyService, "_probe", _probe)

    result = await ProxyService(durable).test(proxy_id)

    assert result.success is True


async def test_a_pool_replaced_during_the_test_keeps_no_stale_answer(
    engine, durable_estate, durable, monkeypatch
):
    proxy_id = await _seed(durable, durable_estate.user_id)
    replaced = _encrypt_endpoints(_endpoints("198.51.100.2"))

    async def _probe(self, ep, url):
        return await _answer_after(
            engine,
            sa.update(Proxy)
            .where(Proxy.id == proxy_id)
            .values(endpoints_encrypted=replaced),
        )

    monkeypatch.setattr(ProxyService, "_probe", _probe)

    await ProxyService(durable).test(proxy_id)

    row = (
        await durable.execute(
            sa.select(Proxy)
            .where(Proxy.id == proxy_id)
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    assert row.last_test_at is None
    assert row.last_test_ok is None


async def test_an_untouched_pool_records_its_answer(
    durable_estate, durable, monkeypatch
):
    proxy_id = await _seed(durable, durable_estate.user_id)

    async def _probe(self, ep, url):
        return ProxyTestResult(success=True, message="Proxy reachable.")

    monkeypatch.setattr(ProxyService, "_probe", _probe)

    await ProxyService(durable).test(proxy_id)

    row = (
        await durable.execute(
            sa.select(Proxy)
            .where(Proxy.id == proxy_id)
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    assert row.last_test_ok is True
    assert row.last_test_at is not None
