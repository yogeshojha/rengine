"""What the stored rows say about a finding, before anyone asks."""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING

from app.services.ask import callback
from shared.definitions.ask import (
    MAX_CITED_LINES,
    MAX_FACT_DETAIL,
    EvidenceField,
    FactTone,
    Verdict,
)
from shared.definitions.evidence import Evidence
from shared.definitions.oast import OAST_TAG
from shared.definitions.vulnerabilities import VulnState
from shared.models.ask import Fact
from shared.models.software import SoftwareCve
from shared.models.vulnerability import VulnerabilityRead
from shared.services.issue_tracking.body import mask_secrets
from shared.services.tool_output import hides_values
from shared.utils.text import clip_line, counted

if TYPE_CHECKING:
    from app.services.ask.check import CheckDigest
    from app.services.ask.precedent import Precedent

BLOCKED_STATUSES = frozenset({401, 403, 429})
EVIDENCE_TONES = frozenset({FactTone.FOR.value})


def lines_with(text: str | None, needles: Iterable[str]) -> list[int]:
    """1-based lines of `text` holding any of the needles."""
    wanted = [n for n in needles if n]
    if not text or not wanted:
        return []
    found: list[int] = []
    for number, line in enumerate(text.split("\n"), 1):
        if any(n in line for n in wanted):
            found.append(number)
            if len(found) >= MAX_CITED_LINES:
                break
    return found


def hides_extracted(v: VulnerabilityRead) -> bool:
    return hides_values(v.template_id, v.tags)


def _clip(text: str | None) -> str | None:
    return clip_line(text, MAX_FACT_DETAIL) if text else None


class _Facts:
    def __init__(self) -> None:
        self.rows: list[Fact] = []

    def add(
        self,
        tone: FactTone,
        label: str,
        *,
        detail: str | None = None,
        field: str | None = None,
        lines: Iterable[int] = (),
    ) -> None:
        self.rows.append(
            Fact(
                n=len(self.rows) + 1,
                tone=tone.value,
                label=label,
                detail=_clip(detail),
                field=field,
                lines=list(lines),
            )
        )


def _matcher(facts: _Facts, v: VulnerabilityRead, check: CheckDigest | None) -> None:
    located = lines_with(v.response, check.words(v.matcher_name)) if check else []
    if not (v.matcher_name or located):
        return
    facts.add(
        FactTone.FOR,
        f"Matcher {v.matcher_name} matched"
        if v.matcher_name
        else "Matcher words in the response",
        detail=check.summary(v.matcher_name) if check else None,
        field=EvidenceField.RESPONSE.value if located else None,
        lines=located,
    )


def _reviewed(
    facts: _Facts, tone: FactTone, precedent: Precedent | None, state: VulnState
) -> None:
    count = precedent.count(state) if precedent else 0
    if not precedent or not count:
        return
    verb = "confirmed" if state is VulnState.CONFIRMED else "marked false positive"
    facts.add(tone, f"Same check {verb} on {counted(count, 'other location')}")


def _supporting(
    facts: _Facts,
    v: VulnerabilityRead,
    software: SoftwareCve | None,
    check: CheckDigest | None,
    precedent: Precedent | None,
) -> None:
    if v.evidence == Evidence.PROVEN.value:
        label, when = callback.heard(v)
        facts.add(FactTone.FOR, label, detail=when)
    _matcher(facts, v, check)
    if v.extracted_results:
        facts.add(
            FactTone.FOR,
            f"{counted(len(v.extracted_results), 'value')} extracted",
            detail=None
            if hides_extracted(v)
            else mask_secrets(", ".join(v.extracted_results[:3])),
            field=EvidenceField.RESPONSE.value if v.response else None,
            lines=lines_with(v.response, v.extracted_results),
        )
    if v.corroborated_by:
        facts.add(
            FactTone.FOR,
            f"Cross-checked by {counted(len(v.corroborated_by), 'check')}",
            detail=", ".join(c.template_name for c in v.corroborated_by[:3]),
        )
    if v.replays:
        facts.add(
            FactTone.FOR, f"Reproduced on {counted(v.replays, 'equivalent web asset')}"
        )
    if software is not None:
        facts.add(
            FactTone.FOR,
            f"{software.product} {software.version} in the affected range",
            detail=f"Fixed in {software.fixed_in}" if software.fixed_in else None,
        )
    if v.state == VulnState.CONFIRMED.value:
        facts.add(
            FactTone.FOR, "Confirmed in triage", detail=mask_secrets(v.reason or "")
        )
    _reviewed(facts, FactTone.FOR, precedent, VulnState.CONFIRMED)


def _opposing(
    facts: _Facts,
    v: VulnerabilityRead,
    check: CheckDigest | None,
    precedent: Precedent | None,
) -> None:
    asset = v.asset
    if asset and asset.waf:
        facts.add(FactTone.AGAINST, f"{asset.waf} in front")
    if asset and asset.status_code in BLOCKED_STATUSES:
        facts.add(FactTone.AGAINST, f"Web asset answers {asset.status_code}")
    if v.state == VulnState.FALSE_POSITIVE.value:
        facts.add(
            FactTone.AGAINST,
            "Marked false positive in triage",
            detail=mask_secrets(v.reason or ""),
        )
    _reviewed(facts, FactTone.AGAINST, precedent, VulnState.FALSE_POSITIVE)
    if check and check.status_only:
        facts.add(
            FactTone.AGAINST, "Check matches on status alone", detail=check.summary()
        )


def assess(
    v: VulnerabilityRead,
    *,
    software: SoftwareCve | None = None,
    check: CheckDigest | None = None,
    precedent: Precedent | None = None,
) -> tuple[str, list[Fact]]:
    facts = _Facts()
    _supporting(facts, v, software, check, precedent)
    _opposing(facts, v, check, precedent)
    if not v.response:
        facts.add(FactTone.UNKNOWN, "Response not stored")
    if not v.interaction and v.evidence != Evidence.PROVEN.value and OAST_TAG in v.tags:
        facts.add(FactTone.UNKNOWN, "No callback recorded")
    return _verdict(v, facts.rows), facts.rows


def _verdict(v: VulnerabilityRead, facts: list[Fact]) -> str:
    if v.state == VulnState.FALSE_POSITIVE.value:
        return Verdict.FALSE_POSITIVE.value
    if v.evidence == Evidence.PROVEN.value:
        return Verdict.PROVEN.value
    tones = {f.tone for f in facts}
    if FactTone.AGAINST.value in tones:
        return Verdict.UNCERTAIN.value
    if tones & EVIDENCE_TONES:
        return Verdict.LIKELY.value
    return Verdict.INSUFFICIENT.value
