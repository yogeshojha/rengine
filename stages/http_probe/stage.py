from __future__ import annotations

import random
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from sqlalchemy import bindparam, delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import defer

from shared.definitions.endpoints import parse_url
from shared.definitions.intensity import TransportTool
from shared.definitions.ports import (
    DEFAULT_WEB_PORTS,
    PortSource,
    ServiceClass,
    service_class,
)
from shared.definitions.rescan import SeedKind
from shared.definitions.surface import SurfaceDimension
from shared.enums.scan import AssetKind, Phase, StageGroup, StageRole
from shared.enums.target import TargetType
from shared.logging import get_logger
from shared.models.http_asset import HttpAsset
from shared.models.ip_address import IpAddress
from shared.models.port import Port
from shared.models.subdomain import Subdomain
from shared.services import port_inventory, response_names, web_hygiene
from shared.services.port_inventory import ServiceObservation
from shared.services.scope_filter import addresses_excluded, ip_excluded, matches_any
from shared.utils.datetime import utc_now
from shared.utils.net import host_port
from shared.utils.software import parse_banner
from shared.utils.validation import validate_ip
from stages.base import IP_TARGETS, Stage, StageResult
from stages.http_probe.config import (
    FOLLOW_REDIRECTS,
    MAX_MENTIONED,
    MAX_PORTS_PER_HOST,
    MENTION_RESOLVE_THREADS,
    MENTION_ROUNDS,
    HttpProbeConfig,
)
from stages.subdomain.config import DNS_BATCH_SIZE, DNS_IDLE_TIMEOUT
from stages.subdomain.noise import unobserved
from stages.subdomain.parser import passes_included
from tools.dnsx.client import DnsxClient, DnsxError
from tools.httpx.client import HttpxClient, HttpxError
from tools.httpx.parser import parse_httpx_record

logger = get_logger(__name__)

_PORT_SCAN = "port_scan"
_DISCOVERY = "subdomain_discovery"
_MAX_TARGETS = 50000
_SHUFFLE_SEED = 1
_PROBE_CHUNK = 2000
_WEB_CAPABLE = (ServiceClass.WEB.value, ServiceClass.OTHER.value)
_PERSIST_BATCH = 500
_PERSIST_SECONDS = 2.0

_HTTP_FIELDS = set(HttpAsset.model_fields)

_DENORM_FIELDS: dict[str, str] = {
    "http_url": "url",
    "final_url": "final_url",
    "http_status": "status_code",
    "page_title": "title",
    "content_type": "content_type",
    "content_length": "content_length",
    "response_time": "response_time",
    "webserver": "webserver",
    "tech": "tech",
    "is_cdn": "is_cdn",
    "cdn_name": "cdn_name",
    "waf": "waf",
    "asn": "asn",
    "asn_org": "asn_org",
    "favicon_hash": "favicon_hash",
    "tls_not_after": "tls_not_after",
    "tls_expired": "tls_expired",
    "tls_self_signed": "tls_self_signed",
}


_DENORM_UPDATE = (
    update(Subdomain)
    .where(
        Subdomain.scan_id == bindparam("b_scan"),
        Subdomain.name == bindparam("b_name"),
    )
    .values({column: bindparam(column) for column in _DENORM_FIELDS})
)


def _rank_of(scheme: str | None, status: int | None, port: int | None) -> tuple:
    alive = status is not None and 200 <= status < 400  # noqa: PLR2004
    return (scheme == "https", alive, port in (443, 80), -(port or 0))


def _rank(asset: HttpAsset) -> tuple:
    return _rank_of(asset.scheme, asset.status_code, asset.port)


@dataclass
class _Mentions:
    added: int = 0
    answered: int = 0
    rejected: int = 0
    skipped: int = 0
    unresolved: bool = False
    ports_cut: int = 0
    hosts_cut: int = 0


@dataclass
class _Targets:
    queue: list[str] = field(default_factory=list)
    over_cap: int = 0
    ports_cut: int = 0
    hosts_cut: int = 0
    held: set[str] = field(default_factory=set)
    held_ports: set[int] = field(default_factory=set)


def _fingerprint(fields: dict) -> tuple:
    return (fields.get("status_code"), fields.get("title"), fields.get("content_hash"))


@dataclass
class _Catchall:
    """The wildcard's answer per scheme and port, read off a canary name."""

    names: set[str]
    answers: dict[tuple, tuple]
    dropped: set[str] = field(default_factory=set)

    def matches(self, fields: dict) -> bool:
        if fields.get("host") not in self.names:
            return False
        answer = self.answers.get((fields.get("scheme"), fields.get("port")))
        if answer is None or answer != _fingerprint(fields):
            return False
        self.dropped.add(fields.get("url") or "")
        return True


class HttpProbeStage(Stage):
    name = "http_probe"
    title = "HTTP probe"
    description = "Probe every name and port for HTTP, technologies and titles."
    phase = Phase.EXPANSION.value
    depends_on = frozenset({_PORT_SCAN, "vhost"})
    group = StageGroup.WEB.value
    role = StageRole.SUPPORT.value
    always_on = True
    consumes = frozenset({AssetKind.HOSTS.value, AssetKind.ADDRESSES.value})
    produces = frozenset({AssetKind.HTTP_ASSETS.value})
    tools = ("httpx",)
    transport_tool = TransportTool.HTTPX.value
    config_model = HttpProbeConfig

    def run(self) -> StageResult:
        self._check_abort()
        net = self.net_options()
        plan = self._build_targets()
        targets = plan.queue
        if not targets:
            return StageResult(counts={"http_assets": 0})

        try:
            client = HttpxClient(
                rate_limit=self.transport.rate,
                threads=self.transport.threads,
                timeout=self.transport.timeout,
                proxy_url=net.proxy_url,
                headers=net.headers,
                probe_scheme=net.probe_scheme,
                follow_redirects=self.follow_redirects(FOLLOW_REDIRECTS),
                recorder=self.ctx.recorder,
                extra_args=self.ctx.resolved.tool_args("httpx"),
            )
        except HttpxError as exc:
            logger.warning("httpx unavailable, skipping HTTP probe")
            return StageResult(warnings=[str(exc)], partial=True)

        stalled = [False]

        def _chunked(queue: list[str]) -> Iterable[dict]:
            for start in range(0, len(queue), _PROBE_CHUNK):
                self._check_abort()
                chunk = queue[start : start + _PROBE_CHUNK]
                with client.stream_probe(chunk) as stream:
                    yield from stream.records
                stalled[0] = stalled[0] or stream.timed_out

        catchall = self._catchall(plan, _chunked)
        count, rejected = self._persist(_chunked(targets), drop=catchall.matches)
        mention = _Mentions()
        if self._follows_mentions():
            mention = self._follow_mentions(_chunked)
            count += mention.answered
            rejected += mention.rejected
        services = self._record_services()
        if self.ctx.target_type == TargetType.DOMAIN.value:
            self._denormalize_to_subdomains()
        web_hygiene.fold_onto_hosts(self.session, self.ctx.scan_id)
        self.session.commit()
        self.emit_progress(
            f"probed {len(targets)} host and port pairs, {count} answered HTTP"
        )
        warnings = []
        if plan.over_cap:
            warnings.append(
                f"{plan.over_cap:,} host and port pairs over the {_MAX_TARGETS:,} cap "
                "not probed."
            )
        ports_cut = plan.ports_cut + mention.ports_cut
        if ports_cut:
            warnings.append(
                f"{ports_cut:,} ports on {plan.hosts_cut + mention.hosts_cut:,} hosts "
                f"not probed. Limit is {MAX_PORTS_PER_HOST} ports per host."
            )
        if stalled[0]:
            warnings.append(
                f"httpx stalled and was stopped. {len(targets):,} host and port "
                f"pairs were queued, {count:,} answered."
            )
        if rejected:
            warnings.append(f"{rejected:,} responses could not be stored.")
        if mention.skipped:
            warnings.append(
                f"{mention.skipped:,} referenced hostnames not resolved. "
                f"Limit is {MAX_MENTIONED:,} per round."
            )
        if mention.unresolved:
            warnings.append("dnsx unavailable. Referenced hostnames not resolved.")
        return StageResult(
            counts={
                "http_assets": count,
                "web_services": services,
                "mentioned_names": mention.added,
                "wildcard_answers_dropped": len(catchall.dropped),
            },
            warnings=warnings,
            partial=bool(warnings),
        )

    def _follows_mentions(self) -> bool:
        resolved = self.ctx.resolved
        return (
            self.ctx.target_type == TargetType.DOMAIN.value
            and not resolved.seed_only
            and bool((resolved.stages.get(_DISCOVERY) or {}).get("enabled"))
        )

    def _follow_mentions(self, probe) -> _Mentions:
        """Resolve and probe hostnames under the target referenced in stored responses."""
        out = _Mentions()
        root = self.ctx.target_value.strip().lower()
        resolved = self.ctx.resolved
        included = [x.strip().lower() for x in resolved.included_subdomains or []]
        excluded = resolved.excluded_subdomains or []
        rows = self.session.execute(
            select(Subdomain.name, Subdomain.is_wildcard, Subdomain.resolved_ips).where(
                Subdomain.scan_id == self.ctx.scan_id
            )
        ).all()
        known = {name for name, _w, _ips in rows}
        wildcard = {str(ip) for _n, w, ips in rows if w for ip in ips or []}
        port_map = self._port_map()
        hosts: set[str] | None = None
        for _ in range(MENTION_ROUNDS):
            self._check_abort()
            mentions = response_names.mentioned(
                self.session, self.ctx.scan_id, root, hosts
            )
            fresh = {
                name: sources
                for name, sources in mentions.items()
                if name not in known and passes_included(name, included)
            }
            if not fresh:
                break
            names = sorted(fresh, key=lambda n: (-len(fresh[n]), n))
            out.skipped += max(0, len(names) - MAX_MENTIONED)
            names = names[:MAX_MENTIONED]
            known.update(names)
            self.emit_progress(f"resolving {len(names):,} referenced hostnames")
            answers = self._resolve_mentions(names)
            if answers is None:
                out.unresolved = True
                break
            live = self._write_mentions(fresh, answers, wildcard, excluded)
            out.added += len(live)
            if not live:
                break
            pairs: list[str] = []
            for name in live:
                ports, cut = self._ports_for(answers[name]["ips"], port_map)
                pairs.extend(host_port(name, port) for port in ports)
                out.ports_cut += cut
                out.hosts_cut += bool(cut)
            queue = list(dict.fromkeys(pairs))
            self.emit_progress(
                f"probing {len(live):,} referenced hostnames, "
                f"{len(queue):,} host and port pairs"
            )
            answered, rejected = self._persist(probe(queue), clear=False)
            out.answered += answered
            out.rejected += rejected
            hosts = set(live)
        return out

    def _resolve_mentions(self, names: list[str]) -> dict[str, dict] | None:
        try:
            client = DnsxClient(
                threads=MENTION_RESOLVE_THREADS,
                recorder=self.ctx.recorder,
                extra_args=self.ctx.resolved.tool_args("dnsx"),
            )
        except DnsxError:
            logger.warning("dnsx unavailable, referenced hostnames not resolved")
            return None
        answers: dict[str, dict] = {}
        pending = list(names)
        for _ in range(2):
            for start in range(0, len(pending), DNS_BATCH_SIZE):
                self._check_abort()
                batch = pending[start : start + DNS_BATCH_SIZE]
                with client.stream_query(
                    batch,
                    record_types=["a", "aaaa", "cname"],
                    idle_timeout=DNS_IDLE_TIMEOUT,
                ) as stream:
                    for rec in stream.records:
                        host = (rec.get("host") or "").strip().lower().rstrip(".")
                        ips = [
                            str(x)
                            for x in [*(rec.get("a") or []), *(rec.get("aaaa") or [])]
                        ]
                        cnames = rec.get("cname") or []
                        if host and (ips or cnames):
                            answers[host] = {
                                "ips": ips,
                                "cname": str(cnames[0]) if cnames else None,
                            }
            pending = [n for n in pending if n not in answers]
            if not pending:
                break
        return answers

    def _write_mentions(
        self,
        fresh: dict[str, set[str]],
        answers: dict[str, dict],
        wildcard: set[str],
        excluded: list[str],
    ) -> list[str]:
        now = utc_now()
        rows = [
            {
                "id": uuid.uuid4(),
                "scan_id": self.ctx.scan_id,
                "target_id": self.ctx.target_id,
                "project_id": self.ctx.project_id,
                "name": name,
                "sources": sorted(fresh[name]),
                "resolved_ips": answers[name]["ips"],
                "cname": answers[name]["cname"],
                "tech": [],
                "interest_kinds": [],
                "is_active": True,
                "is_wildcard": bool(answers[name]["ips"])
                and set(answers[name]["ips"]) <= wildcard,
                "is_excluded": matches_any(name, excluded),
                "discovered_at": now,
                "created_at": now,
            }
            for name in sorted(answers)
            if name in fresh
        ]
        excluded_ips = self.ctx.resolved.excluded_ips or []
        written: set[str] = set()
        for start in range(0, len(rows), _PERSIST_BATCH):
            statement = (
                pg_insert(Subdomain)
                .values(rows[start : start + _PERSIST_BATCH])
                .on_conflict_do_nothing(constraint="uq_subdomain_scan_name")
                .returning(Subdomain.name)
            )
            written.update(self.session.execute(statement).scalars())
        self.session.commit()
        return [
            r["name"]
            for r in rows
            if r["name"] in written
            and not r["is_excluded"]
            and not addresses_excluded(r["resolved_ips"], excluded_ips)
        ]

    def _port_map(self) -> dict[str, set[int]]:
        """Open ports per address, filtered to what can plausibly answer HTTP."""
        rows = self.session.execute(
            select(Port.ip, Port.number, Port.service_name, Port.service_class).where(
                Port.scan_id == self.ctx.scan_id
            )
        ).all()
        every_port = bool(
            (self.ctx.resolved.stages.get(_PORT_SCAN) or {}).get("http_on_every_port")
        )
        out: dict[str, set[int]] = {}
        for ip, number, name, klass in rows:
            if not every_port:
                resolved = klass or service_class(name, number)
                if resolved not in _WEB_CAPABLE:
                    continue
            out.setdefault(ip, set()).add(number)
        return out

    def _ports_for(
        self, ips: list[str], port_map: dict[str, set[int]]
    ) -> tuple[list[int], int]:
        """The ports to probe on a host, and how many the per-host limit cut."""
        ports = set(DEFAULT_WEB_PORTS)
        for ip in ips or []:
            ports |= port_map.get(ip, set())
        ordered = sorted(ports, key=lambda p: (p not in DEFAULT_WEB_PORTS, p))
        return ordered[:MAX_PORTS_PER_HOST], max(0, len(ordered) - MAX_PORTS_PER_HOST)

    def _build_targets(self) -> _Targets:
        target_type = self.ctx.target_type
        if target_type == TargetType.URL.value:
            return _Targets(queue=[self.ctx.target_value.strip()])

        port_map = self._port_map()
        excluded = self.ctx.resolved.excluded_ips or []
        out = _Targets()
        targets: list[str] = []

        def _add(host: str, ips: list[str]) -> list[int]:
            ports, cut = self._ports_for(ips, port_map)
            targets.extend(host_port(host, port) for port in ports)
            out.ports_cut += cut
            out.hosts_cut += bool(cut)
            return ports

        if target_type == TargetType.DOMAIN.value:
            rows = self.session.execute(
                select(
                    Subdomain.name,
                    Subdomain.is_wildcard,
                    Subdomain.is_active,
                    Subdomain.resolved_ips,
                    Subdomain.sources,
                ).where(
                    Subdomain.scan_id == self.ctx.scan_id,
                    Subdomain.is_excluded.is_(False),
                )
            ).all()
            for name, is_wildcard, is_active, resolved_ips, sources in rows:
                if not is_active or addresses_excluded(resolved_ips or [], excluded):
                    continue
                ports = _add(name, resolved_ips or [])
                if is_wildcard and unobserved(sources):
                    out.held.add(name)
                    out.held_ports.update(ports)
            targets.extend(self._seeded_roots(excluded))
        elif target_type in IP_TARGETS:
            rows = self.session.execute(
                select(IpAddress.ip, IpAddress.is_alive).where(
                    IpAddress.scan_id == self.ctx.scan_id
                )
            ).all()
            for ip, is_alive in rows:
                if is_alive is False or ip_excluded(ip, excluded):
                    continue
                _add(ip, [ip])
        unique = list(dict.fromkeys(targets))
        random.Random(_SHUFFLE_SEED).shuffle(unique)  # noqa: S311
        out.queue = unique[:_MAX_TARGETS]
        out.over_cap = max(0, len(unique) - _MAX_TARGETS)
        return out

    def _seeded_roots(self, excluded: list[str]) -> list[str]:
        """The host:port of every URL seed whose host is an address."""
        out: list[str] = []
        for seed in self.ctx.resolved.seed_assets or []:
            if seed.get("kind") != SeedKind.URL.value:
                continue
            parsed = parse_url((seed.get("value") or "").strip())
            if parsed is None or not validate_ip(parsed.host):
                continue
            if not ip_excluded(parsed.host, excluded):
                out.append(host_port(parsed.host, parsed.port))
        return out

    def _record_services(self) -> int:
        """Fold every live HTTP response back onto its port."""
        resolved = self._resolved_ips()
        rows = self.session.execute(
            select(
                HttpAsset.host,
                HttpAsset.ip,
                HttpAsset.port,
                HttpAsset.scheme,
                HttpAsset.webserver,
            ).where(
                HttpAsset.scan_id == self.ctx.scan_id,
                HttpAsset.port > 0,
            )
        ).all()
        merged: dict[tuple[str, int], ServiceObservation] = {}
        for host, ip, port, scheme, webserver in rows:
            product, version, _distro = parse_banner(webserver)
            https = scheme == "https"
            addresses = set(resolved.get(host, ()))
            if ip:
                addresses.add(ip)
            for address in addresses:
                key = (address, port)
                current = merged.get(key)
                if current is not None and not https:
                    continue
                merged[key] = ServiceObservation(
                    ip=address,
                    port=port,
                    is_http=True,
                    tls=https,
                    service_name="https" if https else "http",
                    product=product,
                    version=version,
                )
        return port_inventory.upsert(
            self.session,
            scan_id=self.ctx.scan_id,
            target_id=self.ctx.target_id,
            project_id=self.ctx.project_id,
            source=PortSource.HTTP_PROBE.value,
            observations=list(merged.values()),
        )

    def _resolved_ips(self) -> dict[str, list[str]]:
        rows = self.session.execute(
            select(Subdomain.name, Subdomain.resolved_ips).where(
                Subdomain.scan_id == self.ctx.scan_id
            )
        ).all()
        return {name: list(ips or []) for name, ips in rows}

    def _catchall(self, plan: _Targets, probe) -> _Catchall:
        """Probe a random name under the target on the ports of the wildcard names."""
        out = _Catchall(names=set(plan.held), answers={})
        if not plan.held:
            return out
        canary = f"{uuid.uuid4().hex[:16]}.{self.ctx.target_value.strip().lower()}"
        pairs = [host_port(canary, port) for port in sorted(plan.held_ports)]
        for record in probe(pairs):
            fields = parse_httpx_record(record)
            if fields.get("host") == canary:
                key = (fields.get("scheme"), fields.get("port"))
                out.answers.setdefault(key, _fingerprint(fields))
        return out

    def _persist(
        self,
        records: Iterable[dict],
        *,
        clear: bool = True,
        drop: Callable[[dict], bool] | None = None,
    ) -> tuple[int, int]:
        """Store every answer as it lands."""
        now = utc_now()
        ip_asn = {
            ip: (asn, asn_org)
            for ip, asn, asn_org in self.session.execute(
                select(IpAddress.ip, IpAddress.asn, IpAddress.asn_org).where(
                    IpAddress.scan_id == self.ctx.scan_id
                )
            ).all()
        }
        seen: set[str] = set()
        rejected = 0
        cleared = not clear
        best: dict[str, tuple] = {}
        summaries: dict[str, dict] = {}

        def _write(batch: list[HttpAsset]) -> int:
            nonlocal rejected, cleared
            if not cleared:
                self.session.execute(
                    delete(HttpAsset).where(HttpAsset.scan_id == self.ctx.scan_id)
                )
                cleared = True
            bad = self.flush_rows(batch)
            rejected += bad
            self._denormalize_batch(summaries)
            summaries.clear()
            self.session.commit()
            return len(batch) - bad

        sink = self.results_sink(
            SurfaceDimension.WEB_ASSETS.value,
            _write,
            rows=_PERSIST_BATCH,
            seconds=_PERSIST_SECONDS,
        )
        for record in records:
            fields = parse_httpx_record(record)
            url = fields.get("url")
            if not url or url in seen or (drop is not None and drop(fields)):
                continue
            seen.add(url)
            if fields.get("asn") is None and fields.get("ip") in ip_asn:
                fields["asn"], fields["asn_org"] = ip_asn[fields["ip"]]
            data = {k: v for k, v in fields.items() if k in _HTTP_FIELDS}
            self._note_summary(data, best, summaries)
            sink.add(
                HttpAsset(
                    scan_id=self.ctx.scan_id,
                    target_id=self.ctx.target_id,
                    project_id=self.ctx.project_id,
                    discovered_at=now,
                    **data,
                )
            )
            if sink.pending == 0:
                self._check_abort()
        sink.close()
        if not cleared:
            self.session.execute(
                delete(HttpAsset).where(HttpAsset.scan_id == self.ctx.scan_id)
            )
            self.session.commit()
        return len(seen) - rejected, rejected

    @staticmethod
    def _note_summary(
        data: dict, best: dict[str, tuple], summaries: dict[str, dict]
    ) -> None:
        """Keep the strongest answer per host."""
        host = data.get("host")
        if not host:
            return
        rank = _rank_of(data.get("scheme"), data.get("status_code"), data.get("port"))
        if host in best and rank <= best[host]:
            return
        best[host] = rank
        summaries[host] = {
            column: (
                list(data.get(field) or []) if column == "tech" else data.get(field)
            )
            for column, field in _DENORM_FIELDS.items()
        }

    def _denormalize_batch(self, summaries: dict[str, dict]) -> None:
        if not summaries or self.ctx.target_type != TargetType.DOMAIN.value:
            return
        self.session.connection().execute(
            _DENORM_UPDATE,
            [
                {"b_scan": self.ctx.scan_id, "b_name": host, **values}
                for host, values in summaries.items()
            ],
        )

    def _denormalize_to_subdomains(self) -> None:
        assets = (
            self.session.execute(
                select(HttpAsset)
                .where(HttpAsset.scan_id == self.ctx.scan_id)
                .options(
                    defer(HttpAsset.response_body),
                    defer(HttpAsset.raw_request),
                    defer(HttpAsset.raw_response_header),
                    defer(HttpAsset.response_headers),
                )
            )
            .scalars()
            .all()
        )
        primary: dict[str, HttpAsset] = {}
        for asset in assets:
            current = primary.get(asset.host)
            if current is None or _rank(asset) > _rank(current):
                primary[asset.host] = asset

        subs = (
            self.session.execute(
                select(Subdomain).where(Subdomain.scan_id == self.ctx.scan_id)
            )
            .scalars()
            .all()
        )
        for sub in subs:
            asset = primary.get(sub.name)
            if asset is None:
                continue
            for column, attr in _DENORM_FIELDS.items():
                value = getattr(asset, attr)
                setattr(sub, column, list(value or []) if column == "tech" else value)
            self.session.add(sub)
        self.session.commit()
