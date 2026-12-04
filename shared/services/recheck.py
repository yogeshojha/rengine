"""Diff a focused scan against the run it was seeded from, one row per asset."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import cast, func, select
from sqlalchemy.dialects.postgresql import JSONB

from shared.definitions.compare import WATCHED_FIELDS, FieldKind, WatchedField
from shared.definitions.endpoints import parse_url
from shared.definitions.new_checks import NEW_CHECKS_KEY
from shared.definitions.rescan import SeedKind
from shared.definitions.surface import SurfaceDimension
from shared.enums.scan import ScanActivityStatus, ScanScope, ScanStatus
from shared.logging import get_logger
from shared.models.endpoint import Endpoint
from shared.models.port import Port
from shared.models.recheck import AssetRecheck
from shared.models.scan_activity import ScanActivity
from shared.models.subdomain import Subdomain
from shared.models.vulnerability import Vulnerability
from shared.utils.datetime import utc_now
from shared.utils.text import counted
from shared.utils.validation import validate_ip

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from shared.models.scan import Scan

logger = get_logger(__name__)

_RAN = (ScanActivityStatus.SUCCESS.value, ScanActivityStatus.PARTIAL.value)

UNTESTED = "untested"

_HOST_FIELDS: tuple[WatchedField, ...] = tuple(
    f
    for f in WATCHED_FIELDS[SurfaceDimension.WEB_ASSETS.value]
    if f.kind not in (FieldKind.LIST.value, FieldKind.OPAQUE.value)
)


def _text(value) -> str | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, datetime):
        return value.strftime("%d %b %Y %H:%M")
    return str(value)


def _change(field: str, label: str, before, after, tone: str = "neutral") -> dict:
    return {
        "field": field,
        "label": label,
        "before": _text(before),
        "after": _text(after),
        "tone": tone,
    }


def _set_change(field: str, label: str, before: set, after: set) -> dict | None:
    gained = sorted(after - before)
    lost = sorted(before - after)
    if not gained and not lost:
        return None
    parts = []
    if gained:
        parts.append(f"+{len(gained)} {', '.join(str(g) for g in gained[:4])}")
    if lost:
        parts.append(f"-{len(lost)} {', '.join(str(g) for g in lost[:4])}")
    return _change(
        field,
        label,
        None,
        " · ".join(parts),
        "up" if gained and not lost else "down" if lost and not gained else "neutral",
    )


def _count_change(field: str, label: str, before: int, after: int) -> dict | None:
    if before == after:
        return None
    return _change(field, label, before, after, "up" if after > before else "down")


def seed_key(seed: dict) -> tuple[str, str] | None:
    """The asset a seed is rechecked as, a URL counting for its host or address."""
    kind = seed.get("kind")
    value = (seed.get("value") or "").strip()
    if not value:
        return None
    if kind == SeedKind.URL.value:
        parsed = parse_url(value)
        if parsed is None:
            return None
        if validate_ip(parsed.host):
            return SeedKind.ADDRESS.value, parsed.host
        return SeedKind.HOST.value, parsed.host
    if kind in (SeedKind.HOST.value, SeedKind.ADDRESS.value):
        return kind, value
    return None


def seed_keys(seeds: list[dict]) -> list[tuple[str, str]]:
    keys = (seed_key(seed) for seed in seeds)
    return list(dict.fromkeys(key for key in keys if key is not None))


class _Differ:
    def __init__(
        self,
        session: Session,
        scan_id: uuid.UUID,
        parent_id: uuid.UUID,
        follow_ups: list[uuid.UUID] | None = None,
    ):
        self.session = session
        self.scan_id = scan_id
        self.parent_id = parent_id
        self.findings_before = [parent_id, *(follow_ups or [])]

    def hosts(self, names: list[str]) -> dict[str, dict]:
        rows = self.session.execute(
            select(Subdomain).where(
                Subdomain.scan_id.in_([self.scan_id, self.parent_id]),
                Subdomain.name.in_(names),
            )
        ).scalars()
        out: dict[str, dict] = {}
        for row in rows:
            side = "now" if row.scan_id == self.scan_id else "before"
            out.setdefault(row.name, {})[side] = row
        return out

    def ports(self, ips: list[str]) -> dict[str, dict[str, set]]:
        if not ips:
            return {}
        rows = self.session.execute(
            select(Port.scan_id, Port.ip, Port.number, Port.protocol).where(
                Port.scan_id.in_([self.scan_id, self.parent_id]), Port.ip.in_(ips)
            )
        ).all()
        out: dict[str, dict[str, set]] = {}
        for scan_id, ip, number, protocol in rows:
            side = "now" if scan_id == self.scan_id else "before"
            out.setdefault(ip, {"now": set(), "before": set()})[side].add(
                f"{number}/{protocol}"
            )
        return out

    def vulns(self, column, values: list[str]) -> dict[str, dict[str, set]]:
        if not values:
            return {}
        rows = self.session.execute(
            select(Vulnerability, column).where(
                Vulnerability.scan_id.in_([self.scan_id, *self.findings_before]),
                column.in_(values),
            )
        ).all()
        out: dict[str, dict[str, set]] = {}
        earlier: list[tuple[str, Vulnerability]] = []
        for vuln, key in rows:
            side = "now" if vuln.scan_id == self.scan_id else "before"
            sides = out.setdefault(
                key, {"now": set(), "before": set(), "untested": set()}
            )
            sides[side].add(vuln.fingerprint)
            if side == "before":
                earlier.append((key, vuln))
        missing = [
            (key, vuln)
            for key, vuln in earlier
            if vuln.fingerprint not in out[key]["now"]
        ]
        tested = self._tested([vuln for _, vuln in missing])
        for key, vuln in missing:
            if vuln.fingerprint not in tested:
                out[key]["untested"].add(vuln.fingerprint)
        return out

    def _tested(self, vulns: list[Vulnerability]) -> set[str]:
        """Fingerprints whose check this run sent to their host and finished."""
        from shared.models.scan import Scan  # noqa: PLC0415
        from shared.services.issue_tracking.sync import (  # noqa: PLC0415
            _checked_again,
            _scanned_hosts,
            _selected_checks,
            _stages_ran,
        )

        scan = self.session.get(Scan, self.scan_id)
        if not vulns or scan is None:
            return set()
        ran = _stages_ran(self.session, scan)
        if ran is None:
            return set()
        hosts = _scanned_hosts(self.session, scan, vulns)
        selected = _selected_checks(self.session, scan, ran, vulns)
        return {v.fingerprint for v in vulns if _checked_again(v, hosts, selected)}

    def endpoints(self, hosts: list[str]) -> dict[str, dict[str, int]]:
        if not hosts:
            return {}
        rows = self.session.execute(
            select(Endpoint.scan_id, Endpoint.host, func.count())
            .where(
                Endpoint.scan_id.in_([self.scan_id, self.parent_id]),
                Endpoint.host.in_(hosts),
            )
            .group_by(Endpoint.scan_id, Endpoint.host)
        ).all()
        out: dict[str, dict[str, int]] = {}
        for scan_id, host, count in rows:
            side = "now" if scan_id == self.scan_id else "before"
            out.setdefault(host, {"now": 0, "before": 0})[side] = int(count)
        return out


def _host_changes(pair: dict, ran: set[str]) -> list[dict]:
    now = pair.get("now")
    before = pair.get("before")
    if now is None:
        return []
    changes: list[dict] = []
    if "http_probe" in ran:
        for field in _HOST_FIELDS:
            new = getattr(now, field.name, None)
            old = getattr(before, field.name, None) if before is not None else None
            if _text(new) != _text(old):
                lost = new in (None, "", False) and old not in (None, "", False)
                changes.append(
                    _change(
                        field.name, field.label, old, new, "down" if lost else "neutral"
                    )
                )
        tech = _set_change(
            "tech",
            "Technology",
            set(getattr(before, "tech", None) or []) if before is not None else set(),
            set(now.tech or []),
        )
        if tech:
            changes.append(tech)
        ips = _set_change(
            "resolved_ips",
            "Addresses",
            set(getattr(before, "resolved_ips", None) or [])
            if before is not None
            else set(),
            set(now.resolved_ips or []),
        )
        if ips:
            changes.append(ips)
    return changes


def _ports_change(sides: dict[str, set] | None) -> dict | None:
    if not sides:
        return None
    return _set_change("ports", "Open ports", sides["before"], sides["now"])


def _findings_change(sides: dict[str, set] | None) -> dict | None:
    if not sides:
        return None
    untested = sides.get("untested", set())
    before = sides["before"] - untested
    entry = _set_change("findings", "Findings", before, sides["now"])
    if entry is None and not untested:
        return None
    if entry is None:
        entry = _change("findings", "Findings", None, None)
        entry[UNTESTED] = True
    entry["after"] = _finding_summary(before, sides["now"], len(untested))
    return entry


def _finding_summary(before: set, now: set, untested: int) -> str:
    gained = len(now - before)
    lost = len(before - now)
    parts = []
    if gained:
        parts.append(f"+{gained} new")
    if lost:
        parts.append(f"{lost} gone")
    if untested:
        parts.append(f"{untested} not tested")
    return " · ".join(parts)


class _Lookups:
    def __init__(
        self, differ: _Differ, hosts: list[str], addresses: list[str], ran: set[str]
    ):
        self.ran = ran
        self.host_rows = differ.hosts(hosts) if hosts else {}
        self.host_ips: dict[str, list[str]] = {}
        for name, pair in self.host_rows.items():
            ips: set[str] = set()
            for side in ("now", "before"):
                row = pair.get(side)
                if row is not None:
                    ips.update(row.resolved_ips or [])
            self.host_ips[name] = sorted(ips)
        scanned = sorted(
            {ip for ips in self.host_ips.values() for ip in ips} | set(addresses)
        )
        self.ports = differ.ports(scanned) if "port_scan" in ran else {}
        vulns_ran = "vulnerability_scan" in ran
        self.host_vulns = (
            differ.vulns(Vulnerability.host, hosts) if hosts and vulns_ran else {}
        )
        self.ip_vulns = (
            differ.vulns(Vulnerability.ip, addresses) if addresses and vulns_ran else {}
        )
        self.endpoints = (
            differ.endpoints(hosts) if hosts and "url_discovery" in ran else {}
        )

    def for_host(self, name: str) -> list[dict]:
        changes = _host_changes(self.host_rows.get(name, {}), self.ran)
        for ip in self.host_ips.get(name, []):
            entry = _ports_change(self.ports.get(ip))
            if entry:
                changes.append(entry)
        entry = _findings_change(self.host_vulns.get(name))
        if entry:
            changes.append(entry)
        counts = self.endpoints.get(name)
        if counts:
            entry = _count_change(
                "endpoints", "Endpoints", counts["before"], counts["now"]
            )
            if entry:
                changes.append(entry)
        return changes

    def for_address(self, address: str) -> list[dict]:
        changes: list[dict] = []
        for entry in (
            _ports_change(self.ports.get(address)),
            _findings_change(self.ip_vulns.get(address)),
        ):
            if entry:
                changes.append(entry)
        return changes


def _ran_stages(session: Session, scan_id: uuid.UUID) -> set[str]:
    return {
        name
        for name, status in session.execute(
            select(ScanActivity.name, ScanActivity.status).where(
                ScanActivity.scan_id == scan_id
            )
        ).all()
        if status in _RAN
    }


def _follow_ups(session: Session, scan: Scan) -> list[uuid.UUID]:
    """Completed new-checks runs nested under the parent run, started before this one."""
    from shared.models.scan import Scan  # noqa: PLC0415

    started = func.coalesce(Scan.started_at, Scan.created_at)
    return list(
        session.execute(
            select(Scan.id).where(
                Scan.parent_scan_id == scan.parent_scan_id,
                Scan.id != scan.id,
                Scan.scope == ScanScope.FOCUSED.value,
                Scan.status == ScanStatus.COMPLETED.value,
                cast(Scan.execution_config, JSONB).has_key(NEW_CHECKS_KEY),
                started < scan.created_at,
            )
        ).scalars()
    )


def compute_rechecks(session: Session, scan: Scan) -> int:
    """Write one AssetRecheck per seeded asset."""
    if scan.scope != ScanScope.FOCUSED.value or scan.parent_scan_id is None:
        return 0
    config = scan.execution_config or {}
    keys = seed_keys(config.get("seed_assets") or [])
    if not keys:
        return 0
    dimension = config.get("_dimension") or SurfaceDimension.WEB_ASSETS.value

    hosts = [value for kind, value in keys if kind == SeedKind.HOST.value]
    addresses = [value for kind, value in keys if kind == SeedKind.ADDRESS.value]
    lookups = _Lookups(
        _Differ(session, scan.id, scan.parent_scan_id, _follow_ups(session, scan)),
        hosts,
        addresses,
        _ran_stages(session, scan.id),
    )

    now = utc_now()
    records = [
        AssetRecheck(
            project_id=scan.project_id,
            target_id=scan.target_id,
            scan_id=scan.id,
            parent_scan_id=scan.parent_scan_id,
            dimension=dimension,
            asset_kind=kind,
            asset_key=key,
            changed=any(not change.get(UNTESTED) for change in changes),
            changes=changes,
            created_at=now,
        )
        for kind, key, changes in (
            [(SeedKind.HOST.value, name, lookups.for_host(name)) for name in hosts]
            + [
                (SeedKind.ADDRESS.value, addr, lookups.for_address(addr))
                for addr in addresses
            ]
        )
    ]
    session.add_all(records)
    session.commit()
    changed = sum(1 for r in records if r.changed)
    logger.info(
        "recheck: scan %s wrote %s, %d changed",
        scan.id,
        counted(len(records), "asset row"),
        changed,
    )
    return changed
