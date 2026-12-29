"""Private dashboard progress, independent of the underlying finding status."""

from datetime import datetime
from uuid import UUID, uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, PositiveInt
from sqlalchemy import Index
from sqlmodel import Field, SQLModel

from shared.utils.datetime import utc_now


class DashboardReview(SQLModel, table=True):
    __tablename__ = "dashboard_reviews"
    __table_args__ = (
        Index(
            "ix_dashboard_reviews_user_group",
            "user_id",
            "project_id",
            "finding_id",
            unique=True,
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(foreign_key="users.id", ondelete="CASCADE")
    project_id: UUID = Field(foreign_key="projects.id", ondelete="CASCADE", index=True)
    finding_id: UUID = Field(
        foreign_key="vulnerabilities.id", ondelete="CASCADE", index=True
    )
    finding_count: int
    host_count: int
    latest_at: datetime
    created_at: datetime = Field(default_factory=utc_now)


class ReviewSnapshot(BaseModel):
    finding_count: PositiveInt
    host_count: PositiveInt
    latest_at: AwareDatetime


class ReviewChange(ReviewSnapshot):
    model_config = ConfigDict(extra="forbid")

    reviewed: bool
    previous: UUID | None


class ReviewMark(ReviewSnapshot):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    finding_id: UUID
