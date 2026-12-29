from __future__ import annotations

from pydantic import Field

from stages.config import StageConfig


class CdnCheckConfig(StageConfig):
    enabled: bool = Field(
        default=True,
        title="Attribute CDN and cloud providers",
        description="Identifies addresses associated with CDN, WAF and cloud providers.",
    )
