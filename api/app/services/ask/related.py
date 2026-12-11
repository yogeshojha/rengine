"""The web assets that share an identity with one web asset."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.ask.source import Source
from app.services.subdomain import SubdomainService
from shared.definitions.ask import (
    MAX_RELATED_HOSTS,
    MAX_RELATED_KINDS,
    AskPart,
    FactTone,
)
from shared.models.subdomain import SubdomainRelation
from shared.utils.text import counted

MAX_RELATED_FACTS = 2


async def load(
    session: AsyncSession, project_id: uuid.UUID, scan_id: uuid.UUID, name: str
) -> list[SubdomainRelation]:
    return await SubdomainService(session).related(project_id, scan_id, name)


def source(relations: Sequence[SubdomainRelation]) -> Source | None:
    kept = list(relations)[:MAX_RELATED_KINDS]
    if not kept:
        return None
    out = Source(
        AskPart.RELATED.value,
        "related_web_assets",
        label="related web assets",
        recorded=[
            {"shares": r.label, "with_web_assets": r.total, "on_targets": r.targets}
            for r in kept
        ],
    )
    for relation in kept:
        rest = relation.total - len(relation.hosts[:MAX_RELATED_HOSTS])
        hosts = ", ".join(relation.hosts[:MAX_RELATED_HOSTS])
        out.write(
            relation.label.lower(),
            f"{relation.value} | {hosts}" + (f" and {rest} more" if rest > 0 else ""),
        )
    for relation in kept[:MAX_RELATED_FACTS]:
        out.fact(
            FactTone.FOR,
            f"{relation.label} shared with {counted(relation.total, 'web asset')}",
            f"On {counted(relation.targets, 'target')}"
            if relation.targets > 1
            else None,
        )
    return out
