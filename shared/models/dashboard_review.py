"""An append-only record of team review decisions, independent of finding status."""

from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from pydantic import AwareDatetime, BaseModel, PositiveInt
from sqlalchemy import Index
from sqlmodel import Field, SQLModel

from shared.utils.datetime import utc_now

ReviewAction = Literal["claim", "release", "review", "reopen"]


class DashboardReview(SQLModel, table=True):
    __tablename__ = "dashboard_reviews"
    __table_args__ = (
        Index(
            "ix_dashboard_reviews_group",
            "project_id",
            "finding_id",
            "revision",
            unique=True,
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    project_id: UUID = Field(foreign_key="projects.id", ondelete="CASCADE")
    finding_id: UUID = Field(
        foreign_key="vulnerabilities.id", ondelete="CASCADE", index=True
    )
    revision: int
    actor_id: UUID | None = Field(foreign_key="users.id", ondelete="SET NULL")
    owner_id: UUID | None = Field(foreign_key="users.id", ondelete="SET NULL")
    action: str = Field(max_length=12)
    reviewed: bool
    finding_count: int
    host_count: int
    latest_at: datetime
    created_at: datetime = Field(default_factory=utc_now)


class ReviewChange(BaseModel):
    action: ReviewAction
    previous: UUID | None
    finding_count: PositiveInt
    host_count: PositiveInt
    latest_at: AwareDatetime


class ReviewEvent(BaseModel):
    id: UUID
    revision: int
    finding_id: UUID
    actor: str | None
    owner: str | None
    owner_id: UUID | None
    action: ReviewAction
    reviewed: bool
    finding_count: int
    host_count: int
    latest_at: datetime
    created_at: datetime
