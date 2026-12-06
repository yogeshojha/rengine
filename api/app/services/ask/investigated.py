"""The latest Investigate verdict recorded for a finding."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.ask.source import Source, day
from shared.definitions.ask import MAX_RATIONALE_CHARS, AskPart, FactTone
from shared.definitions.investigate import VERDICT_LABELS, Verdict
from shared.models.investigate import Investigation
from shared.utils.text import counted

TONES: dict[str, FactTone] = {
    Verdict.REPRODUCED.value: FactTone.FOR,
    Verdict.CONFIRMED.value: FactTone.FOR,
    Verdict.NOT_REPRODUCED.value: FactTone.AGAINST,
    Verdict.FALSE_POSITIVE.value: FactTone.AGAINST,
    Verdict.NEEDS_PERSON.value: FactTone.UNKNOWN,
}


async def load(
    session: AsyncSession, target_id: uuid.UUID, fingerprint: str
) -> Source | None:
    row = (
        (
            await session.execute(
                select(Investigation)
                .where(
                    Investigation.target_id == target_id,
                    Investigation.fingerprint == fingerprint,
                    Investigation.verdict != Verdict.PENDING.value,
                )
                .order_by(Investigation.updated_at.desc())
                .limit(1)
            )
        )
        .scalars()
        .first()
    )
    if row is None:
        return None
    at = row.verified_at or row.updated_at
    label = VERDICT_LABELS.get(row.verdict, row.verdict)
    out = Source(
        AskPart.INVESTIGATION.value,
        "investigation",
        label="investigate rationale",
        recorded={
            "verdict": row.verdict,
            "label": label,
            "at": at,
            "requests_sent": row.requests_spent,
            "decided_by_rule": row.by_rule,
            "flags": len(row.flags or []),
        },
    )
    out.write("rationale", row.rationale, MAX_RATIONALE_CHARS)
    out.fact(
        TONES.get(row.verdict, FactTone.UNKNOWN),
        f"Investigate: {label.lower()}",
        f"{day(at)}, {counted(row.requests_spent, 'request')} sent",
    )
    return out
