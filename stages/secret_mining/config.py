from __future__ import annotations

from pydantic import Field

from stages.config import StageConfig


class SecretMiningConfig(StageConfig):
    enabled: bool = Field(
        default=True,
        title="Response secret mining",
        description=(
            "Extracts credentials, tokens, keys and contacts from stored responses without additional requests."
        ),
    )
