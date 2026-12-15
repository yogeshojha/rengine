"""The CVE Program's records: affected versions for the CVEs NVD has not analysed."""

from __future__ import annotations

import csv
import json
import re
import shutil
import tempfile
import zipfile
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from sqlalchemy import text

from shared.definitions.software import (
    PRODUCT_PAIRS,
    UNVENDORED_PRODUCTS,
    canonical_pair,
    record_name,
    record_pair,
)
from shared.definitions.threat_intel import CVE_LIST_RELEASES
from shared.http import download, fetch
from shared.logging import get_logger
from shared.models.software import CveRecord, CveRecordRange
from shared.services.nvd_corpus import (
    MAX_DESCRIPTION,
    as_datetime,
    copy_csv,
    cvss_severity,
)
from shared.utils.software import version_key, version_kind
from shared.utils.text import strip_control

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

logger = get_logger(__name__)

FIRST_YEAR = 2024
RELEASES_PAGE = 100
LIST_TIMEOUT = 60.0
DOWNLOAD_TIMEOUT = 1800.0
MAX_LIST_BYTES = 8 * 1024 * 1024
MAX_BUNDLE_BYTES = 1500 * 1024 * 1024
MAX_DELTA_BYTES = 200 * 1024 * 1024
UNMAPPED_REPORTED = 20
COLUMNS = (
    "cve",
    "vendor",
    "product",
    "version_kind",
    "exact_key",
    "start_key",
    "start_incl",
    "end_key",
    "end_incl",
    "conditional",
)
RECORD_COLUMNS = (
    "cve",
    "severity",
    "cvss_score",
    "cvss_vector",
    "description",
    "published_at",
)
_METRIC_KEYS = ("cvssV4_0", "cvssV3_1", "cvssV3_0", "cvssV2_0")

_TAG = re.compile(r"^cve_(\d{4}-\d{2}-\d{2})_\d{4}Z$")
_BUNDLE = re.compile(r"^\d{4}-\d{2}-\d{2}_all_CVEs_at_midnight\.zip\.zip$")
_DELTA = re.compile(r"^\d{4}-\d{2}-\d{2}_delta_CVEs_at_\d{4}Z\.zip$")
_MEMBER = re.compile(r"^(?:cves|deltaCves)/(?:(\d{4})/[^/]+/)?CVE-(\d{4})-\d+\.json$")
_PUBLISHED = "PUBLISHED"
_SKIPPED_TYPES = frozenset({"git", "original_commit_for_fix"})
_UNSTATED = frozenset(
    {"", "*", "-", "n/a", "unspecified", "unknown", "all", "all versions"}
)
_COMPARATOR = re.compile(r"^(<=|>=|==|=|<|>)\s*(\S+)$")
_LEADING_V = re.compile(r"^[vV](?=\d)")
_WILDCARD = re.compile(r"^(\d+(?:\.\d+)*)\.(?:\*|x)$")
_RPM_RELEASE = re.compile(r"-\d.*$")
_VERSION = re.compile(r"^\d[\w.+\-]*$")


# ---------- one record ----------


@dataclass(frozen=True)
class Interval:
    exact: str | None = None
    start: str | None = None
    start_incl: bool = False
    end: str | None = None
    end_incl: bool = False


@dataclass(frozen=True)
class Release:
    tag: str
    bundle: tuple[str, int] | None
    delta: tuple[str, int] | None

    @property
    def day(self) -> str:
        found = _TAG.match(self.tag)
        return found.group(1) if found else ""


def _cpe_pair(cpe: str) -> tuple[str, str] | None:
    parts = cpe.split(":")
    if cpe.startswith("cpe:2.3:") and len(parts) > 4:  # noqa: PLR2004
        return parts[3].lower(), parts[4].lower()
    if cpe.startswith("cpe:/") and len(parts) > 3:  # noqa: PLR2004
        return parts[2].lower(), parts[3].lower()
    return None


def block_pair(block: dict) -> tuple[str, str] | None:
    """The NVD pair one affected block names, by its CPE or by its publisher's names."""
    for cpe in block.get("cpes") or []:
        pair = _cpe_pair(str(cpe))
        filed = canonical_pair(*pair) if pair is not None else None
        if filed is not None:
            return filed
    return record_pair(str(block.get("vendor") or ""), str(block.get("product") or ""))


def _clean(raw: str, *, rpm: bool) -> str:
    value = _LEADING_V.sub("", raw.strip())
    return _RPM_RELEASE.sub("", value) if rpm else value


def _is_zero(version: str) -> bool:
    key = version_key(version)
    return key is not None and not key.strip("0.")


def _bump(prefix: str) -> str:
    head, _, last = prefix.rpartition(".")
    tail = str(int(last) + 1)
    return f"{head}.{tail}" if head else tail


def _spec(spec: str, *, rpm: bool) -> Interval | None:
    """A range written as comparators: '>= 1.0, < 2.0', '< 2.11.4', '= 1.2'."""
    exact = start = end = None
    start_incl = end_incl = False
    parts = [p.strip() for p in spec.split(",")]
    for part in parts:
        found = _COMPARATOR.match(part)
        if found is None:
            return None
        op, raw = found.group(1), _clean(found.group(2), rpm=rpm)
        if not _VERSION.match(raw):
            return None
        if op in ("=", "=="):
            exact = raw
        elif op in (">=", ">"):
            start, start_incl = raw, op == ">="
        else:
            end, end_incl = raw, op == "<="
    if exact is not None:
        return Interval(exact=exact) if len(parts) == 1 else None
    if start is None and end is None:
        return None
    return Interval(start=start, start_incl=start_incl, end=end, end_incl=end_incl)


def _bounded(
    version: str, upper: str, *, upper_incl: bool, rpm: bool
) -> Interval | None:
    """A start with lessThan or lessThanOrEqual."""
    end = _clean(upper, rpm=rpm)
    start = None if version in _UNSTATED or _is_zero(version) else version
    if start is not None and not _VERSION.match(start):
        return None
    wildcard = _WILDCARD.match(end)
    if wildcard:
        end, upper_incl = _bump(wildcard.group(1)), False
    if end == "*":
        return Interval(start=start, start_incl=True) if start else None
    if not _VERSION.match(end):
        return None
    return Interval(
        start=start, start_incl=start is not None, end=end, end_incl=upper_incl
    )


def _entry(entry: dict, *, rpm: bool) -> Interval | None:
    version = _clean(str(entry.get("version") or ""), rpm=rpm)
    upper = entry.get("lessThan")
    upper_incl = False
    if upper in (None, ""):
        upper = entry.get("lessThanOrEqual")
        upper_incl = upper not in (None, "")
    if upper not in (None, ""):
        return _bounded(version, str(upper), upper_incl=upper_incl, rpm=rpm)
    if version.lower() in _UNSTATED:
        return None
    if _COMPARATOR.match(version) or "," in version:
        return _spec(version, rpm=rpm)
    return Interval(exact=version) if _VERSION.match(version) else None


def _sort_key(interval: Interval) -> str:
    return version_key(interval.start or interval.exact or "") or ""


def complement(unaffected: list[Interval]) -> list[Interval]:
    """What stays affected below and between the releases a record lists as fixed."""
    out: list[Interval] = []
    floor: str | None = None
    floor_incl = False
    for span in sorted(unaffected, key=_sort_key):
        start = span.start or span.exact
        start_incl = span.start_incl or span.exact is not None
        end = span.end or span.exact
        end_incl = span.end_incl or span.exact is not None
        if start is not None and (
            floor is None or (version_key(start) or "") > (version_key(floor) or "")
        ):
            out.append(
                Interval(
                    start=floor,
                    start_incl=floor_incl,
                    end=start,
                    end_incl=not start_incl,
                )
            )
        if end is None:
            return out
        floor, floor_incl = end, not end_incl
    return out


def intervals(block: dict) -> list[Interval]:
    """The affected intervals one block states."""
    affected: list[Interval] = []
    unaffected: list[Interval] = []
    unreadable = False
    for entry in block.get("versions") or []:
        if not isinstance(entry, dict):
            continue
        kind = str(entry.get("versionType") or "").lower()
        if kind in _SKIPPED_TYPES or entry.get("changes"):
            continue
        status = str(entry.get("status") or "affected").lower()
        parsed = _entry(entry, rpm=kind == "rpm")
        if status == "affected" and parsed is not None:
            affected.append(parsed)
        elif status == "unaffected":
            if parsed is None:
                unreadable = True
            else:
                unaffected.append(parsed)
    if affected:
        return affected
    default = str(block.get("defaultStatus") or "").lower()
    if default == "affected" and unaffected and not unreadable:
        return complement(unaffected)
    return []


def _row(cve: str, pair: tuple[str, str], span: Interval) -> tuple[Any, ...] | None:
    values = [v for v in (span.exact, span.start, span.end) if v]
    keys = [version_key(v) for v in values]
    if not keys or not all(keys):
        return None
    kinds = {version_kind(k) for k in keys}
    if len(kinds) != 1:
        return None
    return (
        cve,
        pair[0][:200],
        pair[1][:200],
        kinds.pop(),
        version_key(span.exact) if span.exact else None,
        version_key(span.start) if span.start else None,
        span.start_incl,
        version_key(span.end) if span.end else None,
        span.end_incl,
        False,
    )


def record_cve(record: dict) -> str:
    return str((record.get("cveMetadata") or {}).get("cveId") or "")[:30]


def record_rows(record: dict) -> list[tuple[Any, ...]]:
    """The version ranges one record states, for the products the match knows."""
    meta = record.get("cveMetadata") or {}
    cve = record_cve(record)
    if not cve or meta.get("state") != _PUBLISHED:
        return []
    cna = (record.get("containers") or {}).get("cna") or {}
    rows: list[tuple[Any, ...]] = []
    seen: set[tuple[Any, ...]] = set()
    for block in cna.get("affected") or []:
        if not isinstance(block, dict):
            continue
        pair = block_pair(block)
        if pair is None:
            continue
        for span in intervals(block):
            row = _row(cve, pair, span)
            if row is not None and row not in seen:
                seen.add(row)
                rows.append(row)
    return rows


def _metric(container: dict) -> tuple[float | None, str | None, str | None]:
    entries = [m for m in container.get("metrics") or [] if isinstance(m, dict)]
    for key in _METRIC_KEYS:
        for entry in entries:
            data = entry.get(key)
            if not isinstance(data, dict):
                continue
            try:
                score = float(data["baseScore"])
            except (KeyError, TypeError, ValueError):
                continue
            severity = cvss_severity(
                data.get("baseSeverity"), score, v2=key == "cvssV2_0"
            )
            vector = str(data.get("vectorString") or "")[:200] or None
            return score, severity, vector
    return None, None, None


def _description(cna: dict) -> str | None:
    for entry in cna.get("descriptions") or []:
        if isinstance(entry, dict) and str(entry.get("lang") or "").startswith("en"):
            return (
                strip_control(str(entry.get("value") or ""))[:MAX_DESCRIPTION] or None
            )
    return None


def _csv_row(row: tuple[Any, ...]) -> list[Any]:
    return [
        value.isoformat()
        if isinstance(value, datetime)
        else ("" if value is None else value)
        for value in row
    ]


def _published(raw: Any) -> datetime | None:
    stamp = as_datetime(str(raw)) if raw else None
    return datetime.fromisoformat(stamp) if stamp else None


def record_facts(record: dict) -> tuple[Any, ...]:
    """The CVE's score, severity, description and publication date as the record states them."""
    containers = record.get("containers") or {}
    cna = containers.get("cna") or {}
    score, severity, vector = _metric(cna)
    for adp in containers.get("adp") or []:
        if score is not None:
            break
        if isinstance(adp, dict):
            score, severity, vector = _metric(adp)
    published = _published((record.get("cveMetadata") or {}).get("datePublished"))
    return record_cve(record), severity, score, vector, _description(cna), published


# ---------- the releases ----------


def releases() -> list[Release]:
    """The newest releases, each with its daily bundle and hourly delta."""
    raw = fetch(
        f"{CVE_LIST_RELEASES}?per_page={RELEASES_PAGE}",
        timeout=LIST_TIMEOUT,
        max_bytes=MAX_LIST_BYTES,
    )
    out: list[Release] = []
    for item in json.loads(raw):
        tag = str(item.get("tag_name") or "")
        if not _TAG.match(tag):
            continue
        bundle = delta = None
        for asset in item.get("assets") or []:
            name = str(asset.get("name") or "")
            url = str(asset.get("browser_download_url") or "")
            size = int(asset.get("size") or 0)
            if url and _BUNDLE.match(name):
                bundle = (url, size)
            elif url and _DELTA.match(name):
                delta = (url, size)
        out.append(Release(tag, bundle, delta))
    return sorted(out, key=lambda r: r.tag, reverse=True)


def deltas_since(listed: list[Release], current: str | None) -> list[Release] | None:
    """The hourly deltas after the stored release, oldest first; None when the chain is broken."""
    if not current or all(r.tag != current for r in listed):
        return None
    newer = sorted((r for r in listed if r.tag > current), key=lambda r: r.tag)
    if any(r.delta is None for r in newer):
        return None
    return newer


def _member_year(name: str) -> int | None:
    found = _MEMBER.match(name)
    if found is None:
        return None
    return int(found.group(1) or found.group(2))


def _records(path: Path):
    with zipfile.ZipFile(path) as archive:
        for name in archive.namelist():
            year = _member_year(name)
            if year is None or year < FIRST_YEAR:
                continue
            try:
                record = json.loads(archive.read(name))
            except ValueError:
                continue
            if isinstance(record, dict):
                yield record


# ---------- the table ----------


def ready(session: Session) -> bool:
    return bool(
        session.execute(text("SELECT 1 FROM cve_record_ranges LIMIT 1")).scalar()
    )


def count(session: Session) -> int:
    return int(
        session.execute(text("SELECT count(*) FROM cve_record_ranges")).scalar() or 0
    )


def analysed_cves(session: Session) -> set[str]:
    """CVEs NVD files under a product the match knows."""
    rows = session.execute(
        text(
            "SELECT DISTINCT cve FROM nvd_cpe_matches "
            "WHERE (vendor, product) IN (SELECT * FROM unnest(CAST(:vendors AS text[]), "
            "CAST(:products AS text[]))) OR product = ANY(CAST(:bare AS text[]))"
        ),
        {
            "vendors": [v for v, _ in PRODUCT_PAIRS],
            "products": [p for _, p in PRODUCT_PAIRS],
            "bare": list(UNVENDORED_PRODUCTS),
        },
    )
    return {row[0] for row in rows}


def note_unmapped(record: dict, analysed: set[str], unmapped: Counter) -> None:
    """Count the publisher's names the map does not hold, for a CVE NVD files under a known product."""
    if record_cve(record) not in analysed:
        return
    cna = (record.get("containers") or {}).get("cna") or {}
    for block in cna.get("affected") or []:
        if not isinstance(block, dict) or block_pair(block) is not None:
            continue
        vendor = record_name(str(block.get("vendor") or ""))
        product = record_name(str(block.get("product") or ""))
        package = record_name(str(block.get("packageName") or ""))
        if package and package != product:
            continue
        if product and product not in _UNSTATED and vendor not in _UNSTATED:
            unmapped[f"{vendor}|{product}"] += 1


def _load_bundle(
    session: Session, tag: str, url: str, workdir: Path, analysed: set[str]
) -> int:
    outer = workdir / "bundle.zip"
    downloaded = download(
        url, outer, timeout=DOWNLOAD_TIMEOUT, max_bytes=MAX_BUNDLE_BYTES
    )
    inner = workdir / "cves.zip"
    with zipfile.ZipFile(outer) as archive:
        member = next((n for n in archive.namelist() if n.endswith(".zip")), None)
        if member is None:
            msg = "the CVE list bundle holds no cves.zip"
            raise RuntimeError(msg)
        with archive.open(member) as src, inner.open("wb") as dst:
            shutil.copyfileobj(src, dst, 1 << 20)
    outer.unlink()
    rows_path = workdir / "ranges.csv"
    facts_path = workdir / "records.csv"
    unmapped: Counter = Counter()
    records = ranges = 0
    with (
        rows_path.open("w", encoding="utf-8", newline="") as rows_file,
        facts_path.open("w", encoding="utf-8", newline="") as facts_file,
    ):
        writer = csv.writer(rows_file)
        facts = csv.writer(facts_file)
        for record in _records(inner):
            records += 1
            rows = record_rows(record)
            for row in rows:
                writer.writerow(["" if value is None else value for value in row])
                ranges += 1
            if rows:
                facts.writerow(_csv_row(record_facts(record)))
            note_unmapped(record, analysed, unmapped)
    inner.unlink()
    session.execute(text("TRUNCATE TABLE cve_record_ranges"))
    session.execute(text("TRUNCATE TABLE cve_records"))
    copy_csv(session, "cve_record_ranges", ", ".join(COLUMNS), rows_path)
    copy_csv(session, "cve_records", ", ".join(RECORD_COLUMNS), facts_path)
    logger.info("cve list loaded", release=tag, records=records, ranges=ranges)
    if unmapped:
        logger.warning(
            "cve list names unmapped", names=unmapped.most_common(UNMAPPED_REPORTED)
        )
    return downloaded


def apply_records(session: Session, records: dict[str, dict]) -> int:
    """Replace the rows of each CVE with what its record states now."""
    if not records:
        return 0
    cves = {"cves": list(records)}
    session.execute(
        text("DELETE FROM cve_record_ranges WHERE cve = ANY(CAST(:cves AS text[]))"),
        cves,
    )
    session.execute(
        text("DELETE FROM cve_records WHERE cve = ANY(CAST(:cves AS text[]))"), cves
    )
    rows: list[dict] = []
    facts: list[dict] = []
    for record in records.values():
        stated = record_rows(record)
        rows.extend(dict(zip(COLUMNS, row, strict=True)) for row in stated)
        if stated:
            facts.append(dict(zip(RECORD_COLUMNS, record_facts(record), strict=True)))
    if rows:
        session.execute(CveRecordRange.__table__.insert(), rows)
        session.execute(CveRecord.__table__.insert(), facts)
    return len(rows)


def _apply_delta(session: Session, tag: str, url: str, workdir: Path) -> int:
    path = workdir / f"{tag}.zip"
    downloaded = download(
        url, path, timeout=DOWNLOAD_TIMEOUT, max_bytes=MAX_DELTA_BYTES
    )
    changed = {record_cve(r): r for r in _records(path)}
    changed.pop("", None)
    path.unlink()
    ranges = apply_records(session, changed)
    logger.info(
        "cve list delta applied",
        release=tag,
        records=len(changed),
        ranges=ranges,
    )
    return downloaded


def load(
    session: Session, current_version: str | None = None
) -> tuple[int, str | None, int]:
    """Bring the table to the newest release: the hourly deltas since the stored one, else the daily bundle."""
    listed = releases()
    if not listed:
        msg = "no CVE list release is listed"
        raise RuntimeError(msg)
    newest = listed[0]
    held = ready(session)
    if held and current_version == newest.tag:
        logger.info("cve list unchanged", release=newest.tag)
        return count(session), newest.tag, 0
    workdir = Path(tempfile.mkdtemp(prefix="cve_list_"))
    downloaded = 0
    try:
        deltas = deltas_since(listed, current_version) if held else None
        version = current_version
        if deltas is None:
            bundled = next((r for r in listed if r.bundle), None)
            if bundled is None:
                msg = "no CVE list bundle is listed"
                raise RuntimeError(msg)
            downloaded += _load_bundle(
                session, bundled.tag, bundled.bundle[0], workdir, analysed_cves(session)
            )
            version = bundled.tag
            deltas = sorted(
                (r for r in listed if r.delta and r.day == bundled.day),
                key=lambda r: r.tag,
            )
        for release in deltas:
            if release.delta is None:
                continue
            downloaded += _apply_delta(session, release.tag, release.delta[0], workdir)
            version = release.tag
        return count(session), version, downloaded
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
