import uuid
from datetime import datetime

from pydantic import BaseModel, Field
from sqlalchemy import Column, Index, UniqueConstraint
from sqlalchemy.types import JSON
from sqlmodel import Field as SQLField
from sqlmodel import SQLModel

from shared.definitions.mobile_apps import (
    MAX_APP_ID_LENGTH,
    MAX_IDENTIFIER_LENGTH,
    MAX_NAME_LENGTH,
    MAX_STORE_URL_LENGTH,
    MAX_TEAM_LENGTH,
)
from shared.utils.datetime import utc_now


class TargetMobileApps(SQLModel, table=True):
    """One target's last mobile app lookup."""

    __tablename__ = "target_mobile_apps"

    id: uuid.UUID = SQLField(default_factory=uuid.uuid4, primary_key=True)
    target_id: uuid.UUID = SQLField(
        foreign_key="targets.id", unique=True, index=True, ondelete="CASCADE"
    )
    first_checked_at: datetime = SQLField(default_factory=utc_now)
    checked_at: datetime = SQLField(default_factory=utc_now)
    hosts: list = SQLField(default_factory=list, sa_column=Column(JSON, nullable=False))
    hosts_failed: int = SQLField(default=0)


class MobileApp(SQLModel, table=True):
    __tablename__ = "mobile_apps"
    __table_args__ = (
        UniqueConstraint(
            "target_id", "platform", "identifier", name="uq_mobile_apps_identity"
        ),
        Index("ix_mobile_apps_target_first_seen", "target_id", "first_seen"),
    )

    id: uuid.UUID = SQLField(default_factory=uuid.uuid4, primary_key=True)
    target_id: uuid.UUID = SQLField(foreign_key="targets.id", ondelete="CASCADE")
    platform: str = SQLField(max_length=16)
    identifier: str = SQLField(max_length=MAX_IDENTIFIER_LENGTH)
    app_id: str = SQLField(max_length=MAX_APP_ID_LENGTH)
    team_id: str | None = SQLField(default=None, max_length=MAX_TEAM_LENGTH)
    build: str = SQLField(max_length=16)
    fingerprints: int = SQLField(default=0)
    hosts: list = SQLField(default_factory=list, sa_column=Column(JSON, nullable=False))
    grants: list = SQLField(
        default_factory=list, sa_column=Column(JSON, nullable=False)
    )
    name: str | None = SQLField(default=None, max_length=MAX_NAME_LENGTH)
    seller: str | None = SQLField(default=None, max_length=MAX_NAME_LENGTH)
    store_url: str | None = SQLField(default=None, max_length=MAX_STORE_URL_LENGTH)
    store_checked_at: datetime | None = SQLField(default=None)
    first_seen: datetime = SQLField(default_factory=utc_now)
    last_seen: datetime = SQLField(default_factory=utc_now)


class MobileAppChange(SQLModel, table=True):
    """What one lookup added to or removed from a target's apps."""

    __tablename__ = "mobile_app_changes"
    __table_args__ = (
        Index("ix_mobile_app_changes_target_checked", "target_id", "checked_at"),
    )

    id: uuid.UUID = SQLField(default_factory=uuid.uuid4, primary_key=True)
    target_id: uuid.UUID = SQLField(foreign_key="targets.id", ondelete="CASCADE")
    scan_id: uuid.UUID | None = SQLField(
        default=None, foreign_key="scans.id", index=True, ondelete="SET NULL"
    )
    checked_at: datetime = SQLField(default_factory=utc_now)
    previous_checked_at: datetime | None = SQLField(default=None)
    apps_from: int = SQLField(default=0)
    apps_to: int = SQLField(default=0)
    added: list = SQLField(default_factory=list, sa_column=Column(JSON, nullable=False))
    removed: list = SQLField(
        default_factory=list, sa_column=Column(JSON, nullable=False)
    )


class ChangedApp(BaseModel):
    platform: str
    identifier: str
    app_id: str
    team_id: str | None = None
    build: str
    hosts: list[str] = Field(default_factory=list)


class MobileAppChangeRead(BaseModel):
    id: uuid.UUID
    scan_id: uuid.UUID | None = None
    checked_at: datetime
    previous_checked_at: datetime | None = None
    apps_from: int = 0
    apps_to: int = 0
    added: list[ChangedApp] = Field(default_factory=list)
    removed: list[ChangedApp] = Field(default_factory=list)


class MobileAppRead(BaseModel):
    platform: str
    identifier: str
    app_id: str
    team_id: str | None = None
    build: str
    fingerprints: int = 0
    hosts: list[str] = Field(default_factory=list)
    grants: list[str] = Field(default_factory=list)
    name: str | None = None
    seller: str | None = None
    store_url: str | None = None
    first_seen: datetime
    is_new: bool = False


class MobileAppsSummary(BaseModel):
    checked_at: datetime
    hosts_checked: int = 0
    hosts_failed: int = 0
    total: int = 0
    ios: int = 0
    android: int = 0
    not_production: int = 0
    new: int = 0


class TargetMobileAppsRead(MobileAppsSummary):
    first_checked_at: datetime
    hosts: list[str] = Field(default_factory=list)
    declaring_hosts: int = 0
    apps: list[MobileAppRead] = Field(default_factory=list)
    changes: list[MobileAppChangeRead] = Field(default_factory=list)


class MobileAppsBetween(BaseModel):
    """Apps added and removed between two points in a target's history."""

    added: int = 0
    removed: int = 0
