from datetime import timedelta
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.deps import get_current_user
from app.config import API_V1_PREFIX
from app.core.database import get_session
from app.main import app
from app.services.dashboard_overview import DashboardOverviewService
from app.services.dashboard_review import reviews, update_review
from shared.models.dashboard_review import ReviewChange

pytestmark = pytest.mark.api


async def test_review_api_uses_signed_in_member(estate, now, monkeypatch):
    await estate.scan("one.example", "run", at=now)
    await estate.vulns("run", [("one", "critical")], at=now)
    reviewer = await estate.member(features=["triage"])
    reader = await estate.member(features=[])
    project = estate.project_id
    (group,) = (
        await DashboardOverviewService(estate.session).review_page(project, None, 0)
    ).queue
    params = {"project_id": str(project)}
    query = {**params, "finding_id": str(group.id)}
    body = ReviewChange(
        reviewed=True,
        previous=None,
        latest_at=group.latest_at,
        finding_count=1,
        host_count=1,
    ).model_dump(mode="json")
    path = f"{API_V1_PREFIX}/dashboard/reviews"
    actor = reviewer
    monkeypatch.setitem(app.dependency_overrides, get_current_user, lambda: actor)
    monkeypatch.setitem(app.dependency_overrides, get_session, lambda: estate.session)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        saved = await client.post(f"{path}/{group.id}", params=params, json=body)
        assert saved.status_code == 200
        assert (await client.get(path, params=query)).json() == [saved.json()]
        actor = reader
        assert (await client.get(path, params=query)).json() == []
        refused = await client.post(f"{path}/{group.id}", params=params, json=body)
        assert refused.status_code == 403
        actor = reviewer
        assert (await client.get(path, params=query)).json() == [saved.json()]


async def test_private_review_progress_and_undo(estate, now):
    session = estate.session
    await estate.scan("one.example", "first", at=now)
    await estate.vulns("first", [("one", "critical")], at=now)
    service = DashboardOverviewService(session)
    project = estate.project_id
    (finding,) = (await service.overview(project, "7d")).risk.queue
    user = estate.user_id
    other = await estate.member()
    ids = [finding.id]
    change = ReviewChange(
        reviewed=True,
        previous=None,
        latest_at=finding.latest_at,
        finding_count=1,
        host_count=1,
    )

    async def apply(actor, body, pid=project):
        return await update_review(session, pid, actor, finding.id, body)

    with pytest.raises(HTTPException) as exc:
        await apply(user, change.model_copy(update={"finding_count": 2}))
    assert exc.value.status_code == 409
    with pytest.raises(HTTPException) as exc:
        await apply(user, change, uuid4())
    assert exc.value.status_code == 404
    first = await apply(user, change)
    assert first is not None
    assert first.finding_id == finding.id
    assert await reviews(session, project, user, ids) == [first]
    assert await reviews(session, project, other.id, ids) == []
    assert await reviews(session, uuid4(), user, ids) == []
    second = await apply(other.id, change)
    assert second is not None
    assert second.id != first.id

    undo = change.model_copy(update={"previous": first.id, "reviewed": False})
    with pytest.raises(HTTPException) as exc:
        await apply(other.id, undo)
    assert exc.value.status_code == 409
    assert await apply(user, undo) is None
    assert await reviews(session, project, user, ids) == []
    assert await reviews(session, project, other.id, ids) == [second]
    again = await apply(user, change)
    with pytest.raises(HTTPException) as exc:
        await apply(user, undo)
    assert exc.value.status_code == 409
    assert await reviews(session, project, user, ids) == [again]
    assert (await service.overview(project, "7d")).risk.queue == [finding]


async def test_changed_group_requires_a_fresh_review(estate, now):
    await estate.scan("one.example", "run", at=now)
    await estate.vulns("run", [("first", "critical")], at=now, template="check")
    session = estate.session
    project = estate.project_id
    user = estate.user_id
    service = DashboardOverviewService(session)
    (group,) = (await service.overview(project, "7d")).risk.queue
    change = ReviewChange(
        reviewed=True,
        previous=None,
        latest_at=group.latest_at,
        finding_count=1,
        host_count=1,
    )
    mark = await update_review(session, project, user, group.id, change)
    assert mark is not None
    await estate.vulns(
        "run", [("second", "high")], at=now, host="another.example", template="check"
    )
    # Read the live group, as the write path does, while the dashboard snapshot is stale.
    (changed,) = (await service.review_page(project, None, 0)).queue
    assert changed.id == group.id
    assert changed.host_count == 2
    assert changed.finding_count == 2
    with pytest.raises(HTTPException) as exc:
        await update_review(
            session,
            project,
            user,
            group.id,
            change.model_copy(update={"previous": mark.id}),
        )
    assert exc.value.status_code == 409
    updated = await update_review(
        session,
        project,
        user,
        group.id,
        change.model_copy(
            update={"previous": mark.id, "host_count": 2, "finding_count": 2}
        ),
    )
    assert updated is not None
    assert updated.id != mark.id
    assert await reviews(session, project, user, [group.id]) == [updated]


@pytest.mark.parametrize("extra", [{"user_id": str(uuid4())}, {"action": "claim"}])
def test_rejects_review_owner_or_assignment(extra, now):
    with pytest.raises(ValidationError):
        ReviewChange(
            reviewed=True,
            previous=None,
            latest_at=now,
            finding_count=1,
            host_count=1,
            **extra,
        )


async def test_all_evidence_pages_and_completion_day(estate, now):
    at = (now - timedelta(days=2)).replace(hour=23, minute=59)
    for i in range(31):
        await estate.scan("one.example", str(i), at=at, status="failed")
    await estate.scan("two.example", "excluded", at=at, status="failed")
    scope = frozenset([await estate.target("one.example")])
    service = DashboardOverviewService(estate.session)
    data = await service.overview(estate.project_id, "7d", scope)
    assert data.daily[-2].failed == data.briefing[-2].failed == 31
    assert data.daily[-3].runs == 0
    first, second = [
        await service.evidence(estate.project_id, scope, at, now, offset)
        for offset in [0, 25]
    ]
    assert first.coverage.runs == second.coverage.runs == 31
    records = first.coverage.examples + second.coverage.examples
    assert len({r.scan_id for r in records}) == len(records) == 31
    assert {r.target_id for r in records} == scope


async def test_queue_totals_and_paging(estate, now):
    await estate.scan("one.example", "run", at=now)
    await estate.vulns("run", [(str(i), "high") for i in range(43)], at=now)
    service = DashboardOverviewService(estate.session)
    data = await service.overview(estate.project_id, "7d")
    more = await service.review_page(estate.project_id, None, 40)
    assert (
        data.risk.review_groups == more.review_groups == data.risk.review_findings == 43
    )
    assert len(data.risk.queue) == 40
    assert len(more.queue) == 3
    assert len({row.id for row in data.risk.queue + more.queue}) == 43
