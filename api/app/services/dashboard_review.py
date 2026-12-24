from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.api.access import not_found
from app.services.dashboard_overview import DashboardOverviewService
from shared.models.dashboard_review import DashboardReview, ReviewChange, ReviewEvent
from shared.models.user import User
from shared.models.vulnerability import Vulnerability


def _event(row: DashboardReview, actor: str | None, owner: str | None) -> ReviewEvent:
    return ReviewEvent.model_validate(
        {**row.model_dump(), "actor": actor, "owner": owner}
    )


async def reviews(
    session: AsyncSession,
    project_id: UUID,
    ids: list[UUID],
    *,
    history: bool = False,
    before: int | None = None,
) -> list[ReviewEvent]:
    owner = aliased(User)
    query = (
        select(DashboardReview, User.username, owner.username)
        .outerjoin(User, User.id == DashboardReview.actor_id)
        .outerjoin(owner, owner.id == DashboardReview.owner_id)
        .where(
            DashboardReview.project_id == project_id,
            DashboardReview.finding_id.in_(ids),
        )
        .order_by(DashboardReview.finding_id, DashboardReview.revision.desc())
    )
    if history:
        if before is not None:
            query = query.where(DashboardReview.revision < before)
        query = query.limit(25)
    else:
        query = query.distinct(DashboardReview.finding_id)
    return [_event(*row) for row in await session.execute(query)]


async def update_review(
    session: AsyncSession,
    project_id: UUID,
    finding_id: UUID,
    actor: User,
    change: ReviewChange,
) -> ReviewEvent:
    # Serialize even the first claim. A stale drawer must never overwrite a teammate.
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
    last = await session.scalar(
        select(DashboardReview)
        .where(
            DashboardReview.project_id == project_id,
            DashboardReview.finding_id == finding_id,
        )
        .order_by(DashboardReview.revision.desc())
        .limit(1)
    )
    if change.previous != (last.id if last else None):
        raise HTTPException(
            409, "Another reviewer updated this group. Refresh and try again."
        )
    owner = last.owner_id if last else None
    reviewed = bool(
        last
        and last.reviewed
        and last.latest_at == change.latest_at
        and last.finding_count == change.finding_count
        and last.host_count == change.host_count
    )
    if (
        owner
        and owner != actor.id
        and not (change.action == "release" and actor.is_superuser)
    ):
        raise HTTPException(409, "Another reviewer owns this group.")
    match change.action:
        case "claim" if not owner and not reviewed:
            owner = actor.id
        case "release" if owner:
            owner = None
        case "review" if not reviewed:
            reviewed = True
            owner = None
        case "reopen" if reviewed:
            reviewed = False
        case _:
            raise HTTPException(409, "This action is no longer available.")
    row = DashboardReview(
        project_id=project_id,
        finding_id=finding_id,
        actor_id=actor.id,
        owner_id=owner,
        revision=last.revision + 1 if last else 1,
        reviewed=reviewed,
        **change.model_dump(exclude={"previous"}),
    )
    session.add(row)
    await session.commit()
    return _event(row, actor.username, actor.username if owner else None)
