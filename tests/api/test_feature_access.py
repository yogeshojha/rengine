"""Feature access: the resolver, the gate, the users routes and the migration backfill."""

from __future__ import annotations

import importlib.util
import uuid
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path

import httpx
import pytest
from fastapi import Depends, FastAPI, HTTPException
from pydantic import ValidationError
from sqlalchemy import text
from starlette.requests import Request

from app.api import deps
from app.api import features as features_api
from app.api.deps import _as_key_holder, get_current_active_user, get_stream_user
from app.api.features import FeatureGate, StreamFeatureGate
from app.core.database import get_session
from app.services.scan import ScanService
from app.services.target import TargetService
from shared.definitions.features import (
    DEFAULT_FEATURES,
    EVERY_FEATURE_HELD,
    FEATURES,
    SELF,
    Feature,
    not_granted,
)
from shared.enums.instance import InstanceMode
from shared.enums.target import TargetType
from shared.models.instance_settings import InstanceSettings
from shared.models.scan import Scan, ScanBatchCreate, ScanCreate
from shared.models.target import Target, TargetUpdate
from shared.models.user import User, UserAdminCreate, UserAdminUpdate
from shared.services.features import (
    effective,
    holds,
    refusal,
    refusal_for,
    refusal_sync,
)
from shared.services.project_access import EVERY_PROJECT
from tests.api.route_table import calls

pytestmark = pytest.mark.api

EVERY = frozenset(Feature)
DEFAULTS = [f.value for f in DEFAULT_FEATURES]
VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"


def _user(*, superuser: bool = False, active: bool = True, features=()) -> User:
    tag = uuid.uuid4().hex[:8]
    return User(
        id=uuid.uuid4(),
        username=f"f{tag}",
        email=f"f{tag}@test.local",
        hashed_password="x",
        is_superuser=superuser,
        is_active=active,
        features=list(features),
    )


async def _stored(session, **fields) -> User:
    user = _user(**fields)
    session.add(user)
    await session.flush()
    return user


def _request() -> Request:
    return Request({"type": "http", "method": "GET", "path": "/", "headers": []})


async def _corporate(session) -> None:
    session.add(InstanceSettings(mode=InstanceMode.CORPORATE.value))
    await session.flush()


async def _refused(call) -> HTTPException:
    with pytest.raises(HTTPException) as caught:
        await call
    return caught.value


# ---------- resolver ----------


def test_an_administrator_holds_every_offered_feature():
    admin = _user(superuser=True)
    assert effective(admin, InstanceMode.BUG_BOUNTY.value) == EVERY
    assert effective(admin, InstanceMode.CORPORATE.value) == EVERY - {
        Feature.BOUNTY_HUB
    }


def test_a_standard_user_holds_its_grant_within_the_mode():
    member = _user(features=["scans", "bounty_hub", "retired_feature"])
    assert effective(member, InstanceMode.BUG_BOUNTY.value) == {
        Feature.SCANS,
        Feature.BOUNTY_HUB,
    }
    assert effective(member, InstanceMode.CORPORATE.value) == {Feature.SCANS}
    assert holds(member, Feature.SCANS, None)
    assert not holds(member, Feature.AI, None)


def test_an_inactive_or_missing_account_holds_nothing():
    assert effective(_user(superuser=True, active=False), None) == frozenset()
    assert effective(_user(active=False, features=DEFAULTS), None) == frozenset()
    assert effective(None, None) == frozenset()


def test_a_refusal_names_its_subject():
    member = _user(features=["toolbox"])
    assert refusal(member, Feature.TOOLBOX, None) is None
    assert refusal(member, Feature.SCANS, None) == (
        "Scanning is not granted to this account."
    )
    assert refusal(member, Feature.SCANS, None, "the tripwire owner") == (
        "Scanning is not granted to the tripwire owner."
    )
    assert refusal(None, Feature.SCANS, None, "the schedule creator") == (
        "The schedule creator does not exist."
    )
    assert refusal(_user(active=False), Feature.SCANS, None, "the watch owner") == (
        "The watch owner is inactive."
    )


async def test_the_worker_and_api_twins_read_the_account_and_the_mode(flush_only):
    member = await _stored(flush_only, features=["bounty_hub", "scans"])
    gone = await _stored(flush_only, active=False, features=DEFAULTS)

    def sync(user_id, feature, subject=SELF):
        return flush_only.run_sync(lambda s: refusal_sync(s, user_id, feature, subject))

    assert await sync(member.id, Feature.BOUNTY_HUB) is None
    assert await refusal_for(flush_only, member.id, Feature.BOUNTY_HUB) is None
    assert await sync(member.id, Feature.AI, "the creator") == (
        "AI is not granted to the creator."
    )
    assert await sync(uuid.uuid4(), Feature.SCANS) == "This account does not exist."
    assert await sync(None, Feature.SCANS) == "This account does not exist."
    assert await refusal_for(flush_only, gone.id, Feature.SCANS) == (
        "This account is inactive."
    )

    await _corporate(flush_only)
    assert await sync(member.id, Feature.BOUNTY_HUB) == (
        "Bounty Hub is not granted to this account."
    )
    assert await refusal_for(flush_only, member.id, Feature.SCANS) is None


# ---------- gate ----------


def test_a_gate_names_its_features_and_needs_one():
    gate = FeatureGate(Feature.SCANS, Feature.TARGETS)
    assert gate.features == (Feature.SCANS, Feature.TARGETS)
    assert type(gate) is FeatureGate
    stream = FeatureGate(Feature.AI, stream=True)
    assert isinstance(stream, StreamFeatureGate)
    assert isinstance(stream, FeatureGate)
    assert stream.features == (Feature.AI,)
    with pytest.raises(ValueError, match="feature"):
        FeatureGate("not_a_feature")
    with pytest.raises(ValueError, match="feature"):
        FeatureGate()


async def test_the_gate_refuses_the_first_missing_feature(flush_only):
    member = await _stored(flush_only, features=["scans"])
    gate = FeatureGate(Feature.SCANS, Feature.DELETE, Feature.AI)
    refused = await _refused(gate(_request(), member, flush_only))
    assert (refused.status_code, refused.detail) == (
        403,
        "Deletion is not granted to this account.",
    )
    await FeatureGate(Feature.SCANS)(_request(), member, flush_only)
    admin = await _stored(flush_only, superuser=True)
    await gate(_request(), admin, flush_only)


async def test_the_gate_reads_the_mode_once_per_request(flush_only, monkeypatch):
    member = await _stored(flush_only, features=DEFAULTS)
    reads: list[int] = []
    original = deps.instance_mode

    async def counted(session):
        reads.append(1)
        return await original(session)

    monkeypatch.setattr(deps, "instance_mode", counted)
    request = _request()
    await FeatureGate(Feature.SCANS)(request, member, flush_only)
    await FeatureGate(Feature.TARGETS)(request, member, flush_only)
    assert reads == [1]


async def test_the_gate_judges_the_key_owner(flush_only):
    admin = await _stored(flush_only, superuser=True)
    member = await _stored(flush_only, features=["scans"])
    gate = FeatureGate(Feature.AI)

    request = _request()
    request.state.access_key = (None, admin)
    await gate(request, _as_key_holder(admin), flush_only)

    request = _request()
    request.state.access_key = (None, member)
    refused = await _refused(gate(request, _as_key_holder(member), flush_only))
    assert refused.detail == not_granted(Feature.AI)


def _probe(session, user, gate) -> FastAPI:
    probe = FastAPI()

    @probe.get("/probe", dependencies=[Depends(gate)])
    async def answer():
        return {"ok": True}

    async def same():
        yield session

    probe.dependency_overrides[get_session] = same
    probe.dependency_overrides[get_current_active_user] = lambda: user
    probe.dependency_overrides[get_stream_user] = lambda: user
    return probe


async def _get(app: FastAPI) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        return await c.get("/probe")


async def test_a_route_with_a_gate_answers_403_and_shows_the_gate(flush_only):
    member = await _stored(flush_only, features=["toolbox"])
    gate = FeatureGate(Feature.REPORTING)
    probe = _probe(flush_only, member, gate)

    route = next(r for r in probe.routes if getattr(r, "path", "") == "/probe")
    gates = [c for c in calls(route.dependant) if isinstance(c, FeatureGate)]
    assert [g.features for g in gates] == [(Feature.REPORTING,)]

    response = await _get(probe)
    assert (response.status_code, response.json()["detail"]) == (
        403,
        "Reporting is not granted to this account.",
    )
    allowed = _probe(flush_only, member, FeatureGate(Feature.TOOLBOX))
    assert (await _get(allowed)).json() == {"ok": True}


async def test_a_stream_gate_reads_the_mode_on_its_own_session(flush_only, monkeypatch):
    @asynccontextmanager
    async def opened():
        yield flush_only

    monkeypatch.setattr(features_api, "async_db_session", opened)
    member = await _stored(flush_only, features=["ai"])
    assert (
        await _get(_probe(flush_only, member, FeatureGate(Feature.AI, stream=True)))
    ).status_code == 200
    refused = await _get(
        _probe(flush_only, member, FeatureGate(Feature.TOOLBOX, stream=True))
    )
    assert (refused.status_code, refused.json()["detail"]) == (
        403,
        "Toolbox is not granted to this account.",
    )


# ---------- users ----------


@pytest.fixture
def revoked(monkeypatch) -> list[uuid.UUID]:
    from app.api.v1 import users as users_api  # noqa: PLC0415

    seen: list[uuid.UUID] = []

    async def revoke(user_id):
        seen.append(user_id)

    monkeypatch.setattr(users_api, "revoke_user_tokens", revoke)
    return seen


async def test_me_carries_the_effective_features(flush_only):
    from app.api.v1.auth import get_current_user_info  # noqa: PLC0415

    member = await _stored(flush_only, features=["toolbox", "scans", "gone"])
    read = await get_current_user_info(_request(), member, flush_only)
    assert read.features == ["scans", "toolbox"]
    assert read.effective_features == ["scans", "toolbox"]

    admin = await _stored(flush_only, superuser=True, features=DEFAULTS)
    read = await get_current_user_info(_request(), admin, flush_only)
    assert read.effective_features == [f.key.value for f in FEATURES]

    request = _request()
    request.state.access_key = (None, admin)
    read = await get_current_user_info(request, _as_key_holder(admin), flush_only)
    assert read.effective_features == [f.key.value for f in FEATURES]

    await _corporate(flush_only)
    read = await get_current_user_info(_request(), admin, flush_only)
    assert "bounty_hub" not in read.effective_features
    assert len(read.effective_features) == len(FEATURES) - 1


async def test_an_administrator_sets_a_users_features(flush_only, revoked):
    from app.api.v1.users import list_users, update_user  # noqa: PLC0415

    admin = await _stored(flush_only, superuser=True)
    member = await _stored(flush_only, features=DEFAULTS)

    same = await update_user(
        member.id, UserAdminUpdate(features=list(reversed(DEFAULTS))), flush_only, admin
    )
    assert same.features == DEFAULTS
    assert revoked == []

    narrowed = await update_user(
        member.id,
        UserAdminUpdate(features=["toolbox", "scans", "toolbox"]),
        flush_only,
        admin,
    )
    assert narrowed.features == ["scans", "toolbox"]
    assert narrowed.effective_features == ["scans", "toolbox"]
    assert revoked == [member.id]
    stored = await flush_only.get(User, member.id)
    assert stored.features == ["scans", "toolbox"]

    cleared = await update_user(
        member.id, UserAdminUpdate(features=[]), flush_only, admin
    )
    assert cleared.features == []
    assert revoked == [member.id, member.id]

    listed = {u.id: u for u in await list_users(flush_only, admin, 0, 100)}
    assert listed[member.id].features == []
    assert listed[member.id].effective_features == []
    assert listed[admin.id].effective_features == [f.key.value for f in FEATURES]


async def test_an_administrator_holds_every_feature_and_takes_none(flush_only, revoked):
    from app.api.v1.users import update_user  # noqa: PLC0415

    admin = await _stored(flush_only, superuser=True)
    other = await _stored(flush_only, superuser=True, features=DEFAULTS)
    member = await _stored(flush_only, features=DEFAULTS)

    for target, data in (
        (other, UserAdminUpdate(features=["scans"])),
        (member, UserAdminUpdate(is_superuser=True, features=["scans"])),
    ):
        refused = await _refused(update_user(target.id, data, flush_only, admin))
        assert (refused.status_code, refused.detail) == (409, EVERY_FEATURE_HELD)
    assert revoked == []
    assert (await flush_only.get(User, member.id)).is_superuser is False

    demoted = await update_user(
        other.id,
        UserAdminUpdate(is_superuser=False, features=["triage"]),
        flush_only,
        admin,
    )
    assert (demoted.is_superuser, demoted.features) == (False, ["triage"])
    assert revoked == [other.id]


def test_an_unknown_feature_is_refused_by_the_schema():
    with pytest.raises(ValidationError):
        UserAdminUpdate(features=["root"])
    with pytest.raises(ValidationError):
        UserAdminCreate(
            email="a@test.local", username="a", password="x", features=["root"]
        )
    assert UserAdminUpdate().features is None
    created = UserAdminCreate(email="a@test.local", username="a", password="x")
    assert created.features == list(DEFAULT_FEATURES)


async def test_a_new_user_gets_its_features(flush_only):
    from app.api.v1.users import create_user  # noqa: PLC0415

    admin = await _stored(flush_only, superuser=True)

    async def made(**fields):
        tag = uuid.uuid4().hex[:8]
        return await create_user(
            UserAdminCreate(
                email=f"n{tag}@test.local",
                username=f"n{tag}",
                password="Vq7#mT9!pLx2@wRz",
                **fields,
            ),
            flush_only,
            admin,
        )

    assert (await made()).features == DEFAULTS
    chosen = await made(features=["ai", "scans"])
    assert chosen.features == ["scans", "ai"]
    assert chosen.effective_features == ["scans", "ai"]
    administrator = await made(is_superuser=True, features=[])
    assert administrator.features == DEFAULTS
    assert administrator.effective_features == [f.key.value for f in FEATURES]


# ---------- migration ----------


def _migration():
    path = next(VERSIONS.glob("*_d4e5f6a7b8c9_*.py"))
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def test_follow_ups_run_as_the_latest_census_runs_creator(estate, now):
    s = estate.session
    older = await estate.member()
    newer = await estate.member()
    newer_id = newer.id

    async def run(target, name, by, at, **fields):
        sid = await estate.scan(target, name, at=at, **fields)
        (await s.get(Scan, sid)).created_by = by.id
        await estate.activity(name, {"http_probe": "success"}, at=at)
        return sid

    await run("a.example", "a1", older, now - timedelta(days=2))
    await run("a.example", "a2", newer, now - timedelta(days=1))
    await run("a.example", "a3", older, now, status="failed")
    await run("a.example", "a4", older, now, scope="focused")
    await run("b.example", "b1", older, now)
    await estate.target("c.example")
    for value, follows in (
        ("a.example", True),
        ("b.example", False),
        ("c.example", True),
    ):
        (await s.get(Target, estate.targets[value])).new_checks = follows
    await s.flush()

    await s.execute(text(_migration().NEW_CHECKS_BY))
    s.expire_all()

    by = {
        value: (await s.get(Target, estate.targets[value])).new_checks_by
        for value in ("a.example", "b.example", "c.example")
    }
    assert by == {"a.example": newer_id, "b.example": None, "c.example": None}


# ---------- who follows new checks ----------


def test_switching_follow_ups_on_records_who_did():
    first, second = uuid.uuid4(), uuid.uuid4()
    target = Target(
        target_value="a.example",
        target_type=TargetType.DOMAIN,
        project_id=uuid.uuid4(),
        created_by=first,
    )
    target.follow_new_checks(True, first)
    assert (target.new_checks, target.new_checks_by) == (True, first)
    target.follow_new_checks(True, second)
    assert target.new_checks_by == first
    target.follow_new_checks(False, second)
    assert (target.new_checks, target.new_checks_by) == (False, None)
    target.follow_new_checks(True, second)
    assert target.new_checks_by == second
    target.new_checks_by = None
    target.follow_new_checks(True, first)
    assert target.new_checks_by == first


async def _follows(session, target_id) -> tuple[bool, uuid.UUID | None]:
    target = await session.get(Target, target_id)
    return target.new_checks, target.new_checks_by


async def test_a_target_edit_records_who_switched_follow_ups_on(estate, flush_only):
    member = await estate.member(estate.project_id)
    tid = await estate.target("edit.example.com")
    service = TargetService(flush_only)
    for on, by in ((True, member.id), (False, None)):
        await service.update_target(
            str(tid), TargetUpdate(new_checks=on), member.id, access=EVERY_PROJECT
        )
        assert await _follows(flush_only, tid) == (on, by)


async def test_a_launch_records_who_switched_follow_ups_on(
    estate, flush_only, monkeypatch
):
    monkeypatch.setattr(ScanService, "_dispatch_scan", lambda *_: None)
    member = await estate.member(estate.project_id)
    one = await estate.target("one.example.com")
    two = await estate.target("two.example.com")
    scans = ScanService(flush_only)

    await scans.create(
        ScanCreate(target_id=one, new_checks=True), estate.project_id, member.id
    )
    assert await _follows(flush_only, one) == (True, member.id)

    await scans.create_batch(
        ScanBatchCreate(target_ids=[two], new_checks=True),
        estate.project_id,
        member.id,
    )
    assert await _follows(flush_only, two) == (True, member.id)
