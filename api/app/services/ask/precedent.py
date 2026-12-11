"""How the team reviewed the same check elsewhere, and the notes on a subject."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.definitions.ask import (
    MAX_NOTE_CHARS,
    MAX_PRECEDENT_REASONS,
    MAX_SUBJECT_NOTES,
)
from shared.definitions.surface import SurfaceDimension
from shared.definitions.vulnerabilities import VulnState
from shared.models.note import Note
from shared.models.vulnerability import VulnerabilityTriage
from shared.utils.text import clip_line, strip_control

Anchor = tuple[str, str]


@dataclass(frozen=True)
class Reason:
    state: str
    text: str


@dataclass(frozen=True)
class Precedent:
    on_target: dict[str, int] = field(default_factory=dict)
    on_other_targets: dict[str, int] = field(default_factory=dict)
    reasons: tuple[Reason, ...] = ()

    def count(self, state: VulnState) -> int:
        return self.on_target.get(state.value, 0)

    def recorded(self) -> dict | None:
        out = {
            "same_check_on_target": self.on_target,
            "same_check_on_other_targets": self.on_other_targets,
        }
        kept = {k: v for k, v in out.items() if v}
        return kept or None


def _line(text: str | None) -> str:
    return clip_line(" ".join(strip_control(text or "").split()), MAX_NOTE_CHARS)


async def _states(session: AsyncSession, *where) -> dict[str, int]:
    rows = await session.execute(
        select(VulnerabilityTriage.state, func.count())
        .where(VulnerabilityTriage.state != VulnState.OPEN.value, *where)
        .group_by(VulnerabilityTriage.state)
    )
    return {state: int(n) for state, n in rows.all()}


async def for_finding(
    session: AsyncSession,
    *,
    project_id: uuid.UUID,
    target_id: uuid.UUID,
    template_id: str | None,
    fingerprint: str,
) -> Precedent:
    if not template_id:
        return Precedent()
    same = VulnerabilityTriage.template_id == template_id
    on_target = await _states(
        session,
        same,
        VulnerabilityTriage.target_id == target_id,
        VulnerabilityTriage.fingerprint != fingerprint,
    )
    elsewhere = await _states(
        session,
        same,
        VulnerabilityTriage.project_id == project_id,
        VulnerabilityTriage.target_id != target_id,
    )
    reasons: tuple[Reason, ...] = ()
    if on_target:
        rows = await session.execute(
            select(Note.triage_state, Note.body)
            .join(
                VulnerabilityTriage,
                and_(
                    VulnerabilityTriage.target_id == Note.target_id,
                    VulnerabilityTriage.fingerprint == Note.asset_key,
                    VulnerabilityTriage.state == Note.triage_state,
                ),
            )
            .where(
                Note.target_id == target_id,
                Note.dimension == SurfaceDimension.VULNERABILITIES.value,
                Note.asset_key != fingerprint,
                same,
            )
            .order_by(Note.created_at.desc())
            .limit(MAX_PRECEDENT_REASONS * 4)
        )
        seen: dict[tuple[str, str], Reason] = {}
        for state, body in rows.all():
            text = _line(body)
            if text:
                seen.setdefault((state, text), Reason(state=state, text=text))
        reasons = tuple(seen.values())[:MAX_PRECEDENT_REASONS]
    return Precedent(on_target=on_target, on_other_targets=elsewhere, reasons=reasons)


async def notes(
    session: AsyncSession, target_id: uuid.UUID, anchors: list[Anchor]
) -> list[str]:
    """The newest notes written on the given assets, triage reasons left out."""
    wanted = [(d, k) for d, k in anchors if d and k]
    if not wanted:
        return []
    rows = await session.execute(
        select(Note.title, Note.body)
        .where(
            Note.target_id == target_id,
            Note.triage_state.is_(None),
            or_(*(and_(Note.dimension == d, Note.asset_key == k) for d, k in wanted)),
        )
        .order_by(Note.created_at.desc())
        .limit(MAX_SUBJECT_NOTES)
    )
    out: list[str] = []
    for title, body in rows.all():
        text = _line(f"{title}: {body}" if title else body)
        if text:
            out.append(text)
    return out
