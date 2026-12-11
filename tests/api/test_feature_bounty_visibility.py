"""Bounty notifications, What's new sections and stream frames follow Bounty Hub."""

from __future__ import annotations

import json
import uuid

import httpx
import pytest
from starlette.requests import Request

from app.api.deps import get_current_active_user
from app.api.v1 import events
from app.api.v1 import whats_new as whats_new_api
from app.config import API_V1_PREFIX
from app.core.database import get_session
from app.main import app
from shared.definitions.features import (
    DEFAULT_FEATURES,
    NOTIFICATION_FEATURE,
    Feature,
    withheld_notifications,
)
from shared.enums.notification import NotificationSeverity, NotificationType
from shared.enums.sse import SSEEventType
from shared.models.notification import Notification
from shared.models.user import User
from shared.sse import SSEManager

pytestmark = pytest.mark.api

BOUNTY_TYPES = frozenset(NOTIFICATION_FEATURE)
WITH_BOUNTY_HUB = (*DEFAULT_FEATURES, Feature.BOUNTY_HUB)


def _request() -> Request:
    return Request({"type": "http", "method": "GET", "path": "/", "headers": []})


def _frame(event_type: str, notification_type: str) -> str:
    return SSEManager._format_message(
        "broadcast", event_type, {"type": notification_type, "title": "t"}
    )


def test_a_feature_holder_sees_every_notification_type():
    assert withheld_notifications(frozenset(Feature)) == frozenset()
    assert withheld_notifications(frozenset(DEFAULT_FEATURES)) == BOUNTY_TYPES


def test_the_stream_drops_a_bounty_notification_without_bounty_hub():
    hidden = frozenset(t.value for t in BOUNTY_TYPES)
    watch = _frame(SSEEventType.NOTIFICATION.value, NotificationType.WATCH.value)
    scan = _frame(SSEEventType.NOTIFICATION.value, NotificationType.SCAN.value)
    other = _frame(SSEEventType.SCAN.value, NotificationType.WATCH.value)
    assert json.loads(watch.split("data: ", 1)[1])["data"]["type"] == "watch"
    assert events.withheld(watch, hidden)
    assert not events.withheld(scan, hidden)
    assert not events.withheld(other, hidden)
    assert not events.withheld(watch, frozenset())
    assert not events.withheld("event: heartbeat\ndata: {}\n\n", hidden)


def test_the_stream_hides_what_the_stored_features_lack():
    tag = uuid.uuid4().hex[:8]
    member = User(
        id=uuid.uuid4(),
        username=f"v{tag}",
        email=f"v{tag}@test.local",
        hashed_password="x",
        features=[f.value for f in DEFAULT_FEATURES],
    )
    admin = User.model_validate(member, update={"is_superuser": True})
    assert events.hidden_types(member) == frozenset(t.value for t in BOUNTY_TYPES)
    assert events.hidden_types(admin) == frozenset()


@pytest.fixture
async def notified(flush_only, estate):
    for kind in (
        NotificationType.SCAN,
        NotificationType.WATCH,
        NotificationType.INTEGRATION,
    ):
        estate.session.add(
            Notification(
                type=kind,
                severity=NotificationSeverity.INFO,
                title=kind.value,
                message="m",
                project_id=estate.project_id,
            )
        )
    await estate.session.flush()
    return estate


async def _bell(estate, user) -> tuple[dict, list[str]]:
    async def session():
        yield estate.session

    app.dependency_overrides[get_session] = session
    app.dependency_overrides[get_current_active_user] = lambda: user
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as http:
            query = {"project_id": str(estate.project_id)}
            stats = (
                await http.get(f"{API_V1_PREFIX}/notifications/stats", params=query)
            ).json()
            page = (
                await http.get(f"{API_V1_PREFIX}/notifications", params=query)
            ).json()
    finally:
        app.dependency_overrides.clear()
    return stats, sorted(row["title"] for row in page["items"])


async def test_the_bell_counts_the_rows_it_lists(notified):
    without = await notified.member()
    with_hub = await notified.member(features=WITH_BOUNTY_HUB)

    stats, titles = await _bell(notified, without)
    assert titles == [NotificationType.SCAN.value]
    assert stats["total"] == len(titles)

    stats, titles = await _bell(notified, with_hub)
    assert titles == sorted(t.value for t in (NotificationType.SCAN, *BOUNTY_TYPES))
    assert stats["total"] == len(titles)


async def test_whats_new_keeps_bounty_sections_for_bounty_hub_alone(estate):
    without = await estate.member()
    with_hub = await estate.member(features=WITH_BOUNTY_HUB)
    assert not await whats_new_api._bounty(_request(), estate.session, without)
    assert await whats_new_api._bounty(_request(), estate.session, with_hub)
