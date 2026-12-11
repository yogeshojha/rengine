"""Output, tool and instance features refused over HTTP and in their services."""

from __future__ import annotations

import contextlib
import uuid

import httpx
import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.api import access as access_api
from app.api import features as features_api
from app.api.deps import get_current_user, get_stream_user
from app.api.v1 import targets as targets_api
from app.api.v1 import toolbox as toolbox_api
from app.api.v1.viewdns import LiveLookupGate
from app.config import API_V1_PREFIX
from app.core.database import get_session
from app.main import app
from app.services import report as report_service
from app.services.report import ReportService
from app.services.target_estate import TargetEstateService
from shared.definitions.features import DEFAULT_FEATURES, Feature, not_granted
from shared.definitions.reports import NarrativeOptions, ReportStatus
from shared.definitions.toolbox import ToolRunRequest
from shared.models.estate import TargetEstate
from shared.models.report import Report, ReportCreate
from shared.models.user import User
from toolbox import registry

pytestmark = pytest.mark.api

EVERY_GRANT = (*DEFAULT_FEATURES, Feature.AI, Feature.BOUNTY_HUB)


def _without(feature: Feature) -> tuple[Feature, ...]:
    return tuple(f for f in EVERY_GRANT if f != feature)


def _request() -> Request:
    return Request({"type": "http", "method": "GET", "path": "/", "headers": []})


@contextlib.asynccontextmanager
async def _client(session, user: User, monkeypatch):
    async def same_session():
        yield session

    @contextlib.asynccontextmanager
    async def opened():
        yield session

    monkeypatch.setattr(features_api, "async_db_session", opened)
    monkeypatch.setattr(access_api, "async_db_session", opened)
    app.dependency_overrides[get_session] = same_session
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_stream_user] = lambda: user
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test" + API_V1_PREFIX,
        ) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


def _id() -> str:
    return str(uuid.uuid4())


REFUSALS = [
    (Feature.REPORTING, "GET", "/exports", None),
    (Feature.REPORTING, "POST", "/exports", {}),
    (Feature.REPORTING, "GET", f"/exports/{_id()}/download", None),
    (Feature.REPORTING, "POST", "/reports", {}),
    (Feature.REPORTING, "POST", "/reports/estimate", {}),
    (Feature.REPORTING, "GET", "/reports/templates", None),
    (Feature.REPORTING, "GET", f"/reports/{_id()}/download", None),
    (Feature.REPORTING, "GET", f"/reports/{_id()}/preview", None),
    (Feature.ISSUES, "POST", f"/issue-trackers/issues/{_id()}/retry", None),
    (Feature.ISSUES, "DELETE", f"/issue-trackers/issues/{_id()}", None),
    (Feature.AI, "POST", "/ask/threads", {}),
    (Feature.AI, "POST", "/ask/estate/threads", {}),
    (Feature.AI, "POST", f"/ask/threads/{_id()}/messages", {"text": "x"}),
    (Feature.AI, "GET", "/investigate/brief", None),
    (Feature.AI, "POST", "/investigate/decline", {"plan_ids": [_id()]}),
    (Feature.AI, "POST", f"/interest/scan/{_id()}/judge", None),
    (Feature.AI, "POST", f"/interest/scan/{_id()}/suggestions", None),
    (Feature.TOOLBOX, "POST", "/toolbox/run", {"tool": "dns"}),
    (Feature.TOOLBOX, "GET", "/tools/viewdns/reverse-whois?q=example.com", None),
    (Feature.TOOLBOX, "POST", f"/tools/whois/records/{_id()}/refresh", None),
    (Feature.BOUNTY_HUB, "GET", "/bounty-programs", None),
    (Feature.BOUNTY_HUB, "GET", "/bounty-programs/vocabulary", None),
    (Feature.BOUNTY_HUB, "GET", "/bounty-reports/hackerone/summary", None),
    (Feature.BOUNTY_HUB, "GET", "/dashboard/programs", None),
    (Feature.BOUNTY_HUB, "GET", f"/targets/{_id()}/programs", None),
    (
        Feature.API_ACCESS,
        "POST",
        "/access-keys",
        {"name": "n", "current_password": "x"},
    ),
]


@pytest.mark.parametrize(("feature", "method", "path", "body"), REFUSALS)
async def test_a_route_refuses_a_user_without_its_feature(
    estate, monkeypatch, feature, method, path, body
):
    member = await estate.member(estate.project_id, features=_without(feature))
    async with _client(estate.session, member, monkeypatch) as client:
        refused = await client.request(
            method,
            path,
            params={"project_id": str(estate.project_id)},
            json=body,
        )
    assert (refused.status_code, refused.json()["detail"]) == (
        403,
        not_granted(feature),
    ), path


async def test_an_unopened_project_answers_404_before_the_feature(estate, monkeypatch):
    other = await estate.sibling()
    member = await estate.member(other.project_id, features=())
    async with _client(estate.session, member, monkeypatch) as client:
        for path in ("/exports", "/reports/templates", "/dashboard/programs"):
            missing = await client.get(
                path, params={"project_id": str(estate.project_id)}
            )
            assert (missing.status_code, missing.json()["detail"]) == (
                404,
                "Project not found.",
            ), path


async def test_a_holder_passes_the_gate(estate, monkeypatch):
    member = await estate.member(estate.project_id)
    params = {"project_id": str(estate.project_id)}
    async with _client(estate.session, member, monkeypatch) as client:
        listed = await client.get("/exports", params=params)
        missing = await client.get(f"/reports/{_id()}/download", params=params)
        cached = await client.get(
            "/tools/viewdns/reverse-whois",
            params={"q": "example.com", "cached_only": "true"},
        )
    assert listed.status_code == 200, listed.text
    assert (missing.status_code, missing.json()["detail"]) == (404, "Report not found.")
    assert cached.status_code == 200, cached.text


async def test_the_estate_names_programs_for_a_bounty_hub_holder(estate, monkeypatch):
    asked: list[bool] = []

    async def cached(self, project_id, target_id, scan_id=None, *, with_programs):
        asked.append(with_programs)
        return TargetEstate(target_id=target_id)

    monkeypatch.setattr(TargetEstateService, "cached_for_target", cached)
    tid = await estate.target("estate.example.com")
    admin = await estate.session.get(User, estate.user_id)
    for user in (
        await estate.member(estate.project_id, features=_without(Feature.BOUNTY_HUB)),
        await estate.member(estate.project_id, features=EVERY_GRANT),
        admin,
    ):
        await targets_api.get_target_estate(
            _request(), tid, user, estate.session, estate.project_id
        )
    assert asked == [False, True, True]


async def test_an_administrator_holds_every_output_feature(estate, monkeypatch):
    admin = await estate.session.get(User, estate.user_id)
    params = {"project_id": str(estate.project_id)}
    async with _client(estate.session, admin, monkeypatch) as client:
        for path in ("/exports", "/reports/templates", "/bounty-programs/vocabulary"):
            answered = await client.get(path, params=params)
            assert answered.status_code == 200, (path, answered.text)


# ---------- report narratives ----------


class _Narrating:
    available = True

    def allows(self, _feature: str) -> bool:
        return True


@pytest.fixture
def narrating(monkeypatch) -> list[str]:
    queued: list[str] = []

    async def config(_session):
        return _Narrating()

    def dispatch(report_id: str) -> bool:
        queued.append(report_id)
        return True

    monkeypatch.setattr(report_service, "load_config_async", config)
    monkeypatch.setattr(report_service, "dispatch_report", dispatch)
    return queued


async def test_a_narrated_report_needs_ai(estate, narrating):
    tid = await estate.target("narrated.example.com")
    data = ReportCreate(target_id=tid, narrative=NarrativeOptions(ai_enabled=True))
    with pytest.raises(HTTPException) as refused:
        await ReportService(estate.session).create(
            data, estate.project_id, estate.user_id, narrate=False
        )
    assert (refused.value.status_code, refused.value.detail) == (
        403,
        "AI is not granted to this account.",
    )
    assert narrating == []

    plain = ReportCreate(target_id=tid)
    made = await ReportService(estate.session).create(
        plain, estate.project_id, estate.user_id, narrate=False
    )
    assert narrating == [str(made.id)]


async def test_a_narrated_report_is_retried_only_with_ai(
    estate, narrating, monkeypatch
):
    tid = await estate.target("retried.example.com")
    row = Report(
        project_id=estate.project_id,
        target_id=tid,
        spec={"narrative": {"ai_enabled": True}},
        status=ReportStatus.FAILED.value,
        created_by=estate.user_id,
    )
    estate.session.add(row)
    await estate.session.flush()
    service = ReportService(estate.session)
    with pytest.raises(HTTPException) as refused:
        await service.retry(row.id, estate.project_id, narrate=False)
    assert refused.value.detail == "AI is not granted to this account."

    async def off(_session):
        return None

    monkeypatch.setattr(report_service, "load_config_async", off)
    retried = await service.retry(row.id, estate.project_id, narrate=False)
    assert retried.status == ReportStatus.QUEUED.value
    assert narrating == [str(row.id)]


# ---------- toolbox ----------


async def _catalog(session, user: User) -> set[str]:
    listed = await toolbox_api.toolbox_catalog(_request(), user, session)
    return {tool.name for tool in listed.tools}


async def test_the_catalog_lists_the_tools_a_user_may_run(estate):
    every = {spec.name for spec in registry.registry().values()}
    passive = {s.name for s in registry.registry().values() if not s.touches_target}
    admin = await estate.session.get(User, estate.user_id)
    no_scans = await estate.member(features=(Feature.TOOLBOX,))
    none = await estate.member(features=_without(Feature.TOOLBOX))
    assert passive < every
    assert await _catalog(estate.session, admin) == every
    assert await _catalog(estate.session, no_scans) == passive
    assert await _catalog(estate.session, none) == set()


async def test_a_tool_that_touches_the_target_needs_scanning(estate):
    spec = next(s for s in registry.registry().values() if s.touches_target)
    member = await estate.member(features=(Feature.TOOLBOX,))
    with pytest.raises(HTTPException) as refused:
        await toolbox_api.run_tool(
            request=_request(),
            body=ToolRunRequest(tool=spec.name),
            current_user=member,
            access=frozenset({estate.project_id}),
            session=estate.session,
            _toolbox=None,
        )
    assert (refused.value.status_code, refused.value.detail) == (
        403,
        "Scanning is not granted to this account.",
    )


async def test_a_cached_lookup_needs_no_toolbox(estate):
    gate = LiveLookupGate(Feature.TOOLBOX)
    member = await estate.member(features=())
    assert await gate(_request(), member, estate.session, cached_only=True) is True
    with pytest.raises(HTTPException) as refused:
        await gate(_request(), member, estate.session, cached_only=False)
    assert refused.value.detail == "Toolbox is not granted to this account."
    holder = await estate.member(features=(Feature.TOOLBOX,))
    assert await gate(_request(), holder, estate.session, cached_only=False) is False
