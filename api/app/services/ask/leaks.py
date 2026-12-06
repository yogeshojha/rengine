"""Stolen logins and exposed secrets on one web asset, as counts."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.ask.source import Source
from shared.definitions.ask import MAX_SECRET_KINDS, AskPart, FactTone
from shared.models.infostealer import InfostealerLogin
from shared.models.secret import Secret
from shared.utils.text import counted


async def load(
    session: AsyncSession, *, scan_id: uuid.UUID, target_id: uuid.UUID, name: str
) -> Source | None:
    logins = (
        await session.execute(
            select(
                InfostealerLogin.audience,
                func.coalesce(func.sum(InfostealerLogin.credentials), 0),
                func.count(),
            )
            .where(
                InfostealerLogin.target_id == target_id, InfostealerLogin.host == name
            )
            .group_by(InfostealerLogin.audience)
        )
    ).all()
    secrets = (
        await session.execute(
            select(Secret.kind, Secret.state, func.count())
            .where(
                Secret.scan_id == scan_id,
                Secret.host == name,
                Secret.is_secret.is_(True),
            )
            .group_by(Secret.kind, Secret.state)
            .order_by(func.count().desc(), Secret.kind)
        )
    ).all()
    if not logins and not secrets:
        return None
    stolen = {audience: int(n) for audience, n, _ in logins}
    kinds: dict[str, int] = {}
    states: dict[str, int] = {}
    for kind, state, n in secrets:
        kinds[kind] = kinds.get(kind, 0) + int(n)
        states[state] = states.get(state, 0) + int(n)
    total = sum(kinds.values())
    out = Source(
        AskPart.LEAKS.value,
        "leaks",
        recorded={
            "stolen_logins_by_audience": stolen,
            "login_urls_listed": sum(int(urls) for _, _, urls in logins),
            "secrets": total,
            "secrets_by_kind": dict(list(kinds.items())[:MAX_SECRET_KINDS]),
            "secrets_by_state": states,
        },
    )
    if stolen:
        out.fact(
            FactTone.AGAINST,
            f"{counted(sum(stolen.values()), 'stolen login')} recorded for this host",
            ", ".join(f"{n} {audience}" for audience, n in stolen.items()),
        )
    if total:
        out.fact(
            FactTone.AGAINST,
            f"{counted(total, 'secret')} found in its responses",
            ", ".join(
                f"{n} {kind}" for kind, n in list(kinds.items())[:MAX_SECRET_KINDS]
            ),
        )
    return out
