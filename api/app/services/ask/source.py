"""What one source adds to an Ask context: recorded values, written lines and facts."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from shared.definitions.ask import MAX_FACT_DETAIL, MAX_SOURCE_LINE, FactTone
from shared.models.ask import Fact
from shared.utils.text import clip_line, strip_control


@dataclass
class Source:
    part: str
    key: str
    recorded: Any = None
    label: str = ""
    written: list[str] = field(default_factory=list)
    facts: list[tuple[FactTone, str, str | None]] = field(default_factory=list)

    def fact(self, tone: FactTone, label: str, detail: str | None = None) -> None:
        self.facts.append((tone, label, detail))

    def write(self, name: str, value: Any, limit: int = MAX_SOURCE_LINE) -> None:
        text = " ".join(strip_control(str(value)).split()) if value else ""
        if text:
            self.written.append(f"{name}: {clip_line(text, limit)}")

    @property
    def empty(self) -> bool:
        return not (self.recorded or self.written or self.facts)


def day(when: datetime | date | None) -> str:
    """A date as the interface prints it."""
    return f"{when:%b} {when.day}, {when.year}" if when else ""


def extend(facts: list[Fact], sources: Sequence[Source]) -> list[Fact]:
    """Append each source's facts, numbered after the facts already there."""
    for source in sources:
        for tone, label, detail in source.facts:
            facts.append(
                Fact(
                    n=len(facts) + 1,
                    tone=tone.value,
                    label=label,
                    detail=clip_line(strip_control(detail), MAX_FACT_DETAIL)
                    if detail
                    else None,
                    field=None,
                    lines=[],
                )
            )
    return facts
