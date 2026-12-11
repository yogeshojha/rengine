import uuid
from datetime import datetime

from pydantic import field_validator
from sqlalchemy import Column, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import JSON
from sqlmodel import Field, SQLModel

from shared.definitions.features import DEFAULT_FEATURES, FEATURES, Feature, stored
from shared.utils.datetime import utc_now

MAX_PROJECTS = 1000


class UserBase(SQLModel):
    email: str = Field(unique=True, index=True, max_length=255)
    username: str = Field(unique=True, index=True, max_length=50)
    is_active: bool = Field(default=True)
    is_superuser: bool = Field(default=False)
    can_create_projects: bool = Field(
        default=False, sa_column_kwargs={"server_default": text("false")}
    )


class User(UserBase, table=True):
    __tablename__ = "users"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    hashed_password: str
    totp_secret_encrypted: str | None = Field(default=None)
    totp_enabled: bool = Field(default=False)
    totp_backup_codes: list | None = Field(
        default=None, sa_column=Column(JSON, nullable=True)
    )
    features: list[str] = Field(
        default_factory=list,
        sa_column=Column(JSONB, nullable=False, server_default=text("'[]'::jsonb")),
    )
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime | None = Field(default=None)


class UserAdminCreate(SQLModel):
    email: str
    username: str
    password: str
    is_superuser: bool = False
    can_create_projects: bool = False
    project_ids: list[uuid.UUID] = Field(default_factory=list, max_length=MAX_PROJECTS)
    features: list[Feature] = Field(
        default_factory=lambda: list(DEFAULT_FEATURES), max_length=len(FEATURES)
    )


class UserAdminUpdate(SQLModel):
    is_active: bool | None = None
    is_superuser: bool | None = None
    can_create_projects: bool | None = None
    features: list[Feature] | None = Field(default=None, max_length=len(FEATURES))


class UserProjects(SQLModel):
    project_ids: list[uuid.UUID] = Field(max_length=MAX_PROJECTS)


class UserRead(UserBase):
    id: uuid.UUID
    totp_enabled: bool = False
    created_at: datetime
    updated_at: datetime | None = None
    project_ids: list[uuid.UUID] = Field(default_factory=list)
    features: list[str] = Field(default_factory=list)
    effective_features: list[str] = Field(default_factory=list)

    @field_validator("features", mode="before")
    @classmethod
    def _known_features(cls, value: object) -> list[str]:
        return stored(value if isinstance(value, list) else None)


class UserSummary(SQLModel):
    id: uuid.UUID
    username: str
