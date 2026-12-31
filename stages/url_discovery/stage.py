from __future__ import annotations

import queue
from concurrent.futures import ThreadPoolExecutor, wait

from sqlalchemy import func, select

from shared.definitions.domains import registrable_domain, target_zone
from shared.definitions.endpoints import parse_url
from shared.definitions.intensity import TransportTool
from shared.definitions.surface import SurfaceDimension
from shared.definitions.vulnerabilities import CoverageStatus
from shared.enums.scan import AssetKind, Intensity, Phase, StageGroup, StageRole
from shared.enums.target import TargetType
from shared.logging import get_logger
from shared.models.endpoint import Endpoint, EndpointCoverage
from shared.models.http_asset import HttpAsset
from shared.models.subdomain import Subdomain
from shared.services import endpoint_inventory
from shared.services.endpoint_inventory import UpsertResult
from shared.services.endpoint_noise import NoisePolicy, Sifter
from shared.services.scope_filter import matches_any
from shared.utils.datetime import utc_now
from shared.utils.text import counted
from shared.utils.validation import normalize_domain
from stages.base import ALL_TARGETS, Stage, StageResult
from stages.url_discovery.config import UrlDiscoveryConfig
from stages.url_discovery.providers import URL_PROVIDERS, Host, ProviderContext

logger = get_logger(__name__)

_LIVE_MAX = 400
_MAX_PROVIDER_WORKERS = 4
_DRAIN_SECONDS = 1.0


def _unavailable(source: str, reason: str) -> EndpointCoverage:
    return EndpointCoverage(
        source=source,
        status=CoverageStatus.SKIPPED.value,
        error=reason,
        ended_at=utc_now(),
    )


def _queued(result, context: ProviderContext):
    """Hand a finished source's observations to the stage's inbox."""
    if result.observations and context.on_batch is not None:
        context.on_batch((result.source, result.observations))
        result.observations = []
    return result


def _hostless(source: str) -> bool:
    provider = URL_PROVIDERS.get(source)
    return provider is not None and not provider.needs_hosts


def _named_host(target_type: str, target_value: str) -> str:
    """The hostname a domain or URL target names."""
    if target_type not in (TargetType.DOMAIN.value, TargetType.URL.value):
        return ""
    return normalize_domain(target_value)


class UrlDiscoveryStage(Stage):
    name = "url_discovery"
    title = "URL discovery"
    description = "Collect the URLs and paths that exist on every live web asset."
    phase = Phase.DEPTH.value
    depends_on = frozenset({"http_probe"})
    group = StageGroup.ENDPOINTS.value
    role = StageRole.CAPABILITY.value
    consumes = frozenset({AssetKind.HTTP_ASSETS.value})
    produces = frozenset({AssetKind.ENDPOINTS.value})
    applies_to = ALL_TARGETS
    tools = ("katana", "urlfinder")
    transport_tool = TransportTool.KATANA.value
    touches_target = True
    passive_capable = True
    config_model = UrlDiscoveryConfig
    launch_fields = ("enabled", "providers", "crawl_depth", "max_crawl_minutes")

    def should_run(self) -> bool:
        if not (self.cfg.enabled and self.cfg.providers):
            return False
        return self.ctx.resolved.intensity != Intensity.PASSIVE.value or any(
            _hostless(s) for s in self.cfg.providers
        )

    def run(self) -> StageResult:
        self._check_abort()
        cfg = self.cfg

        self.sifter = Sifter(
            self.session, self.ctx.scan_id, NoisePolicy.from_stage(cfg.model_dump())
        )
        seeded = endpoint_inventory.seed_from_assets(
            self.session,
            scan_id=self.ctx.scan_id,
            target_id=self.ctx.target_id,
            project_id=self.ctx.project_id,
            sifter=self.sifter,
        )
        address_excluded = self.hosts_on_excluded_addresses()
        hosts, over = self._hosts(address_excluded)
        if not hosts and not any(_hostless(s) for s in cfg.providers):
            self.emit_progress("no live web asset to collect urls from")
            return StageResult(counts={"endpoints": seeded.created})

        index = endpoint_inventory.build_index(self.session, self.ctx.scan_id)
        context = ProviderContext(
            session=self.session,
            scan_id=self.ctx.scan_id,
            hosts=hosts,
            apex_domains=self._apex_domains(hosts),
            cfg=cfg,
            transport=self.transport,
            resolved=self.ctx.resolved,
            net=self.net_options(),
            recorder=self.ctx.recorder,
            on_progress=self.emit_progress,
            is_aborted=self.ctx.is_aborted,
            address_excluded=address_excluded,
        )
        self.session.commit()

        passive = self.ctx.resolved.intensity == Intensity.PASSIVE.value
        created = seeded.created
        coverage: list[EndpointCoverage] = []
        inbox: queue.SimpleQueue = queue.SimpleQueue()
        tallies: dict[str, UpsertResult] = {}
        context.on_batch = inbox.put

        def drain() -> None:
            wrote = False
            while True:
                try:
                    source, observations = inbox.get_nowait()
                except queue.Empty:
                    break
                wrote |= bool(self._write(source, observations, index, tallies))
            if wrote:
                self.publish_results(SurfaceDimension.ENDPOINTS.value)

        results = self._collect(cfg.providers, context, passive, coverage, drain)
        drain()
        for result in results:
            self._check_abort()
            self._write(result.source, result.observations, index, tallies)
            written = tallies.get(result.source, UpsertResult())
            created += written.created
            coverage.append(self._coverage(result, written))
        self.publish_results(SurfaceDimension.ENDPOINTS.value)

        self._store(coverage)
        total = self._total()
        self.emit_progress(
            f"{total} endpoints across {len(hosts)} web assets"
            if hosts
            else f"{total} endpoints"
        )
        warnings = (
            [f"{counted(over, 'web asset')} over the web asset cap not crawled."]
            if over
            else []
        )
        return StageResult(
            counts={"endpoints": total, "endpoints_new": created},
            warnings=warnings,
            partial=bool(warnings),
        )

    def _write(self, source: str, observations: list, index, tallies: dict) -> int:
        """Scope, upsert and tally one source's observations."""
        kept = self._in_scope(observations)
        if not kept:
            return 0
        written = endpoint_inventory.upsert(
            self.session,
            scan_id=self.ctx.scan_id,
            target_id=self.ctx.target_id,
            project_id=self.ctx.project_id,
            source=source,
            observations=kept,
            index=index,
            sifter=self.sifter,
        )
        tallies.setdefault(source, UpsertResult()).add(written)
        return written.created + written.updated

    def _collect(self, sources, context, passive: bool, coverage: list, drain):
        """Run each source: session readers inline, the rest in a pool, endpoint readers last."""
        pooled = []
        last = []
        results = []
        for source in sources:
            self._check_abort()
            provider_cls = URL_PROVIDERS.get(source)
            if provider_cls is None:
                coverage.append(
                    _unavailable(source, f"{source} is not a known URL source.")
                )
                continue
            if passive and provider_cls.touches_target:
                coverage.append(
                    _unavailable(
                        source,
                        "This source sends requests to the target. A passive scan does not run it.",
                    )
                )
                continue
            if provider_cls.needs_hosts and not context.hosts:
                coverage.append(_unavailable(source, "No live web asset to read."))
                continue
            if provider_cls.reads_endpoints:
                last.append(provider_cls)
            elif provider_cls.uses_session:
                results.append(_queued(provider_cls(context).run(), context))
            else:
                pooled.append(provider_cls)
        if pooled:
            self.session.commit()
            workers = min(_MAX_PROVIDER_WORKERS, len(pooled))
            with ThreadPoolExecutor(max_workers=workers) as pool:
                remaining = {pool.submit(cls(context).run) for cls in pooled}
                while remaining:
                    done, remaining = wait(remaining, timeout=_DRAIN_SECONDS)
                    for future in done:
                        results.append(_queued(future.result(), context))
                    drain()
        for provider_cls in last:
            self._check_abort()
            drain()
            results.append(_queued(provider_cls(context).run(), context))
        return results

    def _in_scope(self, observations: list) -> list:
        """Drop anything the scan context excluded by path."""
        patterns = self.ctx.resolved.excluded_paths or []
        if not patterns:
            return observations
        kept = []
        for obs in observations:
            parsed = parse_url(obs.url)
            if parsed is not None and matches_any(parsed.path, patterns):
                continue
            kept.append(obs)
        return kept

    def _hosts(self, address_excluded: frozenset[str]) -> tuple[list[Host], int]:
        rows = self.session.execute(
            select(
                HttpAsset.url,
                HttpAsset.host,
                HttpAsset.port,
                HttpAsset.scheme,
                HttpAsset.status_code,
            ).where(HttpAsset.scan_id == self.ctx.scan_id)
        ).all()
        live = [
            Host(
                url=row.url,
                host=row.host,
                port=int(row.port or 0),
                scheme=row.scheme,
            )
            for row in rows
            if row.status_code is not None
            and row.status_code < _LIVE_MAX
            and row.host not in address_excluded
        ]
        live.sort(key=lambda h: (h.scheme != "https", h.host, h.port))
        return live[: self.cfg.max_hosts], max(0, len(live) - self.cfg.max_hosts)

    def _apex_domains(self, hosts: list[Host]) -> list[str]:
        named = _named_host(self.ctx.target_type, self.ctx.target_value)
        if named:
            apex = target_zone(named)
            if apex:
                return [apex] if named == apex else [named]
        names = (
            self.session.execute(
                select(Subdomain.name).where(Subdomain.scan_id == self.ctx.scan_id)
            )
            .scalars()
            .all()
        )
        apexes = {registrable_domain(n) for n in names}
        apexes |= {registrable_domain(h.host) for h in hosts}
        return sorted(a for a in apexes if a)

    def _coverage(self, result, written) -> EndpointCoverage:
        status = result.status
        if status == CoverageStatus.COMPLETED.value and result.capped:
            status = CoverageStatus.PARTIAL.value
        return EndpointCoverage(
            source=result.source,
            tool=result.tool,
            status=status,
            hosts_total=result.hosts_total,
            hosts_scanned=result.hosts_scanned,
            urls_found=result.urls_found,
            urls_stored=written.created + written.updated,
            urls_dropped=dict(written.dropped),
            pages_fetched=result.pages_fetched,
            depth_reached=result.depth_reached,
            errors=result.errors,
            capped=result.capped,
            cap_reason=result.cap_reason,
            error=result.error,
            started_at=result.started_at,
            ended_at=result.ended_at,
            duration_seconds=result.duration_seconds,
        )

    def _store(self, coverage: list[EndpointCoverage]) -> None:
        for row in coverage:
            row.scan_id = self.ctx.scan_id
            row.target_id = self.ctx.target_id
            row.project_id = self.ctx.project_id
            self.session.add(row)
        self.session.commit()

    def _total(self) -> int:
        return int(
            self.session.execute(
                select(func.count())
                .select_from(Endpoint)
                .where(Endpoint.scan_id == self.ctx.scan_id)
            ).scalar_one()
        )
