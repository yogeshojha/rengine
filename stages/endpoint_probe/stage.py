from __future__ import annotations

import uuid
from urllib.parse import urlsplit

from sqlalchemy import cast, func, select
from sqlalchemy.dialects.postgresql import JSONB

from shared.definitions.endpoints import PROBE_COVERAGE_SOURCE, STATIC_CLASSES
from shared.definitions.intensity import TransportTool
from shared.definitions.ports import SCHEME_PORTS
from shared.definitions.surface import SurfaceDimension
from shared.definitions.vulnerabilities import CoverageStatus
from shared.enums.scan import AssetKind, Phase, StageGroup, StageRole
from shared.logging import get_logger
from shared.models.endpoint import Endpoint, EndpointCoverage
from shared.models.http_asset import HttpAsset
from shared.services import endpoint_inventory, endpoint_judge
from shared.services.endpoint_inventory import EndpointObservation
from shared.services.endpoint_judge import Fingerprint
from shared.services.scan_surface.normalize import root_value
from shared.services.scope_filter import host_excluded, matches_any
from shared.utils.datetime import utc_now
from stages.base import ALL_TARGETS, Stage, StageResult
from stages.endpoint_probe.config import (
    FOLLOW_REDIRECTS,
    URL_DISCOVERY_STAGE,
    EndpointProbeConfig,
    probe_budget,
)
from tools.httpx.client import HttpxClient, HttpxError
from tools.httpx.parser import parse_httpx_record

logger = get_logger(__name__)

_WRITE_BATCH = 200

# only the probe writes the hash
_UNANSWERED = Endpoint.content_hash.is_(None)


def _in_scheme(urls: list[str], scheme: str | None) -> tuple[list[str], int]:
    """The URLs on the run's only scheme, and how many were not."""
    if not scheme:
        return urls, 0
    prefix = f"{scheme}://"
    kept = [url for url in urls if url.startswith(prefix)]
    return kept, len(urls) - len(kept)


def _progress_line(selected: int, answered: int, removed: int, skipped: int) -> str:
    return (
        f"verified {selected} endpoints, {answered} answered"
        + (f", {removed} removed as noise" if removed else "")
        + (f", {skipped} left unverified" if skipped else "")
    )


def _refused_note(refused: int) -> str | None:
    if not refused:
        return None
    return f"{refused} responses not stored. The database refused the rows."


class EndpointProbeStage(Stage):
    """Request discovered URLs, highest attack surface first, within a budget."""

    name = "endpoint_probe"
    title = "Endpoint verification"
    description = "Request the discovered URLs and record each status."
    phase = Phase.DEPTH.value
    depends_on = frozenset({"url_discovery"})
    group = StageGroup.ENDPOINTS.value
    role = StageRole.SUPPORT.value
    consumes = frozenset({AssetKind.ENDPOINTS.value})
    applies_to = ALL_TARGETS
    tools = ("httpx",)
    transport_tool = TransportTool.HTTPX.value
    thread_weight = 4 / 15
    config_model = EndpointProbeConfig
    launch_fields = ("enabled", "max_urls")

    def run(self) -> StageResult:
        self._check_abort()
        cfg = self.cfg
        net = self.net_options()
        started = utc_now()
        budget = cfg.max_urls or probe_budget(self.transport)
        pending = self._pending(budget)
        if not pending:
            self._store(started, 0, 0, 0, CoverageStatus.COMPLETED.value, None, None)
            self.emit_progress("every endpoint has answered the probe")
            return StageResult(counts={"endpoints_probed": 0})

        selected, off_scheme = _in_scheme(pending, net.probe_scheme)
        unverified = self._unverified()
        skipped = max(0, unverified - len(selected))
        if not selected:
            self._store(
                started,
                unverified,
                0,
                skipped,
                CoverageStatus.COMPLETED.value,
                None,
                f"{off_scheme} endpoints outside the {net.probe_scheme} scope not requested.",
            )
            self.emit_progress("no endpoint inside the probe scope")
            return StageResult(counts={"endpoints_probed": 0})

        try:
            client = self._client(net)
        except HttpxError as e:
            return self._unavailable(started, unverified, skipped, e)

        refused = 0

        def _write(batch: list[EndpointObservation]) -> int:
            nonlocal refused
            written = endpoint_inventory.verify(
                self.session, scan_id=self.ctx.scan_id, observations=batch
            )
            refused += written.responses_refused
            return written.updated

        sink = self.results_sink(
            SurfaceDimension.ENDPOINTS.value, _write, rows=_WRITE_BATCH
        )
        canaries = self._canaries(selected)
        fingerprints: dict = {}
        with client.stream_probe([*canaries, *selected]) as stream:
            for record in stream.records:
                self._check_abort()
                fields = parse_httpx_record(record)
                url = fields.get("url")
                if not url:
                    continue
                owner = canaries.get(url)
                if owner is not None:
                    fingerprints.setdefault(owner, []).append(Fingerprint.of(fields))
                    continue
                sink.add(
                    EndpointObservation(
                        url=url,
                        is_probed=True,
                        status_code=fields.get("status_code"),
                        content_type=fields.get("content_type"),
                        content_length=fields.get("content_length"),
                        title=fields.get("title"),
                        words=fields.get("words"),
                        lines=fields.get("lines"),
                        response_time=fields.get("response_time"),
                        redirect_location=fields.get("location"),
                        content_hash=fields.get("content_hash"),
                        tech=list(fields.get("tech") or []),
                        methods=[fields["method"]] if fields.get("method") else [],
                        raw_response_header=fields.get("raw_response_header"),
                        response_body=fields.get("response_body"),
                    )
                )
        sink.close()
        stalled = stream.timed_out
        answered = sink.written
        endpoint_judge.store_fingerprints(self.session, fingerprints)
        dropped = endpoint_judge.judge(
            self.session,
            self.ctx.scan_id,
            enabled=bool(
                self.ctx.resolved.stage(URL_DISCOVERY_STAGE).get("drop_noise", True)
            ),
        )
        if dropped:
            self.publish_results(SurfaceDimension.ENDPOINTS.value)
        status = (
            CoverageStatus.PARTIAL.value
            if skipped or stalled
            else CoverageStatus.COMPLETED.value
        )
        notes = [
            f"{skipped} endpoints not requested. Budget of {budget} reached."
            if skipped
            else "",
            f"{off_scheme} endpoints outside the {net.probe_scheme} scope not requested."
            if off_scheme
            else "",
        ]
        reason = " ".join(n for n in notes if n) or None
        stall = (
            f"httpx stalled and was stopped. {answered:,} of {len(selected):,} "
            "endpoints answered."
            if stalled
            else None
        )
        self._store(
            started,
            unverified,
            len(selected),
            skipped,
            status,
            stall,
            reason,
            answered=answered,
            dropped=dict(dropped),
        )
        self.emit_progress(
            _progress_line(len(selected), answered, sum(dropped.values()), skipped)
        )
        return StageResult(
            counts={"endpoints_probed": len(selected)},
            warnings=[w for w in (stall, _refused_note(refused)) if w],
            partial=stalled or bool(refused),
        )

    def _client(self, net) -> HttpxClient:
        return HttpxClient(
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

    def _unavailable(
        self, started, unverified: int, skipped: int, error: HttpxError
    ) -> StageResult:
        self._store(
            started,
            unverified,
            0,
            skipped,
            CoverageStatus.SKIPPED.value,
            str(error)[:2000],
            None,
        )
        logger.warning("httpx unavailable, endpoints stay unverified")
        return StageResult(
            counts={"endpoints_probed": 0}, warnings=[str(error)], partial=True
        )

    def _pending(self, budget: int) -> list[str]:
        """The endpoints the probe has not answered: never-seen, new families and parameters first, hosts in turn."""
        flagged = func.jsonb_array_length(cast(Endpoint.interest, JSONB)) > 0
        novel = (
            func.row_number()
            .over(
                partition_by=Endpoint.family,
                order_by=(Endpoint.depth.asc(), Endpoint.url.asc()),
            )
            .label("in_family")
        )
        ranked = select(
            Endpoint.url.label("url"),
            Endpoint.host.label("host"),
            Endpoint.path.label("path"),
            Endpoint.is_probed.label("seen"),
            flagged.label("flagged"),
            (Endpoint.param_count > 0).label("has_params"),
            novel,
            Endpoint.depth.label("depth"),
        ).where(Endpoint.scan_id == self.ctx.scan_id, _UNANSWERED)
        if self.cfg.skip_static:
            ranked = ranked.where(Endpoint.endpoint_class.notin_(tuple(STATIC_CLASSES)))
        tiered = ranked.subquery()
        first = (tiered.c.in_family == 1).label("first")
        turn = (
            func.row_number()
            .over(
                partition_by=(tiered.c.seen, first, tiered.c.has_params, tiered.c.host),
                order_by=(
                    tiered.c.flagged.desc(),
                    tiered.c.depth.asc(),
                    tiered.c.url.asc(),
                ),
            )
            .label("turn")
        )
        sub = select(
            tiered.c.url,
            tiered.c.host,
            tiered.c.path,
            tiered.c.seen,
            tiered.c.flagged,
            tiered.c.has_params,
            tiered.c.depth,
            first,
            turn,
        ).subquery()

        resolved = self.ctx.resolved
        excluded = resolved.excluded_paths or []
        excluded_hosts = resolved.excluded_subdomains or []
        excluded_ips = resolved.excluded_ips or []
        filtered = bool(excluded or excluded_hosts or excluded_ips)
        headroom = budget * 4 if filtered else budget
        rows = self.session.execute(
            select(sub.c.url, sub.c.host, sub.c.path)
            .order_by(
                sub.c.seen.asc(),
                sub.c.first.desc(),
                sub.c.has_params.desc(),
                sub.c.turn.asc(),
                sub.c.flagged.desc(),
                sub.c.depth.asc(),
                sub.c.url.asc(),
            )
            .limit(headroom)
        ).all()
        if filtered:
            on_excluded = self.hosts_on_excluded_addresses()
            rows = [
                r
                for r in rows
                if not matches_any(r.path, excluded)
                and not host_excluded(r.host, excluded_hosts, excluded_ips)
                and r.host not in on_excluded
            ]
        return [r.url for r in rows[:budget]]

    def _canaries(self, selected: list[str]) -> dict[str, uuid.UUID]:
        """Three URLs no site has, per root the probe will touch, keyed to the root's web asset.

        Ends the read transaction: the probe that follows can run for minutes.
        """
        wanted: set[tuple[str, str, int]] = set()
        for url in selected:
            try:
                parts = urlsplit(url)
                port = parts.port
            except ValueError:
                continue
            scheme = parts.scheme.lower()
            host = (parts.hostname or "").lower()
            if host:
                wanted.add((scheme, host, port or SCHEME_PORTS.get(scheme, 0)))
        rows = (
            self.session.execute(
                select(
                    HttpAsset.id, HttpAsset.scheme, HttpAsset.host, HttpAsset.port
                ).where(
                    HttpAsset.scan_id == self.ctx.scan_id,
                    HttpAsset.host.in_({h for _, h, _ in wanted}),
                )
            ).all()
            if wanted
            else []
        )
        self.session.commit()
        out: dict[str, uuid.UUID] = {}
        for asset_id, scheme, host, port in rows:
            key = (scheme, host.lower(), int(port or SCHEME_PORTS.get(scheme, 0)))
            if key not in wanted:
                continue
            for url in endpoint_judge.canary_urls(root_value(*key)):
                out[url] = asset_id
        return out

    def _unverified(self) -> int:
        q = select(func.count()).where(
            Endpoint.scan_id == self.ctx.scan_id, _UNANSWERED
        )
        if self.cfg.skip_static:
            q = q.where(Endpoint.endpoint_class.notin_(tuple(STATIC_CLASSES)))
        return int(self.session.execute(q).scalar_one())

    def _store(
        self,
        started,
        total: int,
        probed: int,
        skipped: int,
        status: str,
        error: str | None,
        reason: str | None,
        answered: int | None = None,
        dropped: dict[str, int] | None = None,
    ) -> None:
        ended = utc_now()
        self.session.add(
            EndpointCoverage(
                scan_id=self.ctx.scan_id,
                target_id=self.ctx.target_id,
                project_id=self.ctx.project_id,
                source=PROBE_COVERAGE_SOURCE,
                tool="httpx",
                status=status,
                hosts_total=self._hosts(),
                urls_found=total,
                urls_probed=probed,
                urls_stored=answered,
                errors=None if answered is None else max(0, probed - answered),
                capped=bool(skipped),
                cap_reason=reason,
                urls_dropped=dropped or {},
                error=error,
                started_at=started,
                ended_at=ended,
                duration_seconds=round((ended - started).total_seconds(), 2),
            )
        )
        self.session.commit()

    def _hosts(self) -> int:
        return int(
            self.session.execute(
                select(func.count(func.distinct(Endpoint.host))).where(
                    Endpoint.scan_id == self.ctx.scan_id
                )
            ).scalar_one()
        )
