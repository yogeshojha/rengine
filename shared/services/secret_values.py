"""Stored text with the secret values a scan read from it replaced by the mask."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import literal, select, union

from shared.definitions.secrets import MAX_SIGHTINGS_PER_SECRET
from shared.models.secret import Secret, SecretSighting
from shared.services.issue_tracking.body import mask_secrets
from shared.services.scan_resolve import MASK
from shared.services.tool_output import hides_values
from shared.utils.text import strip_control

# the opening characters that place a value cut short by its context window
VALUE_PROBE = 16
# the key of the values seen on more hosts than the sightings record
EVERY_HOST = ""

# the stored proof a scanner captured on a finding
FINDING_TEXT = ("curl_command", "request", "response")


def withheld_text(text: str | None, values: Iterable[str] = ()) -> str | None:
    """The text with each value, and every other secret it holds, replaced by MASK."""
    if not text:
        return text
    for value in values:
        needle = strip_control(value.replace("\r", ""))
        if not needle:
            continue
        probe = re.compile(re.escape(needle[:VALUE_PROBE]), re.IGNORECASE)
        found = probe.search(text)
        while found is not None:
            start = found.start()
            text = f"{text[:start]}{MASK}{text[start + len(needle) :]}"
            found = probe.search(text, start + len(MASK))
    return mask_secrets(text)


def on_hosts(scans: Callable[[Any], Any], hosts: Iterable[str]):
    """(host, value) for every secret the scans read on the hosts, and every widespread one."""
    wanted = sorted({h for h in hosts if h})
    sighted = (
        select(SecretSighting.host.label("host"), Secret.value.label("value"))
        .join(Secret, Secret.id == SecretSighting.secret_id)
        .where(scans(SecretSighting.scan_id), SecretSighting.host.in_(wanted))
    )
    first = select(Secret.host.label("host"), Secret.value.label("value")).where(
        scans(Secret.scan_id), Secret.host.in_(wanted)
    )
    widespread = select(
        literal(EVERY_HOST).label("host"), Secret.value.label("value")
    ).where(scans(Secret.scan_id), Secret.sightings > MAX_SIGHTINGS_PER_SECRET)
    return union(sighted, first, widespread)


def finding_host(host: str | None, url: str | None) -> str:
    """The host the miner filed a finding's response under."""
    if host:
        return host
    try:
        return urlsplit(url or "").hostname or ""
    except ValueError:
        return ""


def by_host(rows: Iterable[Any]) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for row in rows:
        found.setdefault(row.host, set()).add(row.value)
    return found


def values_for(found: Mapping[str, set[str]], host: str | None) -> list[str]:
    """The values to withhold from one host's text, longest first."""
    held = found.get(host or "", set()) | found.get(EVERY_HOST, set())
    return sorted(held, key=len, reverse=True)


def withheld_extracted(
    extracted: list[str], template_id: str, tags: Iterable[str], values: list[str]
) -> list[str]:
    """Extracted values, replaced outright when the check reads credentials."""
    if hides_values(template_id, tags):
        return [MASK for _ in extracted]
    return [withheld_text(v, values) or "" for v in extracted]


def withheld_leaves(value: Any, values: list[str]) -> Any:
    """Every string leaf of a payload through withheld_text."""
    if isinstance(value, str):
        return withheld_text(value, values)
    if isinstance(value, list):
        return [withheld_leaves(v, values) for v in value]
    if isinstance(value, dict):
        return {k: withheld_leaves(v, values) for k, v in value.items()}
    return value
