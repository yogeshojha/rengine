"""Declarations folded into one entry per app."""

from __future__ import annotations

from dataclasses import dataclass, field

from shared.definitions.mobile_apps import (
    GRANT_ORDER,
    MAX_APPS,
    PLATFORM_ORDER,
    build_of,
    identifier_of,
)
from tools.applinks.models import DeclaredApp

_GRANT_RANK = {grant: i for i, grant in enumerate(GRANT_ORDER)}
_PLATFORM_RANK = {platform: i for i, platform in enumerate(PLATFORM_ORDER)}


def platform_rank(platform: str) -> int:
    return _PLATFORM_RANK.get(platform, len(_PLATFORM_RANK))


def by_reach(name: str) -> tuple[int, int, str]:
    """Shortest names first."""
    return (name.count("."), len(name), name)


def ordered_grants(grants: set[str]) -> list[str]:
    return sorted(grants, key=lambda g: _GRANT_RANK.get(g, len(_GRANT_RANK)))


@dataclass
class FoldedApp:
    platform: str
    identifier: str
    app_id: str
    team_id: str | None
    build: str
    hosts: set[str] = field(default_factory=set)
    grants: set[str] = field(default_factory=set)
    fingerprints: int = 0


def fold(declared: list[DeclaredApp]) -> list[FoldedApp]:
    """One entry per platform and identifier, in display order, capped at MAX_APPS."""
    found: dict[tuple[str, str], FoldedApp] = {}
    for app in declared:
        identifier = identifier_of(app.platform, app.app_id, app.team_id)
        entry = found.get((app.platform, identifier))
        if entry is None:
            entry = found[(app.platform, identifier)] = FoldedApp(
                platform=app.platform,
                identifier=identifier,
                app_id=app.app_id,
                team_id=app.team_id,
                build=build_of(app.app_id),
            )
        entry.hosts.add(app.host)
        entry.grants.update(app.grants)
        entry.fingerprints = max(entry.fingerprints, app.fingerprints)
    ranked = sorted(
        found.values(),
        key=lambda a: (platform_rank(a.platform), a.app_id, a.identifier),
    )
    return ranked[:MAX_APPS]
