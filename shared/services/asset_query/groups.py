from __future__ import annotations

from collections.abc import Callable
from typing import Any

from sqlalchemy import Text, and_, case, cast, desc, func, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from shared.definitions.asset_query import MAX_GROUPS
from shared.definitions.correlation import CorrelationKind
from shared.definitions.domain_posture import CHECK_BY_KEY as POSTURE_BY_KEY
from shared.definitions.endpoints import (
    CLASS_LABELS,
    INTEREST_LABELS,
    SOURCE_LABELS,
)
from shared.definitions.evidence import EVIDENCE_LABELS, Evidence
from shared.definitions.hygiene import CHECK_BY_KEY
from shared.definitions.ports import PORT_SOURCE_LABELS, SERVICE_CLASS_LABELS
from shared.definitions.secrets import DETECTOR_LABELS as SECRET_DETECTOR_LABELS
from shared.definitions.secrets import GROUP_LABELS as SECRET_GROUP_LABELS
from shared.definitions.secrets import STATE_LABELS as SECRET_STATE_LABELS
from shared.definitions.secrets import VALUE_GROUPING as SECRET_VALUE_GROUPING
from shared.definitions.vulnerabilities import (
    PROTOCOL_LABELS,
    SCANNER_LABELS,
    SEVERITY_LABELS,
    VULN_STATE_LABELS,
)
from shared.models.asset_query import QueryGroup, QueryGroups
from shared.models.endpoint import Endpoint
from shared.models.http_asset import HttpAsset
from shared.models.port import Port
from shared.models.secret import Secret
from shared.models.subdomain import Subdomain
from shared.models.target import Target
from shared.models.vulnerability import Vulnerability
from shared.services.asset_query.tokens import token as _token
from shared.services.correlation.kinds import KINDS

from . import predicates as preds
from .renders import cluster
from .scope import QueryScope
from .terms import element_counts


def _target_value(column):
    return select(Target.target_value).where(Target.id == column).scalar_subquery()


def _status_case():
    return case(
        *[
            (
                (Subdomain.http_status >= lo) & (Subdomain.http_status < hi),
                bucket,
            )
            for bucket, (lo, hi) in preds.STATUS_BUCKETS.items()
        ],
        else_=None,
    )


_Build = Callable[[], tuple[Any, Any]]


def _scalar(build: Callable[[], Any]) -> _Build:
    return lambda: (build(), None)


def _kind(spec) -> _Build:
    def build() -> tuple[Any, Any]:
        elements = spec.elements()
        return spec.value(elements), elements

    return build


_EXTRA_DIMENSIONS: dict[str, tuple[_Build, str, str, bool]] = {
    "status": (_scalar(_status_case), "status", ":", False),
    "target": (
        _scalar(lambda: _target_value(Subdomain.target_id)),
        "target",
        "=",
        False,
    ),
}
_HOST_ARRAYS: dict[str, tuple[Any, str, str]] = {
    "hygiene": (Subdomain.hygiene_issues, "hygiene", ":"),
    "posture": (Subdomain.posture_issues, "posture", ":"),
    **{
        spec.kind: (spec.column, spec.kind, spec.operator)
        for spec in KINDS.values()
        if spec.json_array and not spec.asset and not spec.derived
    },
}
_DIMENSIONS: dict[str, tuple[_Build, str, str, bool]] = {
    **{
        spec.kind: (_kind(spec), spec.kind, spec.operator, spec.asset)
        for spec in KINDS.values()
        if not spec.derived
    },
    **_EXTRA_DIMENSIONS,
}
_NUMERIC_DIMENSIONS = frozenset(spec.kind for spec in KINDS.values() if spec.numeric)


def _group_label(key: str, raw: str) -> str:
    if key == "status":
        return preds.STATUS_LABELS.get(raw, raw)
    if key == "hygiene":
        spec = CHECK_BY_KEY.get(raw)
        return spec.label if spec else raw
    if key == "posture":
        spec = POSTURE_BY_KEY.get(raw)
        return spec.label if spec else raw
    return raw


def _dimension(key: str):
    found = _DIMENSIONS.get(key)
    if found is None:
        return None
    build, field, op, asset = found
    value, elements = build()
    return value, elements, field, op, asset


async def _render_groups(session: AsyncSession, base) -> QueryGroups:
    """Group by how the page renders, counted the way `screenshot:` filters."""
    scoped = base.subquery()
    value = Subdomain.screenshot_phash.label("value")
    hosts = await session.scalar(select(func.count()).select_from(scoped))
    rows = (
        await session.execute(
            select(
                value,
                func.count(func.distinct(Subdomain.id)).label("n"),
                func.mode().within_group(Subdomain.page_title).label("title"),
            )
            .select_from(Subdomain)
            .join(scoped, Subdomain.id == scoped.c.id)
            .where(value.isnot(None))
            .group_by(value)
        )
    ).all()
    histogram = {int(raw): int(n) for raw, n, _ in rows}
    titles = {int(raw): title for raw, _, title in rows}
    clusters = cluster(histogram)
    reachable = {h for found in clusters for h in found.hashes}
    groups = [
        QueryGroup(
            value=found.digest,
            label=titles.get(found.value) or found.digest,
            count=found.count,
            query=_token("screenshot", ":", found.digest),
        )
        for found in clusters[:MAX_GROUPS]
    ]
    return QueryGroups(
        dimension="screenshot",
        groups=groups,
        total_groups=len(clusters),
        truncated=len(clusters) > len(groups),
        rows=int(hosts or 0),
        covered=sum(n for h, n in histogram.items() if h in reachable),
    )


DERIVED_DIMENSIONS: dict[str, Callable] = {
    CorrelationKind.SCREENSHOT.value: _render_groups,
}


async def _array_groups(
    session: AsyncSession,
    rows,
    column,
    *,
    dimension: str,
    field: str,
    op: str,
    label: Callable[[str], str],
) -> QueryGroups:
    """Groups over a JSON array column, counted per row through `element_counts`."""
    counted = element_counts(rows, column).subquery("counted")
    grouped = select(counted.c.value, counted.c.n).where(
        counted.c.value.isnot(None), counted.c.value != ""
    )
    rows_in_scope = await session.scalar(rows.with_only_columns(func.count()))
    covered = await session.scalar(
        rows.with_only_columns(func.count()).where(cast(column, Text) != "[]")
    )
    total = await session.scalar(select(func.count()).select_from(grouped.subquery()))
    result = await session.execute(
        grouped.order_by(desc(counted.c.n), counted.c.value).limit(MAX_GROUPS)
    )
    groups = [
        QueryGroup(
            value=str(raw),
            label=label(str(raw)),
            count=int(n),
            query=_token(field, op, str(raw)),
        )
        for raw, n in result.all()
    ]
    counted_groups = int(total or 0)
    return QueryGroups(
        dimension=dimension,
        groups=groups,
        total_groups=counted_groups,
        truncated=counted_groups > len(groups),
        rows=int(rows_in_scope or 0),
        covered=int(covered or 0),
    )


async def build_groups(session: AsyncSession, base, key: str) -> QueryGroups:
    derived = DERIVED_DIMENSIONS.get(key)
    if derived is not None:
        return await derived(session, base)
    array = _HOST_ARRAYS.get(key)
    if array is not None:
        column, field, op = array
        scoped = base.subquery()
        return await _array_groups(
            session,
            select(Subdomain.id)
            .select_from(Subdomain)
            .join(scoped, Subdomain.id == scoped.c.id),
            column,
            dimension=key,
            field=field,
            op=op,
            label=lambda raw: _group_label(key, raw),
        )
    dimension = _dimension(key)
    if dimension is None:
        return QueryGroups(dimension=key)
    column, elements, field, op, asset = dimension

    scoped = base.subquery()
    value = column.label("value")
    joined = (
        select(value, func.count(func.distinct(Subdomain.id)).label("n"))
        .select_from(Subdomain)
        .join(scoped, Subdomain.id == scoped.c.id)
    )
    if asset:
        joined = joined.join(
            HttpAsset,
            and_(
                HttpAsset.scan_id == Subdomain.scan_id,
                HttpAsset.host == Subdomain.name,
            ),
        )
    if elements is not None:
        joined = joined.join(elements, true())
    joined = joined.where(value.isnot(None))
    if key not in _NUMERIC_DIMENSIONS:
        joined = joined.where(value != "")
    hosts = await session.scalar(select(func.count()).select_from(scoped))
    covered, total = (
        await session.execute(
            joined.with_only_columns(
                func.count(func.distinct(Subdomain.id)),
                func.count(func.distinct(value)),
            )
        )
    ).one()
    rows = await session.execute(
        joined.group_by(value).order_by(desc("n"), value).limit(MAX_GROUPS)
    )

    groups = [
        QueryGroup(
            value=str(raw),
            label=_group_label(key, str(raw)),
            count=int(n),
            query=_token(field, op, str(raw)),
        )
        for raw, n in rows.all()
    ]
    counted = int(total or 0)
    return QueryGroups(
        dimension=key,
        groups=groups,
        total_groups=counted,
        truncated=counted > len(groups),
        rows=int(hosts or 0),
        covered=int(covered or 0),
    )


_IP_COLUMNS: dict[str, tuple[str, str, str]] = {
    "asn": ("asn", "asn", ":"),
    "org": ("asn_org", "org", "="),
    "prefix": ("prefix", "prefix", "="),
    "country": ("country", "country", "="),
    "cdn": ("cdn_name", "cdn", "="),
}
_IP_TARGET = ("target", "=")
_IP_PORT_COLUMNS: dict[str, tuple[Any, str, str]] = {
    "port": (Port.number, "port", ":"),
    "service": (Port.service_name, "service", "="),
}


async def build_ip_groups(
    session: AsyncSession, base, key: str, scope: QueryScope
) -> QueryGroups:
    scoped = base.subquery()
    rows_from = scoped
    joined = None
    if key == "target":
        field, op = _IP_TARGET
        rows_from = (
            select(
                scoped.c.ip.label("ip"),
                func.unnest(scoped.c.target_ids).label("target_ref"),
            )
            .select_from(scoped)
            .subquery()
        )
        value = _target_value(rows_from.c.target_ref).label("value")
        joined = select(value).select_from(rows_from)
    elif key in _IP_COLUMNS:
        attr, field, op = _IP_COLUMNS[key]
        value = getattr(scoped.c, attr).label("value")
        joined = select(value).select_from(scoped)
    elif key in _IP_PORT_COLUMNS:
        column, field, op = _IP_PORT_COLUMNS[key]
        value = column.label("value")
        joined = (
            select(value)
            .select_from(scoped)
            .join(Port, and_(scope.match(Port.scan_id), Port.ip == scoped.c.ip))
        )
    if joined is None:
        return QueryGroups(dimension=key)

    addresses = func.count(func.distinct(rows_from.c.ip))
    joined = joined.add_columns(addresses.label("n")).where(
        value.isnot(None), cast(value, Text) != ""
    )
    rows_in_scope = await session.scalar(select(func.count()).select_from(scoped))
    covered, total = (
        await session.execute(
            joined.with_only_columns(addresses, func.count(func.distinct(value)))
        )
    ).one()
    rows = await session.execute(
        joined.group_by(value).order_by(desc("n"), value).limit(MAX_GROUPS)
    )

    groups = [
        QueryGroup(
            value=str(raw),
            label=f"AS{raw}" if key == "asn" else str(raw),
            count=int(n),
            query=_token(field, op, str(raw)),
        )
        for raw, n in rows.all()
    ]
    counted = int(total or 0)
    return QueryGroups(
        dimension=key,
        groups=groups,
        total_groups=counted,
        truncated=counted > len(groups),
        rows=int(rows_in_scope or 0),
        covered=int(covered or 0),
    )


_SERVICE_COLUMNS: dict[str, tuple[str, str, str]] = {
    "service": ("service_name", "service", "="),
    "class": ("service_class", "class", "="),
    "port": ("port", "port", ":"),
    "product": ("product", "product", "="),
    "ip": ("ip", "ip", "="),
    "asn": ("asn", "asn", ":"),
    "org": ("asn_org", "org", "="),
    "country": ("country", "country", "="),
    "source": ("source", "source", "="),
}
_SERVICE_LABELS: dict[str, dict[str, str]] = {
    "class": SERVICE_CLASS_LABELS,
    "source": PORT_SOURCE_LABELS,
}


async def build_service_groups(session: AsyncSession, base, key: str) -> QueryGroups:
    column = _SERVICE_COLUMNS.get(key)
    if column is None and key != "target":
        return QueryGroups(dimension=key)

    scoped = base.subquery()
    if column is None:
        field, op = "target", "="
        value = _target_value(scoped.c.target_id).label("value")
    else:
        attr, field, op = column
        value = getattr(scoped.c, attr).label("value")
    services = func.count()
    joined = (
        select(value, services.label("n"))
        .select_from(scoped)
        .where(value.isnot(None), cast(value, Text) != "")
    )
    rows_in_scope = await session.scalar(select(func.count()).select_from(scoped))
    covered, total = (
        await session.execute(
            joined.with_only_columns(services, func.count(func.distinct(value)))
        )
    ).one()
    rows = await session.execute(
        joined.group_by(value).order_by(desc("n"), value).limit(MAX_GROUPS)
    )

    labels = _SERVICE_LABELS.get(key, {})
    groups = [
        QueryGroup(
            value=str(raw),
            label=labels.get(str(raw)) or (f"AS{raw}" if key == "asn" else str(raw)),
            count=int(n),
            query=_token(field, op, str(raw)),
        )
        for raw, n in rows.all()
    ]
    counted = int(total or 0)
    return QueryGroups(
        dimension=key,
        groups=groups,
        total_groups=counted,
        truncated=counted > len(groups),
        rows=int(rows_in_scope or 0),
        covered=int(covered or 0),
    )


_VULN_COLUMNS: dict[str, tuple[Any, str, str]] = {
    "template": (Vulnerability.template_id, "template", "="),
    "severity": (Vulnerability.severity, "severity", "="),
    "host": (Vulnerability.host, "host", "="),
    "ip": (Vulnerability.ip, "ip", "="),
    "location": (Vulnerability.matched_at, "location", "="),
    "type": (Vulnerability.protocol, "type", "="),
    "port": (Vulnerability.port, "port", ":"),
    "scanner": (Vulnerability.scanner, "scanner", "="),
    "target": (_target_value(Vulnerability.target_id), "target", "="),
}
_VULN_ARRAYS: dict[str, tuple[Any, str, str]] = {
    "tag": (Vulnerability.tags, "tag", "="),
    "cve": (Vulnerability.cve_ids, "cve", "="),
}
_VULN_LABELS: dict[str, dict[str, str]] = {
    "severity": SEVERITY_LABELS,
    "type": PROTOCOL_LABELS,
    "state": VULN_STATE_LABELS,
    "scanner": SCANNER_LABELS,
    "evidence": EVIDENCE_LABELS,
}


def _evidence_case(scope: QueryScope):
    return case(
        (Vulnerability.evidence == Evidence.PROVEN.value, Evidence.PROVEN.value),
        (preds.vuln_corroborated(scope), Evidence.CROSS_CHECKED.value),
        else_=Evidence.OBSERVED.value,
    )


async def build_vuln_groups(
    session: AsyncSession, base, key: str, scope: QueryScope
) -> QueryGroups:
    """One row per finding."""
    labels = _VULN_LABELS.get(key, {})
    if key in _VULN_ARRAYS:
        column, field, op = _VULN_ARRAYS[key]
        scoped = base.subquery()
        return await _array_groups(
            session,
            select(Vulnerability.id)
            .select_from(Vulnerability)
            .join(scoped, Vulnerability.id == scoped.c.id),
            column,
            dimension=key,
            field=field,
            op=op,
            label=lambda raw: labels.get(raw) or raw,
        )
    if key == "state":
        value, field, op = preds.vuln_state(scope), "state", "="
    elif key == "evidence":
        value, field, op = _evidence_case(scope), "evidence", "="
    elif key in _VULN_COLUMNS:
        column, field, op = _VULN_COLUMNS[key]
        value = column
    else:
        return QueryGroups(dimension=key)

    scoped = base.subquery()
    labelled = value.label("value")
    findings = func.count(func.distinct(Vulnerability.id))
    joined = (
        select(labelled, findings.label("n"))
        .select_from(Vulnerability)
        .join(scoped, Vulnerability.id == scoped.c.id)
        .where(labelled.isnot(None), cast(labelled, Text) != "")
    )
    rows_in_scope = await session.scalar(select(func.count()).select_from(scoped))
    covered, total = (
        await session.execute(
            joined.with_only_columns(findings, func.count(func.distinct(labelled)))
        )
    ).one()
    rows = await session.execute(
        joined.group_by(labelled).order_by(desc("n"), labelled).limit(MAX_GROUPS)
    )

    groups = [
        QueryGroup(
            value=str(raw),
            label=labels.get(str(raw)) or str(raw),
            count=int(n),
            query=_token(field, op, str(raw)),
        )
        for raw, n in rows.all()
    ]
    counted = int(total or 0)
    return QueryGroups(
        dimension=key,
        groups=groups,
        total_groups=counted,
        truncated=counted > len(groups),
        rows=int(rows_in_scope or 0),
        covered=int(covered or 0),
    )


_ENDPOINT_COLUMNS: dict[str, tuple[Any, str, str]] = {
    "dir": (Endpoint.dir_path, "dir", "="),
    "host": (Endpoint.host, "host", "="),
    "class": (Endpoint.endpoint_class, "class", "="),
    "ext": (Endpoint.extension, "ext", "="),
    "status": (Endpoint.status_code, "status", ":"),
    "target": (_target_value(Endpoint.target_id), "target", "="),
}
_ENDPOINT_ARRAYS: dict[str, tuple[Any, str, str]] = {
    "source": (Endpoint.sources, "source", "="),
    "param": (Endpoint.params, "param", "="),
    "interest": (Endpoint.interest, "interest", "="),
    "tech": (Endpoint.tech, "tech", "="),
}
_ENDPOINT_LABELS: dict[str, dict[str, str]] = {
    "class": CLASS_LABELS,
    "source": SOURCE_LABELS,
    "interest": INTEREST_LABELS,
}


async def build_endpoint_groups(session: AsyncSession, base, key: str) -> QueryGroups:
    """One row per endpoint."""
    labels = _ENDPOINT_LABELS.get(key, {})
    if key in _ENDPOINT_ARRAYS:
        column, field, op = _ENDPOINT_ARRAYS[key]
        scoped = base.subquery()
        return await _array_groups(
            session,
            select(Endpoint.id)
            .select_from(Endpoint)
            .join(scoped, Endpoint.id == scoped.c.id),
            column,
            dimension=key,
            field=field,
            op=op,
            label=lambda raw: labels.get(raw) or raw,
        )
    if key in _ENDPOINT_COLUMNS:
        column, field, op = _ENDPOINT_COLUMNS[key]
        value = column
    else:
        return QueryGroups(dimension=key)

    scoped = base.subquery()
    labelled = value.label("value")
    endpoints = func.count(func.distinct(Endpoint.id))
    joined = (
        select(labelled, endpoints.label("n"))
        .select_from(Endpoint)
        .join(scoped, Endpoint.id == scoped.c.id)
        .where(labelled.isnot(None), cast(labelled, Text) != "")
    )
    rows_in_scope = await session.scalar(select(func.count()).select_from(scoped))
    covered, total = (
        await session.execute(
            joined.with_only_columns(endpoints, func.count(func.distinct(labelled)))
        )
    ).one()
    rows = await session.execute(
        joined.group_by(labelled).order_by(desc("n"), labelled).limit(MAX_GROUPS)
    )

    groups = [
        QueryGroup(
            value=str(raw),
            label=labels.get(str(raw)) or str(raw),
            count=int(n),
            query=_token(field, op, str(raw)),
        )
        for raw, n in rows.all()
    ]
    counted = int(total or 0)
    return QueryGroups(
        dimension=key,
        groups=groups,
        total_groups=counted,
        truncated=counted > len(groups),
        rows=int(rows_in_scope or 0),
        covered=int(covered or 0),
    )


_SECRET_COLUMNS: dict[str, tuple[Any, str, str]] = {
    "secret": (Secret.kind, "secret", "="),
    "group": (Secret.group, "group", "="),
    "vendor": (Secret.vendor, "vendor", "="),
    "state": (Secret.state, "state", "="),
    "host": (Secret.host, "host", "="),
    "subject": (Secret.subject, "subject", "="),
    "target": (_target_value(Secret.target_id), "target", "="),
    SECRET_VALUE_GROUPING: (Secret.fingerprint, "fingerprint", "="),
}
_SECRET_LABELS: dict[str, dict[str, str]] = {
    "secret": SECRET_DETECTOR_LABELS,
    "group": SECRET_GROUP_LABELS,
    "state": SECRET_STATE_LABELS,
}


async def build_secret_groups(session: AsyncSession, base, key: str) -> QueryGroups:
    """One row per secret; a value group is labelled by its value."""
    found = _SECRET_COLUMNS.get(key)
    if found is None:
        return QueryGroups(dimension=key)
    column, field, op = found
    scoped = base.subquery()
    value = column.label("value")
    rows_count = func.count(func.distinct(Secret.id))
    joined = (
        select(value, rows_count.label("n"))
        .select_from(Secret)
        .join(scoped, Secret.id == scoped.c.id)
        .where(value.isnot(None), cast(value, Text) != "")
    )
    rows_in_scope = await session.scalar(select(func.count()).select_from(scoped))
    covered, total = (
        await session.execute(
            joined.with_only_columns(rows_count, func.count(func.distinct(value)))
        )
    ).one()
    ordered = joined.group_by(value).order_by(desc("n"), value).limit(MAX_GROUPS)
    if key == SECRET_VALUE_GROUPING:
        ordered = ordered.add_columns(func.min(Secret.value).label("value"))
    result = await session.execute(ordered)

    labels = _SECRET_LABELS.get(key, {})
    groups = []
    for row in result.all():
        raw = str(row[0])
        label = row[2] if key == SECRET_VALUE_GROUPING else (labels.get(raw) or raw)
        groups.append(
            QueryGroup(
                value=raw, label=label, count=int(row[1]), query=_token(field, op, raw)
            )
        )
    counted = int(total or 0)
    return QueryGroups(
        dimension=key,
        groups=groups,
        total_groups=counted,
        truncated=counted > len(groups),
        rows=int(rows_in_scope or 0),
        covered=int(covered or 0),
    )
