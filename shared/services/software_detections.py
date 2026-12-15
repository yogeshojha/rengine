"""Versions the fingerprint checks read, written onto the web asset's software."""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from sqlalchemy import text

from shared.definitions.software import (
    MAX_CHECK_ID,
    MAX_COMPONENTS_PER_ASSET,
    MAX_NAME,
    MAX_VERSION,
    PRODUCTS_BY_KEY,
    VersionSource,
    product_for_pair,
)
from shared.utils.software import (
    clean_version,
    components_of,
    normalize_product,
    parse_tech,
    stated_pair,
)

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from shared.services.vuln_inventory import AssetIndex

_VERSION = re.compile(
    r"^v?(\d+(?:\.\d+)+[a-z]?\d*)(?:[-+~ ]([\w.+~-]*)|\.([a-z][\w.+~-]*))?$", re.I
)
_WORDS = re.compile(r"[a-z]+")
_DASH = "\u2013"
_NAME_NOISE = re.compile(
    rf"\s*(?:[-{_DASH}:]\s*)?\b(?:version(?:\s+information)?\s+)?"
    r"(?:detect(?:ion|ed)?|end-of-life|version(?:\s+information)?|login\s+panel|page)\s*$",
    re.I,
)
_VERSION_EXTRACTOR = "version"
_DEFAULT_PORTS = {"https": 443, "http": 80}
# the word a package release carries, and the distribution it names
_PACKAGE_WORDS: tuple[tuple[str, str], ...] = (
    ("ubuntu", "ubuntu"),
    ("debian", "debian"),
    ("deb", "debian"),
    ("el", "rhel"),
    ("rhel", "rhel"),
    ("centos", "centos"),
    ("fc", "fedora"),
    ("fedora", "fedora"),
    ("suse", "suse"),
    ("alpine", "alpine"),
    ("amzn", "amazon"),
    ("amazon", "amazon"),
    ("rocky", "rocky"),
    ("alma", "almalinux"),
)

_ASSETS = """
SELECT id, tech, webserver, software
  FROM http_assets
 WHERE id = ANY(CAST(:ids AS uuid[]))
"""

_WRITE = """
UPDATE http_assets SET software = v.software
  FROM (SELECT unnest(CAST(:ids AS uuid[])) AS id,
               unnest(CAST(:software AS json[])) AS software) v
 WHERE http_assets.id = v.id
"""


@dataclass(frozen=True)
class Reading:
    version: str
    distro: str | None = None


@dataclass
class Recorded:
    """What a batch of detections became."""

    written: int = 0
    assets: int = 0
    unread: int = 0
    ambiguous: int = 0
    unnamed: int = 0
    unplaced: int = 0
    shadowed: int = 0


def read_version(value: object) -> Reading | None:
    """The release one extracted value states, split from its package suffix."""
    stated = str(value or "").strip().strip("\"'")
    match = _VERSION.match(stated)
    if match is None:
        return None
    head, tail = match.group(1), match.group(2) or match.group(3)
    if tail:
        distro = _package_distro(tail)
        if distro is not None:
            return Reading(head[:MAX_VERSION], distro)
    version = clean_version(stated) or head
    return Reading(version[:MAX_VERSION])


def _package_distro(tail: str) -> str | None:
    words = set(_WORDS.findall(tail.lower()))
    for word, distro in _PACKAGE_WORDS:
        if word in words:
            return distro
    return None


def fold_readings(readings: Iterable[Reading]) -> Reading | None:
    """One release from several readings; None when they disagree."""
    distinct = {reading.version: reading for reading in readings}
    versions = sorted(distinct, key=len, reverse=True)
    kept = [
        version
        for version in versions
        if not any(other.startswith(f"{version}.") for other in versions)
    ]
    return distinct[kept[0]] if len(kept) == 1 else None


def display_name(template_name: str) -> str:
    """The product a check's title names."""
    name = template_name.strip()
    for _ in range(2):
        name = _NAME_NOISE.sub("", name).strip(f" -{_DASH}:")
    return (name or template_name.strip())[:MAX_NAME]


def identity(entry: dict) -> tuple[str | None, str]:
    """The pair a software entry stands for, as the match files it."""
    vendor = str(entry.get("vendor") or "").lower()
    product = str(entry.get("product") or "").lower()
    if vendor and product:
        spec = product_for_pair(vendor, product)
        return (spec.vendor, spec.product) if spec else (vendor, product)
    name = normalize_product(str(entry.get("name") or ""))
    spec = PRODUCTS_BY_KEY.get(name)
    return (spec.vendor, spec.product) if spec else (None, name)


def merge_entry(existing: list[dict], entry: dict) -> list[dict] | None:
    """The list with one detection folded in; None when it adds nothing."""
    pair = identity(entry)
    version = entry["version"]
    out: list[dict] = []
    placed = False
    for old in existing:
        if identity(old) == pair:
            seen = str(old.get("version") or "")
            if seen == version or seen.startswith(f"{version}."):
                return None
            if version.startswith(f"{seen}."):
                if not placed:
                    out.append(entry)
                    placed = True
                continue
        out.append(old)
    if not placed:
        if len(out) >= MAX_COMPONENTS_PER_ASSET:
            return None
        out.append(entry)
    return out


def _unshadowed(entries: list[dict], tech: list, out: Recorded) -> list[dict]:
    """The detections left once a product httpx also saw claims the same version string."""
    claimed = {
        entry["version"]
        for entry in entries
        if _asset_name(tech, identity(entry)) is not None
    }
    kept = []
    for entry in entries:
        if entry["version"] in claimed and _asset_name(tech, identity(entry)) is None:
            out.shadowed += 1
            continue
        kept.append(entry)
    return kept


def _asset_name(tech: Iterable[str], pair: tuple[str | None, str]) -> str | None:
    """The name httpx gave the same product on this asset."""
    for item in tech:
        name, _version = parse_tech(str(item))
        spec = PRODUCTS_BY_KEY.get(normalize_product(name))
        if spec is not None and (spec.vendor, spec.product) == pair:
            return name[:MAX_NAME]
    return None


def _asset_of(finding, index: AssetIndex) -> uuid.UUID | None:
    host = (finding.host or "").lower()
    if not host:
        return None
    scheme = finding.scheme or urlsplit(finding.url or finding.matched_at or "").scheme
    port = finding.port or _DEFAULT_PORTS.get(scheme.lower())
    if port is None:
        return None
    return index.assets_by_host_port.get((host, int(port)))


def _reading_of(group: list, out: Recorded) -> Reading | None:
    named = [
        f for f in group if _VERSION_EXTRACTOR in str(f.extractor_name or "").lower()
    ]
    readings = [
        reading
        for f in (named or group)
        for value in f.extracted_results or []
        if (reading := read_version(value)) is not None
    ]
    if not readings:
        out.unread += 1
        return None
    folded = fold_readings(readings)
    if folded is None:
        out.ambiguous += 1
    return folded


def entries_of(
    findings: Iterable, index: AssetIndex, out: Recorded
) -> dict[uuid.UUID, list[dict]]:
    """The software entries a batch of detections states, per web asset."""
    groups: dict[tuple[str, str, int | None], list] = {}
    for finding in findings:
        key = (finding.template_id, (finding.host or "").lower(), finding.port)
        groups.setdefault(key, []).append(finding)
    entries: dict[uuid.UUID, list[dict]] = {}
    for group in groups.values():
        first = group[0]
        asset_id = _asset_of(first, index)
        if asset_id is None:
            out.unplaced += 1
            continue
        pair = stated_pair(first.cpe, first.extra)
        if pair is None:
            out.unnamed += 1
            continue
        reading = _reading_of(group, out)
        if reading is None:
            continue
        entry = {
            "name": display_name(first.template_name or first.template_id),
            "version": reading.version,
            "source": VersionSource.CHECK.value,
            "vendor": pair[0],
            "product": pair[1],
            "check": first.template_id[:MAX_CHECK_ID],
        }
        if reading.distro:
            entry["distro"] = reading.distro
        entries.setdefault(asset_id, []).append(entry)
    return entries


def record(
    session: Session, *, scan_id: uuid.UUID, findings: list, index: AssetIndex
) -> Recorded:
    """Fold a batch of detections into the software of the web assets they ran against."""
    del scan_id
    out = Recorded()
    entries = entries_of(findings, index, out)
    if not entries:
        return out
    ids: list[str] = []
    payload: list[str] = []
    rows = session.execute(text(_ASSETS), {"ids": [str(i) for i in entries]})
    for row in rows:
        software = (
            list(row.software)
            if row.software is not None
            else components_of(list(row.tech or []), row.webserver)
        )
        changed = row.software is None
        for stated in _unshadowed(entries[row.id], list(row.tech or []), out):
            name = _asset_name(row.tech or [], identity(stated))
            merged = merge_entry(software, {**stated, "name": name} if name else stated)
            if merged is None:
                continue
            software = merged
            changed = True
            out.written += 1
        if changed:
            ids.append(str(row.id))
            payload.append(json.dumps(software))
    if ids:
        session.execute(text(_WRITE), {"ids": ids, "software": payload})
        session.commit()
        out.assets = len(ids)
    return out


__all__ = [
    "Reading",
    "Recorded",
    "display_name",
    "entries_of",
    "fold_readings",
    "identity",
    "merge_entry",
    "read_version",
    "record",
]
