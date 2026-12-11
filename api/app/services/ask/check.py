"""A check's own request and matchers, reduced to what decides a match."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import yaml
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.vuln_template import _read
from shared.definitions.ask import (
    CHECK_CHARS,
    MAX_MATCHER_WORDS,
    MAX_PAGE_VALUE,
    MIN_MATCHER_WORD,
)
from shared.definitions.vulnerabilities import TemplateOrigin
from shared.models.vuln_template import VulnTemplate
from shared.services.vuln_templates import custom_root, official_root
from shared.utils.text import counted

PROTOCOLS = (
    "http",
    "requests",
    "dns",
    "tcp",
    "network",
    "ssl",
    "headless",
    "javascript",
    "code",
    "file",
    "websocket",
    "whois",
)
STEP_KEYS = (
    "name",
    "method",
    "path",
    "raw",
    "host",
    "address",
    "inputs",
    "type",
    "class",
    "attack",
    "redirects",
    "req-condition",
    "stop-at-first-match",
    "matchers-condition",
    "matchers",
    "extractors",
)
MATCHER_KEYS = (
    "type",
    "part",
    "name",
    "condition",
    "negative",
    "internal",
    "case-insensitive",
    "words",
    "regex",
    "status",
    "dsl",
    "binary",
    "size",
    "xpath",
)
EXTRACTOR_KEYS = (
    "type",
    "name",
    "part",
    "group",
    "internal",
    "regex",
    "kval",
    "json",
    "xpath",
    "dsl",
)
MAX_LIST = 12
MAX_SOURCE_BYTES = 200_000
STATUS = "status"
WORD = "word"
DEFAULT_CONDITION = "or"
TEMPLATED = "{{"


@dataclass(frozen=True)
class Matcher:
    kind: str
    part: str
    values: tuple[str, ...]
    negative: bool = False
    name: str | None = None


@dataclass(frozen=True)
class CheckDigest:
    text: str
    matchers: tuple[Matcher, ...] = ()
    condition: str = DEFAULT_CONDITION

    def _named(self, name: str | None) -> tuple[Matcher, ...]:
        named = tuple(m for m in self.matchers if name and m.name == name)
        return named or self.matchers

    @property
    def status_only(self) -> bool:
        return bool(self.matchers) and all(m.kind == STATUS for m in self.matchers)

    def words(self, name: str | None = None) -> list[str]:
        """Literal strings the matched matcher looks for."""
        found: list[str] = []
        for m in self._named(name):
            if m.kind != WORD or m.negative:
                continue
            for value in m.values:
                if len(value) >= MIN_MATCHER_WORD and TEMPLATED not in value:
                    found.append(value)
        return list(dict.fromkeys(found))[:MAX_MATCHER_WORDS]

    def summary(self, name: str | None = None) -> str:
        parts = [_phrase(m) for m in self._named(name)]
        return f" {self.condition} ".join(dict.fromkeys(parts))


def _phrase(m: Matcher) -> str:
    if m.kind == STATUS:
        return f"status {'not ' if m.negative else ''}{', '.join(m.values)}"
    if m.kind == WORD:
        words = f"{counted(len(m.values), 'word')} in {m.part}"
        return f"none of {words}" if m.negative else words
    return f"no {m.kind} match in {m.part}" if m.negative else f"{m.kind} in {m.part}"


def _clip(value: Any) -> Any:
    if isinstance(value, str):
        return value[:MAX_PAGE_VALUE]
    if isinstance(value, list):
        return [_clip(v) for v in value[:MAX_LIST]]
    if isinstance(value, dict):
        return {str(k): _clip(v) for k, v in list(value.items())[:MAX_LIST]}
    return value


def _picked(row: Any, keys: tuple[str, ...]) -> dict:
    if not isinstance(row, dict):
        return {}
    return {k: _clip(row[k]) for k in keys if k in row}


def _step(step: Any) -> dict:
    out = _picked(step, STEP_KEYS)
    if isinstance(step, dict):
        for key, keys in (("matchers", MATCHER_KEYS), ("extractors", EXTRACTOR_KEYS)):
            rows = step.get(key)
            if isinstance(rows, list):
                out[key] = [_picked(r, keys) for r in rows[:MAX_LIST]]
        if isinstance(step.get("payloads"), dict):
            out["payloads"] = sorted(map(str, step["payloads"]))[:MAX_LIST]
    return out


def _matcher(row: dict) -> Matcher | None:
    kind = str(row.get("type") or "")
    if not kind:
        return None
    raw = row.get("words") if kind == WORD else row.get(kind)
    values = raw if isinstance(raw, list) else [] if raw is None else [raw]
    return Matcher(
        kind=kind,
        part=str(row.get("part") or "body"),
        values=tuple(str(v) for v in values),
        negative=bool(row.get("negative")),
        name=str(row["name"]) if row.get("name") else None,
    )


def digest(source: str | None) -> CheckDigest | None:
    if not source or not source.strip():
        return None
    try:
        doc = yaml.safe_load(source[:MAX_SOURCE_BYTES])
    except yaml.YAMLError:
        return None
    if not isinstance(doc, dict):
        return None
    reduced: dict[str, Any] = {}
    matchers: list[Matcher] = []
    condition = DEFAULT_CONDITION
    for protocol in PROTOCOLS:
        steps = doc.get(protocol)
        if not isinstance(steps, list):
            continue
        reduced[protocol] = [_step(s) for s in steps[:MAX_LIST]]
        for step in steps:
            rows = step.get("matchers") if isinstance(step, dict) else None
            if not isinstance(rows, list):
                continue
            if not matchers:
                condition = str(step.get("matchers-condition") or DEFAULT_CONDITION)
            matchers.extend(
                m for m in (_matcher(r) for r in rows if isinstance(r, dict)) if m
            )
    if not reduced:
        return None
    if "flow" in doc:
        reduced["flow"] = _clip(str(doc["flow"]))
    text = yaml.safe_dump(reduced, sort_keys=False, width=110, allow_unicode=True)
    cut = len(text) > CHECK_CHARS
    return CheckDigest(
        text=text[:CHECK_CHARS] + ("\n[truncated]" if cut else ""),
        matchers=tuple(matchers),
        condition=condition,
    )


async def load(session: AsyncSession, template_id: str | None) -> CheckDigest | None:
    """The stored source of the check a finding names, digested."""
    if not template_id:
        return None
    row = (
        await session.execute(
            select(VulnTemplate.origin, VulnTemplate.path, VulnTemplate.raw)
            .where(VulnTemplate.template_id == template_id)
            .order_by(VulnTemplate.enabled.desc(), VulnTemplate.updated_at.desc())
            .limit(1)
        )
    ).first()
    if row is None:
        return None
    origin, path, raw = row
    if raw is None:
        custom = origin == TemplateOrigin.CUSTOM.value
        raw = _read(custom_root() if custom else official_root(), path)
    return digest(raw)
