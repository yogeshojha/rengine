from __future__ import annotations

from pydantic import BaseModel, Field


class DeclaredApp(BaseModel):
    platform: str
    app_id: str
    team_id: str | None = None
    host: str
    source: str
    grants: list[str] = Field(default_factory=list)
    fingerprints: int = 0


class AppLinksReport(BaseModel):
    hosts: list[str] = Field(default_factory=list)
    failed: list[str] = Field(default_factory=list)
    rate_limited: bool = False
    unsettled: dict[str, list[str]] = Field(default_factory=dict)
    apps: list[DeclaredApp] = Field(default_factory=list)

    def settled(self, platform: str) -> set[str]:
        """Hosts whose answer for the platform says what they declare."""
        return (
            set(self.hosts) - set(self.failed) - set(self.unsettled.get(platform, ()))
        )

    @property
    def answered(self) -> int:
        return len(self.hosts) - len(self.failed)
