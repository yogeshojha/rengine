"""Triage and Deletion refused over the app, after the project check."""

from __future__ import annotations

import uuid

import httpx
import pytest

from app.api.deps import get_current_user
from app.config import API_V1_PREFIX
from app.core.database import get_session
from app.main import app
from shared.definitions.features import DEFAULT_FEATURES, Feature, not_granted
from shared.models.user import User

pytestmark = pytest.mark.api

ANY = str(uuid.uuid4())

# (method, path, sends project_id, body)
TRIAGE_CALLS = [
    ("PATCH", "/vulnerabilities/triage/abc", True, {}),
    ("POST", "/vulnerabilities/triage/bulk", True, {}),
    ("PATCH", "/lookalikes/triage", True, {}),
    ("PATCH", "/cloud-storage/triage", True, {}),
    ("PATCH", "/targets/estate/triage", True, {}),
    ("POST", "/interest/rules", True, {}),
    ("PATCH", f"/interest/rules/{ANY}", True, {}),
    ("DELETE", f"/interest/rules/{ANY}", True, None),
    ("POST", "/interest/dismiss", False, {}),
    ("POST", "/interest/dismiss/bulk", False, {}),
    ("DELETE", f"/interest/dismissals/{ANY}", True, None),
    ("POST", f"/connectors/{ANY}/candidates/state", True, {}),
    ("POST", f"/connectors/{ANY}/discovered/dismiss", True, {}),
    ("POST", "/notes", True, {}),
    ("PATCH", f"/notes/{ANY}", True, {}),
    ("DELETE", f"/notes/{ANY}", True, None),
]

DELETION_CALLS = [
    ("DELETE", f"/scans/{ANY}", True, None),
    ("DELETE", f"/targets/{ANY}", False, None),
    ("DELETE", f"/targets/{ANY}/seeds/{ANY}", False, None),
    ("DELETE", f"/tags/{ANY}", False, None),
    ("DELETE", f"/organizations/{ANY}", False, None),
    ("POST", "/surface/delete", True, {}),
]

CALLS = [(Feature.TRIAGE, *c) for c in TRIAGE_CALLS] + [
    (Feature.DELETE, *c) for c in DELETION_CALLS
]

# the project is read from the body's dimension, inside the handler
CHECKED_IN_HANDLER = frozenset({"/surface/delete"})


class Client:
    def __init__(self, estate):
        self.estate = estate
        self.user: User | None = None

    async def send(self, method, path, params, body):
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            return await c.request(
                method, API_V1_PREFIX + path, params=params, json=body
            )


@pytest.fixture
async def client(estate):
    holder = Client(estate)

    async def session():
        yield estate.session

    app.dependency_overrides[get_session] = session
    app.dependency_overrides[get_current_user] = lambda: holder.user
    yield holder
    app.dependency_overrides.clear()


def _without(feature: Feature) -> list[str]:
    return [f.value for f in DEFAULT_FEATURES if f is not feature]


@pytest.mark.parametrize(("feature", "method", "path", "scoped", "body"), CALLS)
async def test_a_user_without_the_feature_is_refused(
    client, estate, feature, method, path, scoped, body
):
    client.user = await estate.member(estate.project_id, features=_without(feature))
    params = {"project_id": str(estate.project_id)} if scoped else {}
    response = await client.send(method, path, params, body)
    assert (response.status_code, response.json()["detail"]) == (
        403,
        not_granted(feature),
    )


@pytest.mark.parametrize(
    ("feature", "method", "path", "scoped", "body"),
    [c for c in CALLS if c[3] and c[2] not in CHECKED_IN_HANDLER],
)
async def test_an_unopened_project_answers_404_before_the_refusal(
    client, estate, feature, method, path, scoped, body
):
    other = await estate.sibling(name="Closed")
    client.user = await estate.member(estate.project_id, features=_without(feature))
    for project in (other.project_id, uuid.uuid4()):
        response = await client.send(method, path, {"project_id": str(project)}, body)
        assert response.status_code == 404, (method, path, response.text)


@pytest.mark.parametrize(("feature", "method", "path", "scoped", "body"), CALLS)
async def test_a_holder_passes_the_gate(
    client, estate, feature, method, path, scoped, body
):
    client.user = await estate.member(estate.project_id, features=[feature.value])
    params = {"project_id": str(estate.project_id)} if scoped else {}
    response = await client.send(method, path, params, body)
    assert response.status_code != 403, (method, path, response.text)


async def test_an_administrator_holds_both(client, estate):
    admin = await estate.session.get(User, estate.user_id)
    admin.features = []
    client.user = admin
    for _feature, method, path, scoped, body in CALLS:
        params = {"project_id": str(estate.project_id)} if scoped else {}
        response = await client.send(method, path, params, body)
        assert response.status_code != 403, (method, path, response.text)


async def test_replacing_seeds_needs_deletion(client, estate):
    path = f"/targets/{ANY}/seeds"
    replace = {"values": [], "replace": True}
    client.user = await estate.member(
        estate.project_id, features=_without(Feature.DELETE)
    )
    refused = await client.send("PUT", path, {}, replace)
    assert (refused.status_code, refused.json()["detail"]) == (
        403,
        not_granted(Feature.DELETE),
    )
    added = await client.send("PUT", path, {}, {"values": ["a.example.com"]})
    assert added.status_code != 403, added.text

    client.user = await estate.member(
        estate.project_id, features=[Feature.DELETE.value, Feature.TARGETS.value]
    )
    held = await client.send("PUT", path, {}, replace)
    assert held.status_code != 403, held.text
