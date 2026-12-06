"""Turn [F1], [T2], [R12] and [R12-R18] references into numbered [[n]] citations."""

from __future__ import annotations

import re

from shared.definitions.ask import (
    CITATION,
    CITATION_LIST,
    MAX_CITED_RANGE,
    STRAY_CITATION,
    CitationKind,
    EvidenceField,
    TraceStatus,
)
from shared.models.ask import Citation, Fact, TraceStep


def resolve(
    text: str,
    facts: list[Fact],
    steps: list[TraceStep],
    *,
    response_lines: int = 0,
) -> tuple[str, list[Citation]]:
    done = [s for s in steps if s.status == TraceStatus.DONE.value]
    numbered: dict[str, int] = {}
    citations: list[Citation] = []

    def source(kind: str, index: int) -> Citation | None:
        if kind == "F" and 0 < index <= len(facts):
            f = facts[index - 1]
            return Citation(
                n=0,
                kind=CitationKind.FACT.value,
                label=f.label,
                detail=f.detail,
                field=f.field,
                lines=f.lines,
            )
        if kind == "T" and 0 < index <= len(done):
            s = done[index - 1]
            label = s.label if s.rows is None else f"{s.label} · {s.rows} rows"
            return Citation(
                n=0, kind=CitationKind.TOOL.value, label=label, pivot=s.pivot
            )
        if kind == "R" and 0 < index <= response_lines:
            return Citation(
                n=0,
                kind=CitationKind.LINE.value,
                label=f"Response line {index}",
                field=EvidenceField.RESPONSE.value,
                lines=[index],
            )
        return None

    def span(first: int, last: int) -> Citation | None:
        last = min(last, response_lines, first + MAX_CITED_RANGE - 1)
        if not 0 < first < last:
            return source("R", first)
        return Citation(
            n=0,
            kind=CitationKind.LINE.value,
            label=f"Response lines {first} to {last}",
            field=EvidenceField.RESPONSE.value,
            lines=list(range(first, last + 1)),
        )

    def mark(kind: str, index: int, last: int | None = None) -> str:
        key = f"{kind}{index}" if last is None else f"{kind}{index}-{last}"
        if key not in numbered:
            cite = source(kind, index) if last is None else span(index, last)
            if cite is None:
                return ""
            cite.n = len(citations) + 1
            numbered[key] = cite.n
            citations.append(cite)
        return f"[[{numbered[key]}]]"

    def replace(match: re.Match) -> str:
        space, kind, index = match.group(1), match.group(2), int(match.group(3))
        last = int(match.group(4)) if match.group(4) else None
        if last is None or kind == "R":
            marked = mark(kind, index, last)
        else:
            end = min(last, index + MAX_CITED_RANGE - 1)
            marked = "".join(mark(kind, i) for i in range(index, end + 1))
        return f"{space}{marked}" if marked else ""

    def split(match: re.Match) -> str:
        return "".join(f"[{part.strip()}]" for part in re.split(r"[,;]", match[1]))

    listed = CITATION_LIST.sub(split, text)
    marked = CITATION.sub(replace, listed)
    return STRAY_CITATION.sub("", marked).strip(), citations
