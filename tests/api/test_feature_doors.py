from __future__ import annotations

import httpx
import pytest

from app.api.deps import get_current_user
from app.config import API_V1_PREFIX
from app.core.database import get_session
from app.main import app
from app.services.connector import ConnectorService
from connectors.handoff import Handoff
from shared.definitions.features import Feature, not_granted
from shared.models.secret import Secret
from shared.services.asset_query.withheld import withholding
from shared.services.scan_resolve import MASK

pytestmark = pytest.mark.api

VALUE = "zq7Kd2Lm9Pw4Xr8Tn3Vb6Hj1Sg5Fc0Ya"
HOST = "www.example.com"


@pytest.fixture
async def as_user(estate):
    held: dict[str, object] = {}

    async def session():
        yield estate.session

    app.dependency_overrides[get_session] = session
    app.dependency_overrides[get_current_user] = lambda: held["user"]

    async def send(user, method, path, params=None, body=None):
        held["user"] = user
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            return await c.request(
                method, API_V1_PREFIX + path, params=params or {}, json=body
            )

    yield send
    app.dependency_overrides.clear()


async def test_a_batch_naming_a_new_target_needs_target_editing(estate, as_user):
    await estate.target("example.com")
    member = await estate.member(estate.project_id, features=[Feature.SCANS.value])
    params = {"project_id": str(estate.project_id)}

    refused = await as_user(
        member, "POST", "/scans/batch", params, {"target_values": ["new.example.org"]}
    )
    assert (refused.status_code, refused.json()["detail"]) == (
        403,
        not_granted(Feature.TARGETS),
    )

    known = await as_user(
        member, "POST", "/scans/batch", params, {"target_values": ["example.com"]}
    )
    assert known.status_code != 403, known.text


async def test_a_handoff_carries_no_secret_value_to_a_masked_caller(estate, now):
    scan_id = await estate.scan("example.com", "run", at=now)
    estate.session.add(
        Secret(
            project_id=estate.project_id,
            scan_id=scan_id,
            target_id=estate.targets["example.com"],
            fingerprint="f" * 32,
            kind="generic",
            group="auth",
            value=VALUE,
            host=HOST,
            url=f"https://{HOST}/app.js",
            discovered_at=now,
        )
    )
    await estate.session.flush()
    sent = Handoff(
        url=f"https://{HOST}/app.js",
        method="GET",
        label="app.js",
        request=f"GET /app.js HTTP/1.1\r\nHost: {HOST}\r\n\r\n",
        response=f"HTTP/1.1 200 OK\r\n\r\nconst key = '{VALUE}';",
    )
    service = ConnectorService(estate.session)

    with withholding(True):
        [masked] = await service._withheld([sent], estate.project_id)
    assert VALUE not in masked.response
    assert MASK in masked.response
    assert masked.request == sent.request
