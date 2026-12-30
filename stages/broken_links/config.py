from __future__ import annotations

from pydantic import Field

from stages.config import StageConfig


class BrokenLinksConfig(StageConfig):
    enabled: bool = Field(
        default=True,
        title="Check broken links",
        description="Flags scripts, frames and stylesheets linked to potentially registrable domains.",
    )
