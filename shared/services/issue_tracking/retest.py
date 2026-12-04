"""Whether a run sent a finding's check to the item the finding sits on and finished it."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import NamedTuple
from urllib.parse import urlsplit

from sqlalchemy import func, select

from shared.definitions.ports import SCHEME_PORTS
from shared.definitions.scan_surface import (
    SWEEP_REQUEST_CAP,
    SurfaceClass,
    SurfaceState,
    Tier,
    is_universal,
    product_tags,
)
from shared.definitions.vulnerabilities import CoverageStatus, Scanner
from shared.models.scan_surface import ScanSurfaceItem
from shared.models.vuln_template import VulnTemplate
from shared.models.vulnerability import Vulnerability
from shared.services.scan_surface.tiers import (
    HTTP_PROTOCOLS,
    NAME_PROTOCOLS,
    SERVICE_PROTOCOLS,
    requests_of,
    wants_callback,
)
from shared.services.vuln_templates import (
    dast_predicate,
    exposure_selection,
    picked_predicate,
    selection_predicate,
    under_base,
)
from shared.utils.net import url_port

DAST_TAG = "dast"
_PORTLESS = frozenset({SurfaceClass.ROOT.value, SurfaceClass.NAME.value})
_PLANNED = (
    SurfaceClass.ROOT.value,
    SurfaceClass.SERVICE.value,
    SurfaceClass.NAME.value,
)
_READ_STATES = (SurfaceState.SCANNED.value, SurfaceState.COVERED.value)
_TIER_OF_CLASS = {
    SurfaceClass.SERVICE.value: Tier.SERVICES.value,
    SurfaceClass.NAME.value: Tier.NAMES.value,
    SurfaceClass.REQUEST.value: Tier.DAST.value,
    SurfaceClass.BASE.value: Tier.BASES.value,
}


class Item(NamedTuple):
    scan_id: uuid.UUID
    class_: str
    host: str | None
    port: int | None
    state: str
    tiers_done: dict | None
    tags: list | None
    asset_id: uuid.UUID | None
    representative_id: uuid.UUID | None
    value: str | None = None


ITEM_COLUMNS = (
    ScanSurfaceItem.scan_id,
    ScanSurfaceItem.class_,
    ScanSurfaceItem.host,
    ScanSurfaceItem.port,
    ScanSurfaceItem.state,
    ScanSurfaceItem.tiers_done,
    ScanSurfaceItem.tags,
    ScanSurfaceItem.http_asset_id,
    ScanSurfaceItem.representative_id,
    ScanSurfaceItem.value,
)


class Check(NamedTuple):
    template_id: str
    protocol: str
    simple: bool | None
    paths: list | None
    tags: list | None
    requests: int
    needs_oast: bool


CHECK_COLUMNS = (
    VulnTemplate.template_id,
    VulnTemplate.protocol,
    VulnTemplate.simple,
    VulnTemplate.paths,
    VulnTemplate.tags,
    VulnTemplate.requests,
    VulnTemplate.needs_oast,
)


@dataclass
class Selection:
    """The finding checks a run selected and could send."""

    checks: dict[str, list[Check]] = field(default_factory=dict)
    blind_sweep: bool = False
    bases: dict[str, list[Check]] = field(default_factory=dict)

    @classmethod
    def of(
        cls,
        rows: Iterable,
        *,
        blind_sweep: bool,
        bases: Iterable = (),
        heard: bool = True,
    ) -> Selection:
        return cls(
            _by_id(rows, heard),
            blind_sweep,
            _by_id((row for row in bases if under_base(row)), heard),
        )


def _by_id(rows: Iterable, heard: bool) -> dict[str, list[Check]]:
    checks: dict[str, list[Check]] = defaultdict(list)
    for row in rows:
        check = Check(*row)
        if heard or not wants_callback(check):
            checks[check.template_id].append(check)
    return dict(checks)


class Wanted(NamedTuple):
    plain: set[str]
    fuzzed: set[str]
    based: set[str]


def wanted(findings: Iterable) -> Wanted:
    """The finding checks by the lane that sent them."""
    out = Wanted(set(), set(), set())
    for f in findings:
        if f.scanner != Scanner.NUCLEI.value or not f.template_id:
            continue
        lane = _lane(f)
        if lane == SurfaceClass.REQUEST.value:
            out.fuzzed.add(f.template_id)
        elif lane == SurfaceClass.BASE.value:
            out.based.add(f.template_id)
        else:
            out.plain.add(f.template_id)
    return out


def selection_queries(cfg, dast, want: Wanted) -> tuple[list, list]:
    """Statements for the wanted checks each stage selected: root and fuzzing, then directory."""
    sent: list = []
    bases: list = []
    if want.plain and cfg is not None and Scanner.NUCLEI.value in cfg.scanners:
        selection = cfg.selection()
        ids = VulnTemplate.template_id.in_(sorted(want.plain))
        sent.append(select(*CHECK_COLUMNS).where(selection_predicate(selection), ids))
        if selection.custom_templates:
            sent.append(select(*CHECK_COLUMNS).where(picked_predicate(selection), ids))
    if dast is None or Scanner.NUCLEI.value not in dast.scanners:
        return sent, bases
    if want.fuzzed:
        sent.append(
            select(*CHECK_COLUMNS).where(
                dast_predicate(dast.severities, headless=dast.headless),
                VulnTemplate.template_id.in_(sorted(want.fuzzed)),
            )
        )
    if want.based and dast.directories:
        bases.append(
            select(*CHECK_COLUMNS).where(
                selection_predicate(exposure_selection(dast.severities)),
                VulnTemplate.template_id.in_(sorted(want.based)),
            )
        )
    return sent, bases


@dataclass
class Surface:
    """One run's items on the finding hosts, the origins behind them and what those origins matched."""

    items: dict[tuple[str, str], list[Item]] = field(default_factory=dict)
    origins: dict[uuid.UUID, Item] = field(default_factory=dict)
    matched: set[tuple[str, str]] = field(default_factory=set)


# ---------- reads ----------


def items_query(
    scan_ids: Iterable[uuid.UUID], hosts: Iterable[str], classes: Iterable[str]
):
    return select(*ITEM_COLUMNS).where(
        ScanSurfaceItem.scan_id.in_(list(scan_ids)),
        func.lower(ScanSurfaceItem.host).in_(sorted(hosts)),
        ScanSurfaceItem.class_.in_(sorted(classes)),
        ScanSurfaceItem.state.in_(_READ_STATES),
    )


def origins_query(scan_ids: Iterable[uuid.UUID], asset_ids: Iterable[uuid.UUID]):
    return select(*ITEM_COLUMNS).where(
        ScanSurfaceItem.scan_id.in_(list(scan_ids)),
        ScanSurfaceItem.class_ == SurfaceClass.ROOT.value,
        ScanSurfaceItem.state == SurfaceState.SCANNED.value,
        ScanSurfaceItem.representative_id.is_(None),
        ScanSurfaceItem.http_asset_id.in_(sorted(asset_ids, key=str)),
    )


def matched_query(
    scan_ids: Iterable[uuid.UUID], hosts: Iterable[str], template_ids: Iterable[str]
):
    return (
        select(
            Vulnerability.scan_id,
            func.lower(Vulnerability.host),
            Vulnerability.template_id,
        )
        .where(
            Vulnerability.scan_id.in_(list(scan_ids)),
            func.lower(Vulnerability.host).in_(sorted(hosts)),
            Vulnerability.template_id.in_(sorted(template_ids)),
        )
        .distinct()
    )


def surfaces(
    items: Iterable, origins: Iterable, matched: Iterable
) -> dict[uuid.UUID, Surface]:
    out: dict[uuid.UUID, Surface] = defaultdict(Surface)
    for row in items:
        item = Item(*row)
        if item.host:
            key = (item.class_, item.host.lower())
            out[item.scan_id].items.setdefault(key, []).append(item)
    for row in origins:
        item = Item(*row)
        if item.asset_id is not None:
            out[item.scan_id].origins[item.asset_id] = item
    for scan_id, host, template_id in matched:
        if host and template_id:
            out[scan_id].matched.add((host.lower(), template_id))
    return dict(out)


def _hosts(findings: Iterable) -> set[str]:
    return {f.host.lower() for f in findings if f.host}


def _classes(findings: Iterable) -> set[str]:
    lanes = {_lane(f) for f in findings if f.scanner == Scanner.NUCLEI.value}
    return set(_PLANNED) | (lanes - {None})


def _representatives(rows: list) -> set[uuid.UUID]:
    return {Item(*row).representative_id for row in rows} - {None}


def _origin_hosts(rows: list) -> set[str]:
    return {host.lower() for host in (Item(*row).host for row in rows) if host}


def load(
    session, scan_ids: Iterable[uuid.UUID], findings: Iterable
) -> dict[uuid.UUID, Surface]:
    """Each run's surface for these findings, on a sync session."""
    scans = list(scan_ids)
    listed = list(findings)
    hosts = _hosts(listed)
    if not scans or not hosts:
        return {}
    items = session.execute(items_query(scans, hosts, _classes(listed))).all()
    reps = _representatives(items)
    origins = session.execute(origins_query(scans, reps)).all() if reps else []
    checks = {f.template_id for f in listed if f.template_id}
    origin_hosts = _origin_hosts(origins)
    matched = (
        session.execute(matched_query(scans, origin_hosts, checks)).all()
        if origin_hosts and checks
        else []
    )
    return surfaces(items, origins, matched)


async def load_async(
    session, scan_ids: Iterable[uuid.UUID], findings: Iterable
) -> dict[uuid.UUID, Surface]:
    """Each run's surface for these findings, on an async session."""
    scans = list(scan_ids)
    listed = list(findings)
    hosts = _hosts(listed)
    if not scans or not hosts:
        return {}
    items = (await session.execute(items_query(scans, hosts, _classes(listed)))).all()
    reps = _representatives(items)
    origins = (await session.execute(origins_query(scans, reps))).all() if reps else []
    checks = {f.template_id for f in listed if f.template_id}
    origin_hosts = _origin_hosts(origins)
    matched = (
        (await session.execute(matched_query(scans, origin_hosts, checks))).all()
        if origin_hosts and checks
        else []
    )
    return surfaces(items, origins, matched)


# ---------- the rule ----------


def _done(item: Item, tier: str) -> bool:
    outcome = str((item.tiers_done or {}).get(tier, "")).split("@", 1)[0]
    return outcome == CoverageStatus.COMPLETED.value


def _product_sent(check: Check, origin: Item, blind_sweep: bool) -> bool:
    running = {str(t).lower() for t in origin.tags or ()}
    matched = _done(origin, Tier.MATCHED.value)
    if matched and product_tags(check.tags) & running:
        return True
    if not (blind_sweep and matched and _done(origin, Tier.BLIND.value)):
        return False
    done = origin.tiers_done or {}
    return Tier.DEEP.value not in done or _done(origin, Tier.DEEP.value)


def _root_sent(check: Check, own: Item, origin: Item, blind_sweep: bool) -> bool:
    if wants_callback(check):
        return _done(origin, Tier.OAST.value)
    if check.simple and check.paths and not _done(own, Tier.ONE_REQUEST.value):
        return False
    if is_universal(check.tags) and requests_of(check) <= SWEEP_REQUEST_CAP:
        return _done(origin, Tier.UNIVERSAL.value)
    return _product_sent(check, origin, blind_sweep)


def _root(item: Item, check: Check, surface: Surface, blind_sweep: bool) -> bool:
    if item.representative_id is None:
        return item.state == SurfaceState.SCANNED.value and _root_sent(
            check, item, item, blind_sweep
        )
    origin = surface.origins.get(item.representative_id)
    if (
        item.state != SurfaceState.COVERED.value
        or origin is None
        or origin.state != SurfaceState.SCANNED.value
        or ((origin.host or "").lower(), check.template_id) in surface.matched
    ):
        return False
    return _root_sent(check, item, origin, blind_sweep)


def _locus(url: str | None) -> tuple[str, str, int | None, str] | None:
    """Scheme, host, port and path of a URL, without its query."""
    if not url or "://" not in url:
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    scheme = parts.scheme.lower()
    port = url_port(parts) or SCHEME_PORTS.get(scheme)
    return scheme, (parts.hostname or "").lower(), port, parts.path.rstrip("/")


def _lane(finding) -> str | None:
    """The request or directory item class whose work produced this finding, if either did."""
    if DAST_TAG in (finding.tags or []):
        return SurfaceClass.REQUEST.value
    locus = _locus(finding.url)
    if locus is not None and locus[3]:
        return SurfaceClass.BASE.value
    return None


def _lane_sent(finding, lane: str, host: str, surface: Surface, picked) -> bool:
    locus = _locus(finding.url)
    checks = picked.get(finding.template_id)
    if locus is None or not checks:
        return False
    tiers = {
        Tier.OAST.value if wants_callback(check) else _TIER_OF_CLASS[lane]
        for check in checks
    }
    return any(
        item.state == SurfaceState.SCANNED.value
        and all(_done(item, tier) for tier in tiers)
        and _locus(item.value) == locus
        for item in surface.items.get((lane, host), ())
    )


def _class_of(check: Check) -> str | None:
    if check.protocol in SERVICE_PROTOCOLS:
        return SurfaceClass.SERVICE.value
    if check.protocol in NAME_PROTOCOLS:
        return SurfaceClass.NAME.value
    if check.protocol in HTTP_PROTOCOLS:
        return SurfaceClass.ROOT.value
    return None


def _sent(
    check: Check,
    host: str,
    port: int | None,
    surface: Surface,
    blind_sweep: bool,
) -> bool:
    class_ = _class_of(check)
    if class_ is None or (port is None and class_ not in _PORTLESS):
        return False
    items = [
        item
        for item in surface.items.get((class_, host), ())
        if port is None or class_ == SurfaceClass.NAME.value or item.port == port
    ]
    if class_ == SurfaceClass.ROOT.value:
        return any(_root(item, check, surface, blind_sweep) for item in items)
    tier = _TIER_OF_CLASS[class_]
    return any(
        item.state == SurfaceState.SCANNED.value and _done(item, tier) for item in items
    )


def retested(finding, surface: Surface | None, selection: Selection) -> bool:
    """The run sent this finding's check to the item it sits on and finished that work."""
    if surface is None or finding.scanner != Scanner.NUCLEI.value or not finding.host:
        return False
    host = finding.host.lower()
    lane = _lane(finding)
    if lane == SurfaceClass.REQUEST.value:
        return _lane_sent(finding, lane, host, surface, selection.checks)
    if lane == SurfaceClass.BASE.value:
        return _lane_sent(finding, lane, host, surface, selection.bases)
    checks = selection.checks.get(finding.template_id)
    if not checks:
        return False
    port = finding.port or None
    return all(
        _sent(check, host, port, surface, selection.blind_sweep) for check in checks
    )


__all__ = [
    "CHECK_COLUMNS",
    "DAST_TAG",
    "Check",
    "Item",
    "Selection",
    "Surface",
    "Wanted",
    "load",
    "load_async",
    "retested",
    "selection_queries",
    "surfaces",
    "wanted",
]
