from __future__ import annotations

from pydantic import Field

from stages.config import StageConfig


class SessionCheckConfig(StageConfig):
    enabled: bool = Field(
        default=True,
        title="Check the session before scanning",
        description="Compares two requests, one with scan context credentials and one without. Requires configured credentials.",
    )
