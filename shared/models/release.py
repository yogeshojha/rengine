from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import Column, Text
from sqlmodel import Field, SQLModel

from shared.definitions.updates import MAX_VERSION_LENGTH


class Release(SQLModel, table=True):
    """A published release, as the last check read it."""

    __tablename__ = "releases"

    version: str = Field(max_length=MAX_VERSION_LENGTH, primary_key=True)
    tag: str = Field(max_length=MAX_VERSION_LENGTH)
    published_at: datetime | None = Field(default=None)
    notes: str = Field(default="", sa_column=Column(Text, nullable=False))
    security: bool = Field(default=False)


class ReleaseRead(BaseModel):
    version: str
    tag: str
    published_at: datetime | None = None
    url: str
    notes: str = ""
    security: bool = False


class UpdateRead(BaseModel):
    status: str
    enabled: bool
    installed: str
    latest: str | None = None
    behind: int = 0
    security: bool = False
    releases: list[ReleaseRead] = []
    checked_at: datetime | None = None
    error: str | None = None
    install: str
    command: list[str] = []
    command_note: str | None = None
    guide_url: str
    releases_url: str
