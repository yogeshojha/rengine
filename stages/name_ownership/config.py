from __future__ import annotations

from pydantic import Field

from stages.config import StageConfig


class NameOwnershipConfig(StageConfig):
    enabled: bool = Field(
        default=True,
        title="Check hostname ownership",
        description="Flags hostnames serving third-party content or lacking a configured site.",
    )
