import uuid
from datetime import datetime
from functools import partial

from pydantic import field_validator
from sqlmodel import Field, SQLModel

from shared.utils.datetime import utc_now
from shared.utils.validation import clean_name

MAX_DESCRIPTION = 1000
MAX_LABEL = 50


class ProjectBase(SQLModel):
    name: str = Field(max_length=50)


class Project(ProjectBase, table=True):
    __tablename__ = "projects"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    slug: str = Field(max_length=100, unique=True, index=True)
    description: str | None = Field(default=None, max_length=MAX_DESCRIPTION)
    label: str | None = Field(default=None, max_length=MAX_LABEL)
    is_active: bool = Field(default=True)
    created_at: datetime = Field(default_factory=utc_now)
    created_by: uuid.UUID = Field(foreign_key="users.id")


class ProjectRename(ProjectBase):
    _validate_name = field_validator("name")(partial(clean_name, max_len=50))


class ProjectCreate(ProjectRename):
    description: str | None = Field(default=None, max_length=MAX_DESCRIPTION)
    label: str | None = Field(default=None, max_length=MAX_LABEL)


class ProjectRead(ProjectBase):
    target_count: int
    id: uuid.UUID
    slug: str
    description: str | None = None
    label: str | None = None
    is_active: bool
    created_at: datetime
    created_by: uuid.UUID
