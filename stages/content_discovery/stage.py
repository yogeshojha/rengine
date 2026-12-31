from __future__ import annotations

import contextlib
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select

from shared.definitions.endpoints import EndpointSource
from shared.definitions.intensity import TransportTool
from shared.definitions.surface import SurfaceDimension
from shared.enums.scan import AssetKind, Phase, StageGroup, StageRole
from shared.logging import get_logger
from shared.models.http_asset import HttpAsset
from shared.services import endpoint_inventory
from shared.services.endpoint_inventory import EndpointObservation
from shared.services.endpoint_noise import NoisePolicy
from shared.services.scope_filter import matches_any
from shared.services.wordlists import WordlistError, read_words
from shared.utils.text import counted, plural
from stages.base import ALL_TARGETS, Stage, StageResult
from stages.config import share_rate
from stages.content_discovery.config import ContentDiscoveryConfig
from tools.ffuf.client import FfufClient, FfufError
from tools.ffuf.parser import parse_ffuf_record

logger = get_logger(__name__)

_HTTP_SERVER_ERROR = 500
_SINK_ROWS = 200
_MAX_WORKERS = 4
_DRAIN_SECONDS = 5
_MIN_HOST_BUDGET = 30
MAX_HIT_SHARE = 0.25
_NAMED = 3


class ContentDiscoveryStage(Stage):
    """Paths guessed from a ranked wordlist against every web asset."""

    name = "content_discovery"
    title = "Content discovery"
    description = "Guess common paths and files on every web asset."
    phase = Phase.DEPTH.value
    depends_on = frozenset({"http_probe"})
    group = StageGroup.ENDPOINTS.value
    role = StageRole.CAPABILITY.value
    consumes = frozenset({AssetKind.HTTP_ASSETS.value})
    produces = frozenset({AssetKind.ENDPOINTS.value})
    applies_to = ALL_TARGETS
    tools = ("ffuf",)
    transport_tool = TransportTool.FFUF.value
    rate_weight = 1 / 3
    touches_target = True
    config_model = ContentDiscoveryConfig
    launch_fields = (
        "enabled",
        "wordlist",
        "wordlist_limit",
        "max_hosts",
        "max_minutes",
    )
    _index: endpoint_inventory.AssetIndex | None = None

    def run(self) -> StageResult:
        self._check_abort()
        cfg = self.cfg
        hosts = self._hosts(cfg.max_hosts)
        if not hosts:
            self.emit_progress("no web asset to guess against")
            return StageResult(counts={"endpoints": 0, "hosts": 0})

        with self._files(cfg) as (prepared, problem):
            if prepared is None:
                return StageResult(
                    counts={"endpoints": 0, "hosts": 0},
                    warnings=[problem or "no wordlist selected"],
                    partial=True,
                )
            word_file, tried, label = prepared
            self.emit_progress(
                f"guessing {tried:,} {plural(tried, 'path')} from {label} "
                f"against {counted(len(hosts), 'web asset')}"
            )
            return self._fuzz(cfg, hosts, word_file, tried, label)

    def _fuzz(self, cfg, hosts, word_file, tried, label) -> StageResult:
        workers = min(_MAX_WORKERS, len(hosts))
        net = self.net_options()
        args = {
            "wordlist": word_file,
            "threads": self.transport.threads,
            "rate": share_rate(self.transport.rate or 1, workers),
            "request_timeout": self.transport.timeout,
            "follow_redirects": self.follow_redirects(False),
            "proxy_url": net.proxy_url,
            "headers": net.headers,
            "recorder": self.ctx.recorder,
            "extra_args": self.ctx.resolved.tool_args("ffuf"),
        }
        try:
            FfufClient(**args)
        except FfufError as e:
            return StageResult(
                counts={"endpoints": 0, "hosts": len(hosts)},
                warnings=[str(e)],
                partial=True,
            )

        rounds = max(1, -(-len(hosts) // _MAX_WORKERS))
        per_host = max(_MIN_HOST_BUDGET, (cfg.max_minutes * 60) // rounds)
        self._index = endpoint_inventory.build_index(self.session, self.ctx.scan_id)
        self.session.commit()
        sink = self.results_sink(
            SurfaceDimension.ENDPOINTS.value, self._write, rows=_SINK_ROWS
        )
        state = _Run()
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(self._one, args, host, word_file, per_host, tried)
                for host in hosts
            }
            remaining = futures
            while remaining:
                done, remaining = wait(remaining, timeout=_DRAIN_SECONDS)
                for future in done:
                    outcome = future.result()
                    state.absorb(outcome)
                    for parsed in outcome.kept:
                        sink.add(_observation(parsed, label))
                self._check_abort()
        written = sink.close()

        self.emit_progress(state.note(written, tried, len(hosts)))
        return StageResult(
            counts={
                "endpoints": written,
                "hosts": len(hosts),
                "uncalibrated": state.uncalibrated,
            },
            warnings=state.warnings(cfg, tried),
            partial=bool(state.cut_short or state.failed),
        )

    def _one(self, args: dict, host: str, word_file: str, budget: int, tried: int):
        """One web asset, in its own ffuf process."""
        outcome = _Outcome(host=host)
        try:
            client = FfufClient(**args)
            with client.stream_content(host, word_file, budget=budget) as stream:
                for record in stream.records:
                    parsed = parse_ffuf_record(record)
                    if parsed is not None:
                        outcome.hits.append(parsed)
                    if self.aborted():
                        break
            outcome.cut_short = bool(stream.timed_out)
        except (FfufError, OSError) as e:
            outcome.error = str(e)[:200]
            return outcome
        outcome.settle(tried)
        return outcome

    def _write(self, batch: list[EndpointObservation]) -> int:
        result = endpoint_inventory.upsert(
            self.session,
            scan_id=self.ctx.scan_id,
            target_id=self.ctx.target_id,
            project_id=self.ctx.project_id,
            source=EndpointSource.FUZZ.value,
            observations=batch,
            index=self._index,
            policy=NoisePolicy.protected(),
        )
        self.session.commit()
        return result.created + result.updated

    def _hosts(self, limit: int) -> list[str]:
        """Web assets that answered, best status first."""
        rows = self.session.execute(
            select(HttpAsset.url, HttpAsset.status_code)
            .where(
                HttpAsset.scan_id == self.ctx.scan_id,
                HttpAsset.status_code.isnot(None),
            )
            .order_by(HttpAsset.status_code.asc(), HttpAsset.url.asc())
        ).all()
        picked: list[str] = []
        seen: set[str] = set()
        for url, status in rows:
            if not url or status is None or status >= _HTTP_SERVER_ERROR:
                continue
            base = url.rstrip("/")
            if base in seen:
                continue
            seen.add(base)
            picked.append(base)
            if len(picked) >= limit:
                break
        return picked

    @contextlib.contextmanager
    def _files(self, cfg):
        try:
            words, label = read_words(self.session, cfg.wordlist, cfg.wordlist_limit)
        except WordlistError as exc:
            yield None, str(exc)
            return
        excluded = self.ctx.resolved.excluded_paths or []
        if excluded:
            words = [w for w in words if not matches_any(f"/{w.lstrip('/')}", excluded)]
        if not words:
            yield None, f"{label} has no usable words"
            return
        word_path = _spill(words, prefix="ffuf_words_")
        try:
            yield (word_path, len(words), label), None
        finally:
            with contextlib.suppress(OSError):
                Path(word_path).unlink(missing_ok=True)


@dataclass
class _Outcome:
    host: str
    hits: list[dict] = field(default_factory=list)
    kept: list[dict] = field(default_factory=list)
    uncalibrated: bool = False
    cut_short: bool = False
    error: str | None = None

    def settle(self, tried: int) -> None:
        share = len(self.hits) / tried if tried else 0
        self.uncalibrated = share >= MAX_HIT_SHARE
        self.kept = [] if self.uncalibrated else self.hits


@dataclass
class _Run:
    uncalibrated: int = 0
    cut_short: int = 0
    failed: int = 0
    first_error: str = ""
    dropped: list[str] = field(default_factory=list)

    def absorb(self, outcome: _Outcome) -> None:
        if outcome.error:
            self.failed += 1
            self.first_error = self.first_error or outcome.error
            return
        if outcome.cut_short:
            self.cut_short += 1
        if outcome.uncalibrated:
            self.uncalibrated += 1
            self.dropped.append(outcome.host)

    def note(self, written: int, tried: int, hosts: int) -> str:
        text = (
            f"{written:,} {plural(written, 'path')} answered out of {tried:,} "
            f"guessed on {counted(hosts, 'web asset')}"
        )
        if self.uncalibrated:
            text += f", {counted(self.uncalibrated, 'web asset')} dropped as catch-all"
        return text

    def warnings(self, cfg, tried: int) -> list[str]:
        out: list[str] = []
        if self.uncalibrated:
            shown = ", ".join(self.dropped[:_NAMED])
            extra = len(self.dropped) - _NAMED
            more = f" and {extra} more" if extra > 0 else ""
            out.append(
                f"{counted(self.uncalibrated, 'web asset')} answered at least "
                f"{int(MAX_HIT_SHARE * 100)}% of {tried:,} guessed paths and "
                f"{plural(self.uncalibrated, 'was', 'were')} dropped as catch-all: "
                f"{shown}{more}."
            )
        if self.cut_short:
            out.append(
                f"{counted(self.cut_short, 'web asset')} reached the {cfg.max_minutes}-minute "
                "budget with wordlist remaining."
            )
        if self.failed:
            out.append(
                f"{counted(self.failed, 'web asset')} not tested. {self.first_error}"
            )
        return out


def _spill(lines: list[str], *, prefix: str) -> str:
    fd, name = tempfile.mkstemp(prefix=prefix, suffix=".txt")
    with os.fdopen(fd, "w") as handle:
        handle.write("\n".join(lines) + "\n")
    return name


def _observation(parsed: dict, label: str) -> EndpointObservation:
    return EndpointObservation(
        url=parsed["url"],
        found_on=None,
        detail=f"Guessed from {label} and answered {parsed['status_code']}",
        is_probed=True,
        status_code=parsed["status_code"],
        content_length=parsed["content_length"],
        content_type=parsed["content_type"],
        words=parsed["words"],
        lines=parsed["lines"],
        redirect_location=parsed["redirect_location"],
    )
