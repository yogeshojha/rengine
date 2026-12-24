from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.services.dashboard_overview import DashboardOverviewService
from app.services.dashboard_review import reviews, update_review
from shared.models.dashboard_review import ReviewChange
from shared.models.user import User

pytestmark = pytest.mark.api


async def test_team_review_conflicts_history_and_project_boundary(estate, now):
    session = estate.session
    await estate.scan("one.example", "first", at=now)
    await estate.vulns("first", [("one", "critical")], at=now)
    result = await DashboardOverviewService(session).overview(estate.project_id, "7d")
    (finding,) = result.risk.queue
    user = await session.get(User, estate.user_id)
    other = User(username="other", email="other@example.test", hashed_password="x")
    session.add(other)
    await session.flush()
    change = ReviewChange(
        action="claim",
        previous=None,
        latest_at=finding.latest_at,
        finding_count=1,
        host_count=1,
    )

    async def apply(actor, body, project=estate.project_id):
        return await update_review(session, project, finding.id, actor, body)

    with pytest.raises(HTTPException) as exc:
        await apply(user, change.model_copy(update={"finding_count": 2}))
    assert exc.value.status_code == 409
    claimed = await apply(user, change)
    assert claimed.owner == user.username
    with pytest.raises(HTTPException) as exc:
        await apply(other, change)
    assert exc.value.status_code == 409
    mark = change.model_copy(update={"previous": claimed.id, "action": "review"})
    with pytest.raises(HTTPException) as exc:
        await apply(other, mark)
    assert exc.value.status_code == 409
    with pytest.raises(HTTPException) as exc:
        await apply(user, mark, uuid4())
    assert exc.value.status_code == 404
    marked = await apply(user, mark)
    assert marked.reviewed
    assert not marked.owner
    undone = await apply(
        other, change.model_copy(update={"previous": marked.id, "action": "reopen"})
    )
    assert not undone.reviewed
    ids = [finding.id]
    # A new event after opening the drawer must not shift the history page.
    assert await reviews(
        session, estate.project_id, ids, history=True, before=marked.revision
    ) == [claimed]
    assert await reviews(session, uuid4(), ids) == []
    assert await reviews(session, estate.project_id, ids) == [undone]
    assert await reviews(session, estate.project_id, ids, history=True) == [
        undone,
        marked,
        claimed,
    ]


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
