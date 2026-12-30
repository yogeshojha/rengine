"""The vulnerability check library: index the project templates, accept uploads, resolve a plan."""

from __future__ import annotations

import hashlib
import shutil
import tempfile
import zipfile
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import and_, cast, delete, exists, false, func, or_, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import array as pg_array
from sqlalchemy.orm import Session

from shared.definitions.datasets import DatasetKind
from shared.definitions.oast import needs_callback
from shared.definitions.scan_surface import SWEEP_REQUEST_CAP
from shared.definitions.vulnerabilities import (
    CUSTOM_ROOT,
    DAST_ROOT,
    EXCLUDED_TAGS,
    FORBIDDEN_TEMPLATE_KEYS,
    MAX_TEMPLATE_BYTES,
    OFFICIAL_ROOT,
    TEMPLATE_SET_BY_KEY,
    TEMPLATE_SETS,
    WEAK_MATCHER_PATHS,
    Protocol,
    Severity,
    TemplateOrigin,
    coerce_severity,
)
from shared.http import download
from shared.logging import get_logger
from shared.models.vuln_template import TemplateSelection, VulnTemplate
from shared.services import feed_ledger
from shared.services.locks import dataset, sync_lock
from shared.services.scan_surface.tiers import requests_of
from shared.utils.datetime import utc_now
from shared.utils.software import stated_pair
from shared.utils.text import strip_control
from shared.utils.yaml_safe import DocumentTooLargeError, load_document

logger = get_logger(__name__)

EXPOSURE_SET = "exposure"

ARCHIVE_URL = (
    "https://codeload.github.com/projectdiscovery/nuclei-templates/zip/refs/heads/main"
)
DOWNLOAD_TIMEOUT = 300
MAX_ARCHIVE_BYTES = 512 * 1024 * 1024
MAX_EXTRACTED_BYTES = 1024 * 1024 * 1024

_PROTOCOL_KEYS: tuple[tuple[str, str], ...] = (
    ("http", Protocol.HTTP.value),
    ("requests", Protocol.HTTP.value),
    ("network", Protocol.NETWORK.value),
    ("tcp", Protocol.NETWORK.value),
    ("dns", Protocol.DNS.value),
    ("ssl", Protocol.SSL.value),
    ("file", Protocol.FILE.value),
    ("headless", Protocol.HEADLESS.value),
    ("javascript", Protocol.JAVASCRIPT.value),
    ("websocket", Protocol.WEBSOCKET.value),
    ("whois", Protocol.WHOIS.value),
)

_SKIP_DIRS = frozenset({".github", ".git", "helpers", "profiles", "workflows"})
_PAYLOAD_DIR = "helpers"
_EXTRACT_SKIP_DIRS = _SKIP_DIRS - {_PAYLOAD_DIR}
_clean = strip_control


class TemplateError(ValueError):
    """An uploaded document is not a usable check."""


@dataclass
class ParsedTemplate:
    template_id: str
    name: str
    severity: str
    protocol: str
    description: str | None = None
    remediation: str | None = None
    tags: list[str] = field(default_factory=list)
    authors: list[str] = field(default_factory=list)
    references: list[str] = field(default_factory=list)
    cve_ids: list[str] = field(default_factory=list)
    cwe_ids: list[str] = field(default_factory=list)
    cvss_score: float | None = None
    requests: int = 0
    paths: list[str] = field(default_factory=list)
    simple: bool = False
    needs_oast: bool = False
    reads_version: bool = False


def _as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        parts = [_clean(p).strip() for p in value.replace("\n", ",").split(",")]
        return [p for p in parts if p]
    if isinstance(value, (list, tuple, set)):
        out: list[str] = []
        for item in value:
            out.extend(_as_list(item))
        return out
    return [_clean(str(value))]


def _as_text(value: Any) -> str | None:
    if value is None:
        return None
    text = _clean(str(value)).strip()
    return text or None


def _as_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _protocol_of(document: dict) -> str:
    # a headless block needs -headless
    if "headless" in document:
        return Protocol.HEADLESS.value
    for key, protocol in _PROTOCOL_KEYS:
        if key in document:
            return protocol
    return Protocol.OTHER.value


def _request_count(document: dict, info: dict) -> int:
    stated = (info.get("metadata") or {}).get("max-request")
    counted = _as_float(stated)
    if counted:
        return int(counted)
    for key, _protocol in _PROTOCOL_KEYS:
        block = document.get(key)
        if isinstance(block, list):
            return len(block)
    return 1


_REQUEST_KEYS = ("http", "requests")
_COMPLEX_KEYS = (
    "raw",
    "body",
    "headers",
    "payloads",
    "fuzzing",
    "attack",
    "req-condition",
    "unsafe",
    "name",
    "redirects",
    "max-redirects",
    "cookie-reuse",
    "host-redirects",
    "skip-variables-check",
    "iterate-all",
    "digest-username",
    "disable-cookie",
)
_BASE_URL = "{{BaseURL}}"


def _reads_version(document: dict, info: dict) -> bool:
    """Whether a check extracts a value and names the NVD pair it belongs to."""
    classification = info.get("classification")
    metadata = info.get("metadata")
    pair = stated_pair(
        (classification or {}).get("cpe") if isinstance(classification, dict) else None,
        metadata if isinstance(metadata, dict) else None,
    )
    if pair is None:
        return False
    for key in _REQUEST_KEYS:
        block = document.get(key)
        if isinstance(block, list):
            return any(isinstance(r, dict) and r.get("extractors") for r in block)
    return False


def _request_shape(document: dict) -> tuple[list[str], bool]:
    """The paths one http check requests, and whether nuclei can fold it into one GET."""
    block = None
    for key in _REQUEST_KEYS:
        if isinstance(document.get(key), list):
            block = document[key]
            break
    if block is None:
        return [], False
    paths: list[str] = []
    simple = len(block) == 1
    for request in block:
        if not isinstance(request, dict):
            return [], False
        listed = request.get("path")
        if isinstance(listed, str):
            listed = [listed]
        if not isinstance(listed, list):
            simple = False
            listed = []
        for path in listed:
            text = _clean(str(path)).strip()
            if text and text not in paths:
                paths.append(text)
        method = str(request.get("method") or "GET").upper()
        if method != "GET" or any(request.get(key) for key in _COMPLEX_KEYS):
            simple = False
    if not paths or any(not p.startswith(_BASE_URL) for p in paths):
        simple = False
    return paths[:40], simple


def parse_template(raw: str) -> ParsedTemplate:
    """Read one nuclei document into the library's row shape."""
    if len(raw.encode("utf-8", "ignore")) > MAX_TEMPLATE_BYTES:
        msg = "Document is larger than the template size limit."
        raise TemplateError(msg)
    try:
        document = load_document(raw)
    except DocumentTooLargeError as exc:
        raise TemplateError(str(exc)) from exc
    except yaml.YAMLError as exc:
        msg = f"Not valid YAML: {str(exc).splitlines()[0][:160]}"
        raise TemplateError(msg) from exc
    if not isinstance(document, dict):
        msg = "A template must be a YAML mapping."
        raise TemplateError(msg)

    forbidden = FORBIDDEN_TEMPLATE_KEYS & set(document)
    if forbidden:
        names = ", ".join(sorted(forbidden))
        msg = f"The {names} protocol is not accepted."
        raise TemplateError(msg)

    template_id = _as_text(document.get("id"))
    if not template_id:
        msg = "Missing the top-level id field."
        raise TemplateError(msg)

    info = document.get("info")
    if not isinstance(info, dict):
        msg = "Missing the info block."
        raise TemplateError(msg)
    name = _as_text(info.get("name"))
    if not name:
        msg = "Missing info.name."
        raise TemplateError(msg)

    protocol = _protocol_of(document)
    if protocol == Protocol.OTHER.value and "workflows" not in document:
        msg = "Declares no protocol block."
        raise TemplateError(msg)

    classification = info.get("classification")
    classification = classification if isinstance(classification, dict) else {}
    shape = _request_shape(document)
    return ParsedTemplate(
        template_id=template_id[:200],
        name=name[:500],
        severity=coerce_severity(_as_text(info.get("severity"))),
        protocol=protocol,
        description=_as_text(info.get("description")),
        remediation=_as_text(info.get("remediation")),
        tags=_as_list(info.get("tags"))[:60],
        authors=_as_list(info.get("author"))[:20],
        references=_as_list(info.get("reference"))[:40],
        cve_ids=[c.upper() for c in _as_list(classification.get("cve-id"))][:20],
        cwe_ids=[c.upper() for c in _as_list(classification.get("cwe-id"))][:20],
        cvss_score=_as_float(classification.get("cvss-score")),
        requests=_request_count(document, info),
        paths=shape[0],
        simple=shape[1],
        needs_oast=needs_callback(raw, _as_list(info.get("tags"))),
        reads_version=_reads_version(document, info),
    )


def sets_for(tags: Iterable[str], path: str) -> list[str]:
    """The curated sets a check belongs to."""
    lowered = {t.lower() for t in tags or ()}
    normalized = path.replace("\\", "/").lstrip("/")
    keys = []
    for spec in TEMPLATE_SETS:
        by_tag = bool(lowered & set(spec.tags))
        by_dir = any(normalized.startswith(d) for d in spec.dirs)
        if by_tag or by_dir:
            keys.append(spec.key)
    return keys


def _row(
    parsed: ParsedTemplate,
    *,
    origin: str,
    path: str,
    raw: str | None,
    uploaded_by=None,
) -> dict:
    now = utc_now()
    return {
        "origin": origin,
        "template_id": parsed.template_id,
        "path": path[:500],
        "name": parsed.name,
        "severity": parsed.severity,
        "protocol": parsed.protocol,
        "directory": str(Path(path).parent).replace("\\", "/")[:200],
        "description": parsed.description,
        "remediation": parsed.remediation,
        "tags": parsed.tags,
        "authors": parsed.authors,
        "references": parsed.references,
        "cve_ids": parsed.cve_ids,
        "cwe_ids": parsed.cwe_ids,
        "cvss_score": parsed.cvss_score,
        "requests": parsed.requests,
        "paths": parsed.paths,
        "simple": parsed.simple,
        "needs_oast": parsed.needs_oast,
        "reads_version": parsed.reads_version,
        "digest": hashlib.sha256((raw or path).encode("utf-8", "ignore")).hexdigest(),
        "raw": raw,
        "enabled": True,
        "uploaded_by": uploaded_by,
        "created_at": now,
        "updated_at": now,
    }


def official_root() -> Path:
    return Path(OFFICIAL_ROOT)


def custom_root() -> Path:
    return Path(CUSTOM_ROOT)


def shape_indexed(session: Session) -> bool:
    """Whether every official row carries its request shape."""
    missing = session.scalar(
        select(func.count())
        .select_from(VulnTemplate)
        .where(
            VulnTemplate.origin == TemplateOrigin.OFFICIAL.value,
            or_(VulnTemplate.simple.is_(None), VulnTemplate.reads_version.is_(None)),
        )
    )
    return not missing


def reindex_official(session: Session) -> int | None:
    """Re-read the templates already on disk. None when another load holds the lock."""
    root = official_root()
    if not root.exists():
        return 0
    with sync_lock(session, dataset(DatasetKind.LIBRARY.value)) as held:
        if not held:
            return None
        return index_directory(session, root, TemplateOrigin.OFFICIAL.value)


def library_ready(session: Session) -> bool:
    return bool(
        session.scalar(
            select(exists().where(VulnTemplate.origin == TemplateOrigin.OFFICIAL.value))
        )
    )


@contextmanager
def _downloaded_archive() -> Iterator[Path]:
    workdir = Path(tempfile.mkdtemp(prefix="vuln_templates_"))
    archive = workdir / "templates.zip"
    try:
        download(
            ARCHIVE_URL,
            archive,
            timeout=DOWNLOAD_TIMEOUT,
            max_bytes=MAX_ARCHIVE_BYTES,
        )
        yield archive
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def _extract(archive: Path, destination: Path) -> int:
    staging = destination.parent / f"{destination.name}.incoming"
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True, exist_ok=True)
    written = 0
    total = 0
    with zipfile.ZipFile(archive) as bundle:
        for entry in bundle.infolist():
            if entry.is_dir():
                continue
            parts = Path(entry.filename).parts[1:]
            if not parts:
                continue
            payload = parts[0] == _PAYLOAD_DIR
            if not payload and not entry.filename.lower().endswith((".yaml", ".yml")):
                continue
            if any(p in _EXTRACT_SKIP_DIRS or p.startswith(".") for p in parts[:-1]):
                continue
            total += entry.file_size
            if total > MAX_EXTRACTED_BYTES:
                msg = "Template archive expanded beyond the size limit."
                raise ValueError(msg)
            target = staging.joinpath(*parts).resolve()
            if not target.is_relative_to(staging.resolve()):
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with bundle.open(entry) as source, target.open("wb") as handle:
                shutil.copyfileobj(source, handle)
            written += 0 if payload else 1
    if not written:
        msg = "No templates found in the archive."
        raise ValueError(msg)
    previous = destination.parent / f"{destination.name}.previous"
    shutil.rmtree(previous, ignore_errors=True)
    if destination.exists():
        destination.rename(previous)
    staging.rename(destination)
    shutil.rmtree(previous, ignore_errors=True)
    return written


def index_directory(session: Session, root: Path, origin: str) -> int:
    """Replace every row of this origin with what the directory holds now."""
    rows: list[dict] = []
    for path in sorted(root.rglob("*.y*ml")):
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        if any(
            part in _SKIP_DIRS or part.startswith(".")
            for part in Path(relative).parts[:-1]
        ):
            continue
        try:
            parsed = parse_template(path.read_text(encoding="utf-8", errors="replace"))
        except (TemplateError, OSError) as exc:
            logger.debug("skipping template", path=relative, reason=str(exc)[:120])
            continue
        rows.append(_row(parsed, origin=origin, path=relative, raw=None))

    # created_at is when the library first held the check
    known = dict(
        session.execute(
            select(VulnTemplate.template_id, VulnTemplate.created_at).where(
                VulnTemplate.origin == origin
            )
        ).all()
    )
    for row in rows:
        kept = known.get(row["template_id"])
        if kept is not None:
            row["created_at"] = kept

    session.execute(delete(VulnTemplate).where(VulnTemplate.origin == origin))
    for start in range(0, len(rows), 1000):
        session.execute(VulnTemplate.__table__.insert(), rows[start : start + 1000])
    session.commit()
    return len(rows)


def sync_official(session: Session) -> int | None:
    """Refresh the project template set. None when another load holds the lock."""
    kind = DatasetKind.LIBRARY.value
    with sync_lock(session, dataset(kind)) as held:
        if not held:
            return None
        with feed_ledger.refreshing(session, kind) as refresh:
            root = official_root()
            root.parent.mkdir(parents=True, exist_ok=True)
            with _downloaded_archive() as archive:
                refresh.size = archive.stat().st_size
                extracted = _extract(archive, root)
            logger.info("nuclei templates extracted", count=extracted, path=str(root))
            refresh.rows = index_directory(session, root, TemplateOrigin.OFFICIAL.value)
    return refresh.rows


def custom_path(parsed: ParsedTemplate, filename: str) -> str:
    """Path under the custom root an uploaded document is stored at."""
    stem = Path(filename).stem or parsed.template_id
    safe = "".join(c for c in stem if c.isalnum() or c in "-_.")[:80] or "template"
    template_id = parsed.template_id.lower()
    safe_id = "".join(c for c in template_id if c.isalnum() or c in "-_.")[:60]
    return f"{safe}-{safe_id or 'template'}.yaml".replace("--", "-")


def store_custom(raw: str, filename: str) -> tuple[ParsedTemplate, str]:
    """Validate an uploaded document and write it under the custom root."""
    parsed = parse_template(raw)
    relative = custom_path(parsed, filename)
    root = custom_root()
    root.mkdir(parents=True, exist_ok=True)
    destination = (root / relative).resolve()
    if not destination.is_relative_to(root.resolve()):
        msg = "The template id is not a valid file name."
        raise TemplateError(msg)
    destination.write_text(raw, encoding="utf-8")
    return parsed, relative


def custom_row(parsed: ParsedTemplate, relative: str, raw: str, uploaded_by) -> dict:
    return _row(
        parsed,
        origin=TemplateOrigin.CUSTOM.value,
        path=relative,
        raw=raw,
        uploaded_by=uploaded_by,
    )


def _tags_overlap(values: Iterable[str]):
    wanted = sorted({v.strip().lower() for v in values if v and v.strip()})
    if not wanted:
        return None
    return func.jsonb_exists_any(cast(VulnTemplate.tags, JSONB), pg_array(wanted))


def _set_predicate(keys: Iterable[str]):
    branches = []
    tags: list[str] = []
    for key in keys:
        spec = TEMPLATE_SET_BY_KEY.get(key)
        if spec is None:
            continue
        tags.extend(spec.tags)
        branches.extend(
            VulnTemplate.path.like(f"{directory}/%") for directory in spec.dirs
        )
    overlap = _tags_overlap(tags)
    if overlap is not None:
        branches.append(overlap)
    return or_(*branches) if branches else None


def _detection_predicate(keys: Iterable[str]):
    """The version-reading fingerprints of the chosen detection sets."""
    branches = [
        VulnTemplate.path.like(f"{directory}/%")
        for key in keys
        if (spec := TEMPLATE_SET_BY_KEY.get(key)) is not None and spec.detection
        for directory in spec.dirs
    ]
    if not branches:
        return None
    return and_(or_(*branches), VulnTemplate.reads_version.is_(True))


def _runnable(headless: bool) -> list:
    clauses = [VulnTemplate.protocol != Protocol.FILE.value]
    if not headless:
        clauses.append(VulnTemplate.protocol != Protocol.HEADLESS.value)
    return clauses


def selection_predicate(selection: TemplateSelection, *, official_only: bool = True):
    """The library rows a plan selects, as one predicate over VulnTemplate."""
    clauses = [VulnTemplate.enabled.is_(True)]
    if official_only:
        clauses.append(VulnTemplate.origin == TemplateOrigin.OFFICIAL.value)
    graded = and_(
        VulnTemplate.severity.in_(list(selection.severities)),
        VulnTemplate.severity.notin_([Severity.INFO.value, Severity.UNKNOWN.value]),
    )
    detection = _detection_predicate(selection.template_sets)
    clauses.append(graded if detection is None else or_(graded, detection))
    chosen = _set_predicate(selection.template_sets)
    extra = _tags_overlap(selection.include_tags)
    reach = [c for c in (chosen, extra) if c is not None]
    if reach:
        clauses.append(or_(*reach))
    else:
        clauses.append(false())
    excluded = _tags_overlap(selection.exclude_tags)
    if excluded is not None:
        clauses.append(~excluded)
    if selection.exclude_templates:
        clauses.append(
            VulnTemplate.template_id.notin_(list(selection.exclude_templates))
        )
    if selection.template_ids:
        clauses.append(VulnTemplate.template_id.in_(list(selection.template_ids)))
    clauses.extend(_runnable(selection.headless))
    clauses.append(~VulnTemplate.path.startswith(DAST_ROOT))
    clauses.append(VulnTemplate.path.notin_(sorted(WEAK_MATCHER_PATHS)))
    weak_tags = _tags_overlap(sorted(EXCLUDED_TAGS))
    if weak_tags is not None:
        clauses.append(~weak_tags)
    return and_(*clauses)


def dast_predicate(severities: Iterable[str], *, headless: bool):
    """The fuzzing checks: the dast tree, gated by severity and the browser switch."""
    clauses = [
        VulnTemplate.enabled.is_(True),
        VulnTemplate.origin == TemplateOrigin.OFFICIAL.value,
        VulnTemplate.path.startswith(DAST_ROOT),
        VulnTemplate.severity.in_(list(severities)),
        VulnTemplate.path.notin_(sorted(WEAK_MATCHER_PATHS)),
    ]
    if not headless:
        clauses.append(VulnTemplate.protocol != Protocol.HEADLESS.value)
    return and_(*clauses)


def exposure_selection(severities: Iterable[str]) -> TemplateSelection:
    """The checks the directory sweep draws from, before `under_base`."""
    return TemplateSelection(
        severities=list(severities), template_sets=[EXPOSURE_SET], headless=False
    )


def under_base(row) -> bool:
    """An http check within the sweep cap that requests a path below its input."""
    return (
        row.protocol == Protocol.HTTP.value
        and requests_of(row) <= SWEEP_REQUEST_CAP
        and any(p != _BASE_URL and p.startswith(_BASE_URL) for p in row.paths or [])
    )


def picked_predicate(selection: TemplateSelection):
    """The rows a plan names by id, under the same protocol exclusions."""
    return and_(
        VulnTemplate.id.in_(list(selection.custom_templates)),
        VulnTemplate.enabled.is_(True),
        *_runnable(selection.headless),
    )


def selected_templates(
    session: Session, selection: TemplateSelection
) -> list[VulnTemplate]:
    rows = list(
        session.execute(
            select(VulnTemplate).where(selection_predicate(selection))
        ).scalars()
    )
    if selection.custom_templates:
        rows.extend(
            session.execute(select(VulnTemplate).where(picked_predicate(selection)))
            .scalars()
            .all()
        )
    return rows


__all__ = [
    "EXPOSURE_SET",
    "ParsedTemplate",
    "TemplateError",
    "custom_path",
    "custom_root",
    "custom_row",
    "dast_predicate",
    "exposure_selection",
    "index_directory",
    "library_ready",
    "official_root",
    "parse_template",
    "picked_predicate",
    "reindex_official",
    "selected_templates",
    "selection_predicate",
    "sets_for",
    "shape_indexed",
    "store_custom",
    "sync_official",
    "under_base",
]
