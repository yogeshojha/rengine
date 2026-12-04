from __future__ import annotations

import contextlib
import uuid
from unittest.mock import MagicMock

import httpx
import pytest
from fastapi import HTTPException

from app.api.deps import get_current_superuser, get_current_user
from app.api.v1.bounty_reports import router
from app.config import API_V1_PREFIX
from app.core.database import get_session
from app.main import app
from app.services.bounty_program import ACCOUNT_SORTS, BountyProgramService
from app.services.bounty_report import tracked_platform
from app.services.instance_settings import InstanceSettingsService
from shared.definitions.bounty_programs import (
    PLATFORMS,
    BountyPlatform,
    ProgramState,
    SubmissionState,
)
from shared.definitions.bounty_reports import SETTLED_STATES, ReportStage, report_state
from shared.models.bounty_program import BountyProgram
from shared.models.user import User
from shared.services.bounty_providers import PROVIDERS_BY_PLATFORM, BountyProvider
from shared.services.bounty_providers.hackerone import (
    _account,
    _award_row,
    _report_row,
)

pytestmark = pytest.mark.api


def _rel(kind: str, ident: str, **attrs) -> dict:
    return {"data": {"id": ident, "type": kind, "attributes": attrs}}


def _report(**over) -> dict:
    return {
        "id": "774663",
        "type": "report",
        "attributes": {
            "title": "Authentication bypass via OTP bruteforce",
            "state": "resolved",
            "submitted_at": "2020-01-14T11:57:25.379Z",
            "closed_at": "2020-01-20T10:00:00.000Z",
            "last_activity_at": None,
            "last_program_activity_at": "2020-01-20T10:00:00.000Z",
            "bounty_awarded_at": "2020-01-25T02:20:22.715Z",
            **over,
        },
        "relationships": {
            "program": _rel("program", "1", handle="affirm"),
            "severity": _rel("severity", "2", rating="high", score=8.1),
            "weakness": _rel("weakness", "3", name="Improper Authentication"),
            "structured_scope": _rel(
                "structured-scope", "4", asset_type="URL", asset_identifier="x.test"
            ),
            "reporter": _rel(
                "user", "5", username="h", reputation=643, signal=5.8, impact=20.6
            ),
        },
    }


def _earning(**bounty) -> dict:
    return {
        "id": "e1",
        "type": "earning-bounty-earned",
        "attributes": {"amount": 150.0, "created_at": "2020-01-25T02:20:22.715Z"},
        "relationships": {
            "program": _rel(
                "program", "1", handle="affirm", name="Affirm", currency=None
            ),
            "bounty": {
                "data": {
                    "id": "b1",
                    "type": "bounty",
                    "attributes": {
                        "awarded_amount": "150.00",
                        "awarded_bonus_amount": "25.00",
                        "awarded_currency": "USD",
                        "created_at": "2020-01-25T02:20:22.715Z",
                        **bounty,
                    },
                    "relationships": {"report": {"data": {"id": "774663"}}},
                }
            },
        },
    }


def test_every_platform_that_tracks_reports_has_a_reader():
    for spec in PLATFORMS:
        if not spec.tracks_reports:
            continue
        cls = PROVIDERS_BY_PLATFORM[spec.key]
        assert cls.own_reports is not BountyProvider.own_reports
        assert "{id}" in spec.report_url


def test_a_report_row_reads_program_severity_and_scope():
    row = _report_row(_report())
    assert row["external_id"] == "774663"
    assert row["program_handle"] == "affirm"
    assert row["severity"] == "high"
    assert row["severity_score"] == 8.1
    assert row["weakness"] == "Improper Authentication"
    assert row["asset_identifier"] == "x.test"
    assert row["closed_at"] is not None


def test_an_unknown_severity_is_not_stored():
    entry = _report()
    entry["relationships"]["severity"] = _rel("severity", "2", rating="p1")
    assert _report_row(entry)["severity"] is None


def test_an_award_carries_amount_bonus_and_its_report():
    row = _award_row(_earning())
    assert row["amount"] == 150.0
    assert row["bonus"] == 25.0
    assert row["currency"] == "USD"
    assert row["report_external_id"] == "774663"
    assert row["program_name"] == "Affirm"


def test_an_award_without_a_bounty_currency_falls_back_to_the_platform():
    row = _award_row(_earning(awarded_currency=None))
    assert row["currency"] == "USD"


def test_an_award_without_an_amount_is_dropped():
    entry = _earning(awarded_amount=None)
    entry["attributes"]["amount"] = None
    assert _award_row(entry) is None


def test_the_account_is_read_off_the_reporter():
    assert _account([_report()]) == {
        "username": "h",
        "reputation": 643,
        "signal": 5.8,
        "impact": 20.6,
    }


@pytest.mark.parametrize(
    ("raw", "stage"),
    [
        ("triaged", ReportStage.OPEN),
        ("resolved", ReportStage.RESOLVED),
        ("duplicate", ReportStage.CLOSED),
        ("not-applicable", ReportStage.CLOSED),
        ("something-new", ReportStage.OPEN),
    ],
)
def test_every_state_has_a_stage(raw, stage):
    assert report_state(raw).stage is stage


def test_the_open_filter_matches_what_the_badge_calls_open():
    for raw in ("triaged", "pre-submission", ""):
        assert (report_state(raw).stage is ReportStage.OPEN) == (
            raw not in SETTLED_STATES
        )


def test_every_report_route_is_superuser_only():
    for route in router.routes:
        calls = {d.call for d in route.dependant.dependencies}
        assert get_current_superuser in calls, route.path


ADMIN_ONLY = {"detail": "Administrator access is required."}
HACKERONE = BountyPlatform.HACKERONE.value


@contextlib.asynccontextmanager
async def _client(session, user: User):
    async def same_session():
        yield session

    app.dependency_overrides[get_session] = same_session
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test" + API_V1_PREFIX,
        ) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


async def test_a_standard_user_is_refused_the_account(estate):
    member = await estate.member(estate.project_id)
    admin = await estate.session.get(User, estate.user_id)
    base = f"/bounty-reports/{HACKERONE}"
    async with _client(estate.session, member) as client:
        for path in (f"{base}/summary", f"{base}/programs", f"{base}/counts", base):
            refused = await client.get(path)
            assert (refused.status_code, refused.json()) == (403, ADMIN_ONLY), path
        refused = await client.post(f"{base}/sync")
        assert (refused.status_code, refused.json()) == (403, ADMIN_ONLY)
    async with _client(estate.session, admin) as client:
        assert (await client.get(f"{base}/summary")).status_code == 200


async def test_only_an_administrator_marks_the_updates_seen(estate):
    settings = await InstanceSettingsService(estate.session).get_or_create()
    member = await estate.member(estate.project_id)
    admin = await estate.session.get(User, estate.user_id)
    async with _client(estate.session, member) as client:
        refused = await client.post("/bounty-programs/events/seen")
    assert (refused.status_code, refused.json()) == (403, ADMIN_ONLY)
    await estate.session.refresh(settings)
    assert settings.bounty_events_seen_at is None
    async with _client(estate.session, admin) as client:
        assert (await client.post("/bounty-programs/events/seen")).status_code == 200
    await estate.session.refresh(settings)
    assert settings.bounty_events_seen_at is not None


async def test_the_account_totals_on_a_program_are_an_administrators(estate):
    handle = f"qz{uuid.uuid4().hex[:8]}"
    estate.session.add(
        BountyProgram(
            platform=HACKERONE,
            handle=handle,
            name="Qz Totals",
            program_state=ProgramState.PUBLIC.value,
            submission_state=SubmissionState.OPEN.value,
            reports_for_user=3,
            earnings_for_user=150.0,
        )
    )
    await estate.session.flush()
    member = await estate.member(estate.project_id)
    admin = await estate.session.get(User, estate.user_id)
    seen = {}
    for user in (admin, member):
        async with _client(estate.session, user) as client:
            listed = await client.get("/bounty-programs", params={"q": handle})
            detail = await client.get(f"/bounty-programs/{HACKERONE}/{handle}")
        rows = [*listed.json()["items"], detail.json()]
        seen[user.is_superuser] = [
            (r["reports_for_user"], r["earnings_for_user"]) for r in rows
        ]
    assert seen == {True: [(3, 150.0)] * 2, False: [(None, None)] * 2}


def test_a_standard_user_cannot_sort_by_the_accounts_reports():
    service = BountyProgramService(MagicMock())
    filters = dict.fromkeys(
        (
            "platforms",
            "sources",
            "q",
            "state",
            "submission",
            "bounty",
            "bookmarked",
            "joined",
            "scope",
        )
    )

    def order(sort: str, *, account: bool) -> str:
        return str(service.list_query(None, sort=sort, account=account, **filters))

    assert order("reports", account=False) == order("age", account=False)
    assert order("reports", account=True) != order("age", account=True)


def test_the_account_sorts_are_the_sorts_on_account_totals():
    assert {"reports"} == ACCOUNT_SORTS


@pytest.mark.parametrize("platform", ["not-a-platform", "a" * 300])
def test_an_unknown_platform_is_not_echoed(platform):
    for check in (tracked_platform, BountyProgramService.require_platform):
        with pytest.raises(HTTPException) as raised:
            check(platform)
        assert raised.value.status_code == 404
        assert raised.value.detail == "Platform not found."


def test_a_platform_without_reports_is_named():
    spec = next(p for p in PLATFORMS if not p.tracks_reports)
    with pytest.raises(HTTPException) as raised:
        tracked_platform(spec.key)
    assert raised.value.detail == f"{spec.label} has no report API."
