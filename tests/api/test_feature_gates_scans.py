"""Scanning, scan setup, tripwire editing and target editing, refused at each door."""

from __future__ import annotations

import re
import uuid

import pytest
from fastapi import HTTPException

from app.api.access import project_id_param, project_slug_param
from app.config import API_V1_PREFIX
from app.main import app
from app.services.tripwire import TripwireService
from shared.definitions.access_keys import READ_ONLY_DETAIL, AccessKeyLevel
from shared.definitions.features import Feature, not_granted
from shared.definitions.rescan import RESCANNABLE_STAGES
from shared.definitions.surface import SurfaceDimension
from shared.definitions.tripwires import ScopeKind
from shared.models.tripwire import (
    NotifyAction,
    ScanAction,
    Tripwire,
    TripwireCreate,
    TripwireScope,
    TripwireUpdate,
)
from shared.models.user import User
from tests.api.route_table import calls, routes
from tests.api.test_access_keys import (  # noqa: F401
    _bearer,
    _cookie,
    _key,
    _url,
    api,
    redis,
)
from tests.api.test_feature_routes import BLOCKS
from toolbox import registry

pytestmark = pytest.mark.api

LANE = (Feature.SCANS, Feature.SCAN_SETUP, Feature.TRIPWIRES, Feature.TARGETS)
WEB = SurfaceDimension.WEB_ASSETS.value
STAGE = sorted(RESCANNABLE_STAGES)[0]

GATED = [
    (feature, *line.split(" ", 1))
    for feature in LANE
    for line in BLOCKS[(feature,)].strip().splitlines()
]


def _route(method: str, path: str):
    return next(
        route
        for route in routes(app)
        if getattr(route, "dependant", None) is not None
        and method in route.methods
        and route.path.removeprefix(API_V1_PREFIX) == path
    )


def _project(route) -> str | None:
    found = calls(route.dependant)
    if project_id_param in found:
        return "project_id"
    if project_slug_param in found:
        return "project_slug"
    return None


SCOPED = [(f, m, p) for f, m, p in GATED if _project(_route(m, p))]


def _without(*features: Feature) -> list[str]:
    return [f.value for f in Feature if f not in features]


async def _send(client, estate, method, path, headers, *, project=None):
    url = re.sub(r"\{[^}]+\}", lambda _: str(uuid.uuid4()), path)
    params = {}
    field = _project(_route(method, path))
    if field == "project_id":
        params[field] = str(project or estate.project_id)
    elif field == "project_slug":
        params[field] = project or estate.slug
    body = None if path.endswith("/csv") else {}
    return await client.request(
        method, _url(url), params=params, json=body, headers=headers
    )


def _refusal(response) -> str | None:
    if response.status_code != 403:
        return None
    return response.json().get("detail")


@pytest.fixture
def client(api):  # noqa: F811
    return api


# ---------- the routes ----------


def test_the_lane_gates_its_routes():
    assert len(GATED) == 45
    assert {f for f, _, _ in GATED} == set(LANE)
    gated = {(m, p) for _, m, p in GATED}
    assert ("POST", "/endpoints/verify") in gated
    for read in ("/scans/preview", "/targets/validate", "/targets/validate/batch"):
        assert ("POST", read) not in gated


@pytest.mark.parametrize(("feature", "method", "path"), GATED)
async def test_a_member_without_the_feature_is_refused(
    client, estate, feature, method, path
):
    member = await estate.member(estate.project_id, features=_without(feature))
    response = await _send(client, estate, method, path, _cookie(member))
    assert (response.status_code, _refusal(response)) == (403, not_granted(feature))


@pytest.mark.parametrize(("feature", "method", "path"), GATED)
async def test_a_member_holding_the_feature_passes_the_gate(
    client, estate, feature, method, path
):
    member = await estate.member(estate.project_id, features=[f.value for f in LANE])
    response = await _send(client, estate, method, path, _cookie(member))
    assert _refusal(response) != not_granted(feature), response.text


@pytest.mark.parametrize(("feature", "method", "path"), SCOPED)
async def test_an_unopened_project_answers_404_before_the_refusal(
    client, estate, feature, method, path
):
    other = await estate.sibling()
    member = await estate.member(estate.project_id, features=_without(feature))
    field = _project(_route(method, path))
    project = other.project_id if field == "project_id" else other.slug
    response = await _send(
        client, estate, method, path, _cookie(member), project=project
    )
    assert (response.status_code, response.json()["detail"]) == (
        404,
        "Project not found.",
    )


async def test_an_administrator_passes_every_gate(client, estate, flush_only):
    admin = await flush_only.get(User, estate.user_id)
    for feature, method, path in GATED:
        response = await _send(client, estate, method, path, _cookie(admin))
        assert _refusal(response) != not_granted(feature), (path, response.text)


# ---------- access keys ----------


async def test_a_key_carries_its_owners_features(client, estate, flush_only):
    admin = await flush_only.get(User, estate.user_id)
    lacking = await estate.member(features=_without(Feature.SCANS))
    holding = await estate.member()
    path = _url("/scans/cancel-all")
    project = {"project_id": str(estate.project_id)}

    async def post(user, level):
        key = await _key(flush_only, user, level)
        return await client.post(path, params=project, headers=_bearer(key))

    assert (await post(admin, AccessKeyLevel.WRITE)).status_code == 200
    assert (await post(holding, AccessKeyLevel.WRITE)).status_code == 200
    refused = await post(lacking, AccessKeyLevel.WRITE)
    assert _refusal(refused) == not_granted(Feature.SCANS)
    read_only = await post(lacking, AccessKeyLevel.READ)
    assert _refusal(read_only) == READ_ONLY_DETAIL


# ---------- follow-up runs ----------


async def test_switching_follow_ups_on_needs_scanning(client, estate):
    target = await estate.target("follow.example.com")
    lacking = await estate.member(features=_without(Feature.SCANS))
    holding = await estate.member()
    url = _url(f"/targets/{target}")

    refused = await client.patch(
        url, json={"new_checks": True}, headers=_cookie(lacking)
    )
    assert _refusal(refused) == not_granted(Feature.SCANS)
    for body in ({"new_checks": False}, {"display_name": "Follow"}):
        edited = await client.patch(url, json=body, headers=_cookie(lacking))
        assert edited.status_code == 200, edited.text
    switched = await client.patch(
        url, json={"new_checks": True}, headers=_cookie(holding)
    )
    assert switched.status_code == 200, switched.text
    assert switched.json()["new_checks"] is True


# ---------- toolbox ----------


def test_an_active_tool_needs_scanning():
    specs = list(registry.registry().values())
    assert any(s.touches_target for s in specs)
    assert any(not s.touches_target for s in specs)
    for spec in specs:
        wanted = (
            (Feature.TOOLBOX, Feature.SCANS)
            if spec.touches_target
            else (Feature.TOOLBOX,)
        )
        assert spec.features == wanted, spec.name


def test_the_catalog_lists_the_tools_the_caller_can_run():
    every = {t.name for t in registry.catalog().tools}
    assert every == set(registry.registry())
    passive = {t.name for t in registry.catalog(frozenset({Feature.TOOLBOX})).tools}
    assert passive == {
        s.name for s in registry.registry().values() if not s.touches_target
    }
    assert registry.catalog(frozenset({Feature.SCANS})).tools == []
    assert registry.catalog(frozenset({Feature.SCANS})).groups == []


async def test_an_active_tool_run_is_refused_without_scanning(client, estate):
    active = next(s for s in registry.registry().values() if s.touches_target)
    body = {"tool": active.name, "input": {}, "project_id": str(estate.project_id)}
    for missing in (Feature.SCANS, Feature.TOOLBOX):
        member = await estate.member(features=_without(missing))
        response = await client.post(
            _url("/toolbox/run"), json=body, headers=_cookie(member)
        )
        assert _refusal(response) == not_granted(missing)
    member = await estate.member(features=_without(Feature.SCANS))
    listed = await client.get(_url("/toolbox/catalog"), headers=_cookie(member))
    names = {t["name"] for t in listed.json()["tools"]}
    assert active.name not in names
    assert names


# ---------- tripwires ----------


def _create(*actions, **fields) -> TripwireCreate:
    return TripwireCreate(
        name="VPN portals",
        dimension=WEB,
        query="host:vpn",
        actions=list(actions),
        **fields,
    )


LACKING = frozenset(Feature) - {Feature.SCANS}
EVERY = frozenset(Feature)


async def _refused(call) -> tuple[int, str]:
    with pytest.raises(HTTPException) as caught:
        await call
    return caught.value.status_code, caught.value.detail


async def test_a_scan_action_needs_scanning_from_the_saver(estate, flush_only):
    service = TripwireService(flush_only)
    lacking = frozenset(Feature) - {Feature.SCANS}
    every = frozenset(Feature)
    scan = ScanAction(stages=[STAGE])

    assert await _refused(
        service.create(_create(scan), estate.project_id, estate.user_id, held=lacking)
    ) == (403, not_granted(Feature.SCANS))
    quiet = await service.create(
        _create(NotifyAction()), estate.project_id, estate.user_id, held=lacking
    )
    assert [a.kind for a in quiet.actions] == ["notify"]
    assert await _refused(
        service.update(
            quiet.id,
            TripwireUpdate(actions=[NotifyAction(), scan]),
            estate.project_id,
            held=lacking,
        )
    ) == (403, not_granted(Feature.SCANS))

    made = await service.create(
        _create(NotifyAction(), scan), estate.project_id, estate.user_id, held=every
    )
    kept = await service.update(
        made.id,
        TripwireUpdate(name="Renamed", actions=[NotifyAction(), scan]),
        estate.project_id,
        held=lacking,
    )
    assert kept.name == "Renamed"
    assert await _refused(
        service.update(
            made.id,
            TripwireUpdate(actions=[ScanAction(stages=[STAGE], intensity="passive")]),
            estate.project_id,
            held=lacking,
        )
    ) == (403, not_granted(Feature.SCANS))
    dropped = await service.update(
        made.id,
        TripwireUpdate(actions=[NotifyAction()]),
        estate.project_id,
        held=lacking,
    )
    assert [a.kind for a in dropped.actions] == ["notify"]


async def test_switching_a_scan_bearing_tripwire_on_needs_scanning(estate, flush_only):
    service = TripwireService(flush_only)
    scan = ScanAction(stages=[STAGE])
    made = await service.create(
        _create(scan, enabled=False), estate.project_id, estate.user_id, held=EVERY
    )
    on = TripwireUpdate(enabled=True)

    assert await _refused(
        service.update(made.id, on, estate.project_id, held=LACKING)
    ) == (403, not_granted(Feature.SCANS))
    assert (await flush_only.get(Tripwire, made.id)).enabled is False
    renamed = await service.update(
        made.id, TripwireUpdate(name="Renamed"), estate.project_id, held=LACKING
    )
    assert (renamed.name, renamed.enabled) == ("Renamed", False)
    switched = await service.update(made.id, on, estate.project_id, held=EVERY)
    assert switched.enabled is True
    again = await service.update(made.id, on, estate.project_id, held=LACKING)
    assert again.enabled is True
    off = await service.update(
        made.id, TripwireUpdate(enabled=False), estate.project_id, held=LACKING
    )
    assert off.enabled is False

    quiet = await service.create(
        _create(NotifyAction(), enabled=False),
        estate.project_id,
        estate.user_id,
        held=LACKING,
    )
    assert (
        await service.update(quiet.id, on, estate.project_id, held=LACKING)
    ).enabled is True


async def test_changing_a_scan_bearing_condition_needs_scanning(estate, flush_only):
    service = TripwireService(flush_only)
    scan = ScanAction(stages=[STAGE])
    made = await service.create(
        _create(scan), estate.project_id, estate.user_id, held=EVERY
    )

    for widened in (
        TripwireUpdate(query="host:portal"),
        TripwireUpdate(query="host:portal", actions=[scan]),
        TripwireUpdate(fire_on="matches"),
        TripwireUpdate(dimension=SurfaceDimension.SERVICES.value, query="port:22"),
    ):
        assert await _refused(
            service.update(made.id, widened, estate.project_id, held=LACKING)
        ) == (403, not_granted(Feature.SCANS))
    assert (await flush_only.get(Tripwire, made.id)).query == "host:vpn"
    same = await service.update(
        made.id, TripwireUpdate(query=" host:vpn "), estate.project_id, held=LACKING
    )
    assert same.query == "host:vpn"
    moved = await service.update(
        made.id, TripwireUpdate(query="host:portal"), estate.project_id, held=EVERY
    )
    assert moved.query == "host:portal"

    quiet = await service.create(
        _create(NotifyAction()), estate.project_id, estate.user_id, held=LACKING
    )
    edited = await service.update(
        quiet.id, TripwireUpdate(query="host:portal"), estate.project_id, held=LACKING
    )
    assert edited.query == "host:portal"


async def test_changing_a_scan_bearing_scope_needs_scanning(estate, flush_only):
    service = TripwireService(flush_only)
    target = await estate.target("scope.example.com")
    narrowed = TripwireScope(kind=ScopeKind.TARGETS.value, ids=[target])
    made = await service.create(
        _create(ScanAction(stages=[STAGE])),
        estate.project_id,
        estate.user_id,
        held=EVERY,
    )

    assert await _refused(
        service.update(
            made.id, TripwireUpdate(scope=narrowed), estate.project_id, held=LACKING
        )
    ) == (403, not_granted(Feature.SCANS))
    assert (await flush_only.get(Tripwire, made.id)).scope_kind == ScopeKind.ALL.value
    kept = await service.update(
        made.id, TripwireUpdate(scope=TripwireScope()), estate.project_id, held=LACKING
    )
    assert kept.scope.kind == ScopeKind.ALL.value
    scoped = await service.update(
        made.id, TripwireUpdate(scope=narrowed), estate.project_id, held=EVERY
    )
    assert scoped.scope.ids == [target]
    dropped = await service.update(
        made.id,
        TripwireUpdate(scope=TripwireScope(), actions=[NotifyAction()]),
        estate.project_id,
        held=LACKING,
    )
    assert (dropped.scope.kind, [a.kind for a in dropped.actions]) == (
        ScopeKind.ALL.value,
        ["notify"],
    )


async def test_the_route_refuses_switching_a_scan_bearing_tripwire_on(
    client, estate, flush_only
):
    made = await TripwireService(flush_only).create(
        _create(ScanAction(stages=[STAGE]), enabled=False),
        estate.project_id,
        estate.user_id,
    )
    lacking = await estate.member(features=_without(Feature.SCANS))
    holding = await estate.member()
    url = _url(f"/tripwires/{made.id}")
    project = {"project_id": str(estate.project_id)}

    async def patch(user, body):
        return await client.patch(url, params=project, json=body, headers=_cookie(user))

    refused = await patch(lacking, {"enabled": True})
    assert _refusal(refused) == not_granted(Feature.SCANS)
    refused = await patch(lacking, {"query": "host:portal"})
    assert _refusal(refused) == not_granted(Feature.SCANS)
    renamed = await patch(lacking, {"name": "Renamed"})
    assert renamed.status_code == 200, renamed.text
    switched = await patch(holding, {"enabled": True})
    assert switched.status_code == 200, switched.text
    assert switched.json()["enabled"] is True
    row = await flush_only.get(Tripwire, made.id)
    assert (row.query, row.created_by) == ("host:vpn", estate.user_id)


async def test_a_save_by_a_scanning_holder_gives_an_ownerless_tripwire_its_owner(
    estate, flush_only
):
    service = TripwireService(flush_only)
    made = await service.create(
        _create(ScanAction(stages=[STAGE])), estate.project_id, estate.user_id
    )
    row = await flush_only.get(Tripwire, made.id)
    row.created_by = None
    await flush_only.flush()
    lacking = await estate.member(features=_without(Feature.SCANS))
    holding = await estate.member()

    await service.update(
        made.id,
        TripwireUpdate(name="Unowned"),
        estate.project_id,
        user_id=lacking.id,
        held=frozenset(Feature) - {Feature.SCANS},
    )
    assert (await flush_only.get(Tripwire, made.id)).created_by is None
    await service.update(
        made.id,
        TripwireUpdate(name="Owned"),
        estate.project_id,
        user_id=holding.id,
        held=frozenset(Feature),
    )
    assert (await flush_only.get(Tripwire, made.id)).created_by == holding.id
    await service.update(
        made.id,
        TripwireUpdate(name="Kept"),
        estate.project_id,
        user_id=estate.user_id,
        held=frozenset(Feature),
    )
    assert (await flush_only.get(Tripwire, made.id)).created_by == holding.id


async def test_the_saver_who_adds_a_scan_action_becomes_its_owner(estate, flush_only):
    service = TripwireService(flush_only)
    lacking = await estate.member(features=_without(Feature.SCANS))
    holding = await estate.member()
    scan = ScanAction(stages=[STAGE])
    made = await service.create(
        _create(NotifyAction()), estate.project_id, lacking.id, held=LACKING
    )
    assert (await flush_only.get(Tripwire, made.id)).created_by == lacking.id

    await service.update(
        made.id,
        TripwireUpdate(actions=[NotifyAction(), scan]),
        estate.project_id,
        user_id=holding.id,
        held=EVERY,
    )
    assert (await flush_only.get(Tripwire, made.id)).created_by == holding.id
    await service.update(
        made.id,
        TripwireUpdate(name="Renamed", actions=[NotifyAction(), scan]),
        estate.project_id,
        user_id=lacking.id,
        held=LACKING,
    )
    assert (await flush_only.get(Tripwire, made.id)).created_by == holding.id
    await service.update(
        made.id,
        TripwireUpdate(query="host:portal"),
        estate.project_id,
        user_id=estate.user_id,
        held=EVERY,
    )
    assert (await flush_only.get(Tripwire, made.id)).created_by == holding.id
    await service.update(
        made.id,
        TripwireUpdate(actions=[ScanAction(stages=[STAGE], intensity="passive")]),
        estate.project_id,
        user_id=estate.user_id,
        held=EVERY,
    )
    assert (await flush_only.get(Tripwire, made.id)).created_by == estate.user_id


async def test_the_route_refuses_a_scan_action_without_scanning(client, estate):
    member = await estate.member(features=_without(Feature.SCANS))
    project = {"project_id": str(estate.project_id)}
    body = _create(ScanAction(stages=[STAGE])).model_dump(mode="json")
    refused = await client.post(
        _url("/tripwires"), params=project, json=body, headers=_cookie(member)
    )
    assert _refusal(refused) == not_granted(Feature.SCANS)
    body["actions"] = [NotifyAction().model_dump(mode="json")]
    created = await client.post(
        _url("/tripwires"), params=project, json=body, headers=_cookie(member)
    )
    assert created.status_code == 201, created.text
