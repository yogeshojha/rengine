from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import not_found
from app.services.dashboard_overview import DashboardOverviewService
from shared.models.dashboard_review import DashboardReview, ReviewChange, ReviewMark
from shared.models.vulnerability import Vulnerability


async def reviews(
    session: AsyncSession, project_id: UUID, user_id: UUID, ids: list[UUID]
) -> list[ReviewMark]:
    rows = await session.scalars(
        select(DashboardReview).where(
            DashboardReview.user_id == user_id,
            DashboardReview.project_id == project_id,
            DashboardReview.finding_id.in_(ids),
        )
    )
    return [ReviewMark.model_validate(row) for row in rows]


async def update_review(
    session: AsyncSession,
    project_id: UUID,
    user_id: UUID,
    finding_id: UUID,
    change: ReviewChange,
) -> ReviewMark | None:
    # Serialize the first mark and guard against stale undo actions in another tab.
    found = await session.scalar(
        select(Vulnerability)
        .where(Vulnerability.id == finding_id, Vulnerability.project_id == project_id)
        .with_for_update()
    )
    if not found:
        raise not_found(noun="Finding")
    page = await DashboardOverviewService(session).review_page(
        project_id, frozenset([found.target_id]), 0, template=found.template_id
    )
    group = page.queue[0] if page.review_groups else None
    if (
        not group
        or group.id != finding_id
        or group.finding_count != change.finding_count
        or group.host_count != change.host_count
        or group.latest_at != change.latest_at
    ):
        raise HTTPException(
            409, "The findings changed. Refresh before reviewing this group."
        )
    mark = await session.scalar(
        select(DashboardReview).where(
            DashboardReview.user_id == user_id,
            DashboardReview.project_id == project_id,
            DashboardReview.finding_id == finding_id,
        )
    )
    if change.previous != (mark.id if mark else None):
        raise HTTPException(409, "Your review changed. Refresh and try again.")

    if mark:
        await session.delete(mark)
        await session.flush()
    result = None
    if change.reviewed:
        mark = DashboardReview(
            project_id=project_id,
            user_id=user_id,
            finding_id=finding_id,
            finding_count=group.finding_count,
            host_count=group.host_count,
            latest_at=group.latest_at,
        )
        session.add(mark)
        result = ReviewMark.model_validate(mark)
    await session.commit()
    return result
