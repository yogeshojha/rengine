from __future__ import annotations

import contextlib
import os
import random
import statistics
import tempfile
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import bindparam, cast, delete, not_, or_, select, update
from sqlalchemy.dialects.postgresql import JSONB, insert

from shared.definitions.api_keys import SUBFINDER_SOURCES
from shared.definitions.discovery_sources import NOTE_KEY, SOURCES_KEY, UNKEYED_KEY
from shared.definitions.intensity import TransportTool
from shared.definitions.rescan import SEED_SOURCES
from shared.definitions.surface import SurfaceDimension
from shared.enums.api_key import APIProvider
from shared.enums.scan import AssetKind, Intensity, Phase, StageGroup, StageRole
from shared.enums.subdomain import SubdomainSource
from shared.logging import get_logger
from shared.models.interest import InterestSignal
from shared.models.subdomain import Subdomain
from shared.services import infostealer, target_seeds
from shared.services.api_key.sync_api_key import SyncAPIKeyService
from shared.services.scope_filter import matches_any
from shared.services.wordlists import WordlistError, read_words
from shared.utils.datetime import utc_now
from stages.base import DOMAIN_TARGETS, Stage, StageResult
from stages.subdomain.config import (
    DNS_BATCH_SIZE,
    DNS_IDLE_TIMEOUT,
    PASSIVE_TOOLS,
    PERMUTATION_LIMIT,
    PERMUTATION_SEEDS,
    SubdomainConfig,
    tool_timeout,
)
from stages.subdomain.noise import sift
from stages.subdomain.parser import in_scope, merge_and_filter
from stages.subdomain.providers import (
    PASSIVE_PROVIDERS,
    ProviderContext,
    ProviderResult,
    SubdomainProvider,
)
from stages.subdomain.sources import run_notes, source_report
from tools.alterx import AlterxClient, AlterxError
from tools.dnsx.client import DnsxClient, DnsxError
from tools.dnsx.parser import parse_dnsx_jsonl

logger = get_logger(__name__)

_RESOLUTION_UPDATE = (
    update(Subdomain)
    .where(
        Subdomain.scan_id == bindparam("b_scan"),
        Subdomain.name == bindparam("b_name"),
    )
    .values(
        resolved_ips=bindparam("resolved_ips"),
        cname=bindparam("cname"),
        is_active=bindparam("is_active"),
        is_wildcard=bindparam("is_wildcard"),
    )
)

_PREFETCH_KEYS: tuple[APIProvider, ...] = tuple(
    dict.fromkeys(
        (
            APIProvider.SECURITYTRAILS,
            APIProvider.CHAOS,
            APIProvider.NETLAS,
            APIProvider.GITHUB,
            *SUBFINDER_SOURCES,
        )
    )
)
_MAX_CONCURRENCY = 8
_MAX_RESOLVE_THREADS = 50
_MIN_RESOLVE_THREADS = 10
_MIN_BATCHES_FOR_MEDIAN = 3
_DEGRADED_RATIO = 0.5
_SILENCE_PASSES = 1
_SHUFFLE_SEED = 1
_GUESS_FLOOR_RATE = 5
_GUESS_MIN_BUDGET = 300
_SLOW_WRITE_SECONDS = 5.0
_WRITE_BATCH = 1000


def _seed_rank(name: str) -> tuple[int, int, str]:
    return (name.count("."), len(name), name)


def _guess_budget(count: int) -> int:
    return max(_GUESS_MIN_BUDGET, -(-count // _GUESS_FLOOR_RATE))


def _rule_counts(dropped: dict[str, str]) -> dict[str, int]:
    """Names dropped before resolution, per rule."""
    counts: dict[str, int] = {}
    for rule in dropped.values():
        counts[f"dropped_{rule}"] = counts.get(f"dropped_{rule}", 0) + 1
    return counts


_WILDCARD_PROBES = 5
_WILDCARD_QUORUM = 3


@dataclass(frozen=True)
class _Wildcard:
    """The addresses and CNAME targets a zone answers with for any name."""

    ips: frozenset[str] = frozenset()
    cnames: frozenset[str] = frozenset()

    def __bool__(self) -> bool:
        return bool(self.ips or self.cnames)

    def matches(self, info: dict) -> bool:
        ips = {str(ip) for ip in info.get("ips") or ()}
        if ips and (ips & self.ips):
            return True
        cname = info.get("cname")
        return bool(cname and cname in self.cnames)


@dataclass
class _Resolution:
    records: dict[str, dict] = field(default_factory=dict)
    submitted: int = 0
    batches: int = 0
    stalled: int = 0
    degraded: int = 0
    recovered: int = 0
    still_dropping: bool = False
    unavailable: bool = False

    @property
    def answered(self) -> int:
        return len(self.records)

    @property
    def lost(self) -> bool:
        return self.unavailable or bool(
            self.stalled or self.degraded or self.still_dropping
        )


@dataclass
class _Batch:
    names: list[str]
    answered: int = 0
    stalled: bool = False
    seconds: float = 0.0

    @property
    def rate(self) -> float:
        return self.answered / len(self.names) if self.names else 0.0


class SubdomainStage(Stage):
    name = "subdomain_discovery"
    title = "Subdomain discovery"
    description = "Enumerate subdomains from passive sources, certificates, wordlists and permutations."
    phase = Phase.EXPANSION.value
    group = StageGroup.HOSTS.value
    role = StageRole.CAPABILITY.value
    produces = frozenset({AssetKind.HOSTS.value, AssetKind.ADDRESSES.value})
    applies_to = DOMAIN_TARGETS
    tools = PASSIVE_TOOLS
    transport_tool = TransportTool.DNSX.value
    api_keys = tuple(p.value for p in _PREFETCH_KEYS)
    touches_target = True
    passive_capable = True
    config_model = SubdomainConfig

    def should_run(self) -> bool:
        cfg = self.cfg
        return cfg.enabled and bool(
            cfg.enabled_sources
            or cfg.tls_discovery
            or cfg.zone_transfer
            or cfg.bruteforce
            or cfg.permutations
        )

    def run(self) -> StageResult:
        self._check_abort()
        self._cleared = False
        self._written: dict[str, set[str]] = {}
        self._resolved: dict[str, dict] = {}
        cfg = self.cfg
        resolved = self.ctx.resolved
        domain = self.ctx.target_value.strip().lower().rstrip(".")

        credentials = self._prefetch_keys()
        self.session.commit()
        pctx = ProviderContext(
            domain=domain,
            timeout=tool_timeout(resolved.intensity),
            threads=self.transport.threads,
            proxy_url=resolved.proxy_url,
            api_keys={name: key for name, (key, _) in credentials.items()},
            recorder=self.ctx.recorder,
            tool_options=dict(resolved.tool_options or {}),
            key_meta={name: meta for name, (_, meta) in credentials.items()},
        )

        def write(result: ProviderResult) -> None:
            self._write_names(
                self._sift(
                    merge_and_filter([result], domain, resolved.included_subdomains),
                    domain,
                )[0]
            )

        provider_classes = self._select_providers(cfg)
        results = self._run_providers(provider_classes, pctx, on_result=write)
        stealer = self._infostealer_names()
        if stealer is not None:
            results.append(stealer)
            write(stealer)
        else:
            self.session.commit()
        self._check_abort()

        merged, dropped = self._sift(
            merge_and_filter(results, domain, resolved.included_subdomains), domain
        )
        wildcard = self._wildcard_profile(domain)
        extra = self._expand(domain, cfg, sorted(merged, key=_seed_rank), wildcard)
        if extra:
            merged, dropped = self._sift(
                merge_and_filter(
                    [*results, *extra], domain, resolved.included_subdomains
                ),
                domain,
            )
        rules = _rule_counts(dropped)
        if dropped:
            self.emit_progress(f"{len(dropped):,} address-shaped names dropped")

        merged.setdefault(domain, set()).add(SubdomainSource.TARGET.value)
        for host in target_seeds.seeded_hosts(resolved.seed_assets):
            if in_scope(host, domain):
                merged.setdefault(host, set()).add(SubdomainSource.IMPORTED.value)
        excluded = {n for n in merged if matches_any(n, resolved.excluded_subdomains)}
        logger.info(
            "subdomain merge for %s: %d unique (%d excluded)",
            domain,
            len(merged),
            len(excluded),
        )

        self._write_names(merged)
        to_resolve = [n for n in merged if n not in excluded]
        state = self._resolve(to_resolve, wildcard)

        active, ips_seen = self._persist(merged, state.records, wildcard, excluded)
        cut = [r.source.value for r in extra if r.cut_short]
        notes = run_notes(results)
        return StageResult(
            counts={
                "subdomains": len(merged),
                "active": active,
                "ips": len(ips_seen),
                "excluded": len(excluded),
                **rules,
                **({"recovered": state.recovered} if state.recovered else {}),
                **{r.source.value: len(r.subdomains) for r in extra if r.subdomains},
                SOURCES_KEY: source_report([*results, *extra], merged),
                **self._unkeyed(results, credentials),
                **({NOTE_KEY: notes} if notes else {}),
            },
            warnings=[
                *self._resolution_warnings(state),
                *(f"{source} stopped at its time budget." for source in cut),
            ],
            partial=state.lost or bool(cut),
        )

    def _expand(
        self,
        domain: str,
        cfg: SubdomainConfig,
        seeds: list[str],
        wildcard: _Wildcard,
    ) -> list[ProviderResult]:
        """Zone transfer, bruteforce and permutation results."""
        passive = self.ctx.resolved.intensity == Intensity.PASSIVE.value
        out: list[ProviderResult] = []
        if cfg.zone_transfer:
            out.append(self._zone_transfer(domain, passive=passive))
        if cfg.bruteforce:
            out.append(self._bruteforce(domain, cfg, wildcard, passive=passive))
        if cfg.permutations:
            out.append(self._permute(seeds, wildcard, passive=passive))
        for result in out:
            self._check_abort()
            self._report_provider(result)
        return out

    def _sift(
        self, merged: dict[str, set[str]], domain: str
    ) -> tuple[dict[str, set[str]], dict[str, str]]:
        if not self.cfg.skip_address_names:
            return merged, {}
        return sift(merged, domain)

    @staticmethod
    def _skipped(source: SubdomainSource, reason: str) -> ProviderResult:
        return ProviderResult(source=source, skipped=True, skip_reason=reason)

    @contextlib.contextmanager
    def _wordlist(self, cfg: SubdomainConfig):
        try:
            words, label = read_words(self.session, cfg.wordlist, cfg.wordlist_limit)
        except WordlistError as exc:
            self.session.commit()
            yield None, str(exc)
            return
        self.session.commit()
        if not words:
            yield None, f"{label} has no usable words"
            return
        fd, name = tempfile.mkstemp(prefix="wordlist_", suffix=".txt")
        try:
            with os.fdopen(fd, "w") as handle:
                handle.write("\n".join(words) + "\n")
            yield (name, len(words), label), None
        finally:
            with contextlib.suppress(OSError):
                Path(name).unlink(missing_ok=True)

    def _zone_transfer(
        self,
        domain: str,
        *,
        passive: bool,
    ) -> ProviderResult:
        source = SubdomainSource.ZONE_TRANSFER
        if passive:
            return self._skipped(
                source, "a passive scan does not query the target's nameservers"
            )
        client = self._client()
        if client is None:
            return self._skipped(source, "dnsx is not installed on this instance")

        start = time.monotonic()
        result = client.axfr(domain)
        if not result.success and not result.json_records:
            return ProviderResult(
                source=source,
                error=(result.error or "dnsx returned nothing")[:300],
                duration_seconds=round(time.monotonic() - start, 2),
            )

        found: set[str] = set()
        servers: list[str] = []
        for recon in parse_dnsx_jsonl(result.json_records):
            if not recon.zone_transferred:
                continue
            found |= recon.zone_names
            servers += [
                s
                for s in (recon.axfr.servers if recon.axfr else [])
                if s not in servers
            ]

        if not found:
            return ProviderResult(
                source=source,
                note="refused by every nameserver",
                duration_seconds=round(time.monotonic() - start, 2),
            )

        self.emit_progress(
            f"{domain} transferred its zone: {len(found):,} names disclosed"
        )
        return ProviderResult(
            source=source,
            subdomains=found,
            raw_count=len(found),
            note=f"transferred by {', '.join(servers)}" if servers else None,
            duration_seconds=round(time.monotonic() - start, 2),
        )

    def _bruteforce(
        self,
        domain: str,
        cfg: SubdomainConfig,
        wildcard: _Wildcard,
        *,
        passive: bool,
    ) -> ProviderResult:
        source = SubdomainSource.BRUTEFORCE
        if passive:
            return self._skipped(
                source, "a passive scan does not query the target's nameservers"
            )
        client = self._client()
        if client is None:
            return self._skipped(source, "dnsx is not installed on this instance")

        with self._wordlist(cfg) as (prepared, problem):
            if prepared is None:
                return self._skipped(source, problem or "no wordlist selected")
            path, tried, label = prepared
            self.emit_progress(f"trying {tried:,} names from {label} against {domain}")
            start = time.monotonic()
            found: set[str] = set()
            wildcards = 0
            with client.stream_brute(
                domain, path, timeout=_guess_budget(tried)
            ) as stream:
                for record in stream.records:
                    parsed = self._record(record)
                    if parsed is None:
                        continue
                    name, info = parsed
                    if wildcard.matches(info):
                        wildcards += 1
                        continue
                    found.add(name)
                    self._check_abort()

            cut_short = stream.timed_out

        notes = []
        if wildcards:
            notes.append(
                f"{wildcards:,} of {wildcards + len(found):,} answers were the "
                "wildcard address and were dropped"
            )
        if cut_short:
            notes.append(f"stopped at the {_guess_budget(tried):,}s budget")
        return ProviderResult(
            source=source,
            subdomains=found,
            raw_count=len(found),
            note=", ".join(notes) or None,
            cut_short=cut_short,
            duration_seconds=round(time.monotonic() - start, 2),
        )

    def _permute(  # noqa: PLR0911
        self,
        seeds: list[str],
        wildcard: _Wildcard,
        *,
        passive: bool,
    ) -> ProviderResult:
        source = SubdomainSource.PERMUTATION
        if passive:
            return self._skipped(
                source, "a passive scan does not query the target's nameservers"
            )
        if not seeds:
            return self._skipped(
                source, "nothing was discovered to build variants from"
            )
        try:
            client = AlterxClient(
                limit=PERMUTATION_LIMIT,
                recorder=self.ctx.recorder,
                extra_args=self.ctx.resolved.tool_args("alterx"),
            )
        except AlterxError:
            return self._skipped(source, "alterx is not installed on this instance")

        start = time.monotonic()
        try:
            candidates = client.permute(seeds[:PERMUTATION_SEEDS])
        except AlterxError as exc:
            return ProviderResult(source=source, error=str(exc))
        if not candidates:
            return ProviderResult(source=source, duration_seconds=0.0)
        self.emit_progress(f"resolving {len(candidates):,} name variants")
        client = self._client()
        if client is None:
            return self._skipped(source, "dnsx is not installed on this instance")
        found: set[str] = set()
        with client.stream_query(
            candidates,
            record_types=["a", "aaaa", "cname"],
            timeout=_guess_budget(len(candidates)),
        ) as stream:
            for record in stream.records:
                parsed = self._record(record)
                if parsed is None:
                    continue
                name, info = parsed
                if info.get("active") and not wildcard.matches(info):
                    found.add(name)
                self._check_abort()
        notes = [f"{len(candidates):,} variants resolved"]
        if stream.timed_out:
            notes.append("stopped at the budget")
        return ProviderResult(
            source=source,
            subdomains=found,
            raw_count=len(found),
            note=", ".join(notes),
            cut_short=stream.timed_out,
            duration_seconds=round(time.monotonic() - start, 2),
        )

    def _wildcard_profile(self, domain: str) -> _Wildcard:
        """The wildcard profile from several random probe names."""
        probes = [f"{uuid.uuid4().hex[:12]}.{domain}" for _ in range(_WILDCARD_PROBES)]
        records = self._resolve(probes).records
        answered = [
            records[p] for p in probes if p in records and records[p].get("active")
        ]
        if len(answered) < _WILDCARD_QUORUM:
            return _Wildcard()
        ips: set[str] = set()
        cnames: dict[str, int] = {}
        for info in answered:
            ips.update(str(ip) for ip in info.get("ips") or ())
            cname = info.get("cname")
            if cname:
                cnames[cname] = cnames.get(cname, 0) + 1
        wildcard_cnames = {c for c, seen in cnames.items() if seen >= _WILDCARD_QUORUM}
        return _Wildcard(frozenset(ips), frozenset(wildcard_cnames))

    @staticmethod
    def _resolution_warnings(state: _Resolution) -> list[str]:
        if state.unavailable:
            return [f"dnsx unavailable. {state.submitted:,} names stored unresolved."]
        notes: list[str] = []
        if state.stalled:
            notes.append(
                f"{state.stalled} of {state.batches} resolver batches stalled and were "
                f"abandoned. {state.submitted - state.answered:,} names unresolved."
            )
        if state.degraded:
            notes.append(
                f"{state.degraded} of {state.batches} resolver batches answered "
                "below the others after a retry. Some hosts may be missing."
            )
        if state.still_dropping:
            notes.append(
                f"A second resolver pass answered {state.recovered:,} names the first "
                "pass missed. Some hosts may be missing."
            )
        return notes

    @staticmethod
    def _unkeyed(
        results: list[ProviderResult], credentials: dict[str, tuple[str, dict | None]]
    ) -> dict[str, int]:
        """Keyed subfinder sources this instance holds no key for."""
        ran = any(
            r.source is SubdomainSource.SUBFINDER and not r.skipped for r in results
        )
        if not ran:
            return {}
        return {
            UNKEYED_KEY: sum(1 for p in SUBFINDER_SOURCES if p.value not in credentials)
        }

    def _prefetch_keys(self) -> dict[str, tuple[str, dict | None]]:
        return SyncAPIKeyService(self.session).credentials(_PREFETCH_KEYS)

    def _infostealer_names(self) -> ProviderResult | None:
        if not infostealer.lookups_enabled(self.session):
            return None
        names = infostealer.hosts(self.session, self.ctx.target_id)
        if not names:
            return None
        result = ProviderResult(
            source=SubdomainSource.HUDSON_ROCK, subdomains=names, raw_count=len(names)
        )
        self._report_provider(result)
        return result

    def _select_providers(self, cfg: SubdomainConfig) -> list[type[SubdomainProvider]]:
        names = list(dict.fromkeys(cfg.enabled_sources))
        if cfg.tls_discovery and "tlsx" not in names:
            names.append("tlsx")
        passive = self.ctx.resolved.intensity == Intensity.PASSIVE.value
        selected: list[type[SubdomainProvider]] = []
        for name in names:
            provider = PASSIVE_PROVIDERS.get(name)
            if provider is None:
                logger.warning("unknown subdomain provider '%s', skipping", name)
                continue
            if provider in selected:
                continue
            if passive and provider.touches_target:
                self._report_provider(
                    self._skipped(
                        provider.source, "a passive scan does not connect to the target"
                    ),
                )
                continue
            selected.append(provider)
        return selected

    def _run_providers(
        self,
        provider_classes: list[type[SubdomainProvider]],
        pctx: ProviderContext,
        on_result: Callable[[ProviderResult], None] | None = None,
    ) -> list[ProviderResult]:
        if not provider_classes:
            return []
        results: list[ProviderResult] = []
        workers = min(_MAX_CONCURRENCY, len(provider_classes))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(cls(pctx).run): cls for cls in provider_classes}
            for future in as_completed(futures):
                result = future.result()
                results.append(result)
                self._report_provider(result)
                if on_result is not None:
                    on_result(result)
        return results

    def _report_provider(self, result: ProviderResult) -> None:
        source = result.source.value
        if result.skipped:
            message = f"{source} skipped. {result.skip_reason}"
        elif result.error:
            message = f"{source} failed. {result.error}"
        else:
            message = f"{source} found {result.raw_count} hosts"
            if result.note:
                message += f", {result.note}"
        self.emit_progress(message, source=source)

    def _client(self) -> DnsxClient | None:
        threads = min(
            max(self.transport.threads, _MIN_RESOLVE_THREADS), _MAX_RESOLVE_THREADS
        )
        try:
            return DnsxClient(
                timeout=max(120, tool_timeout(self.ctx.resolved.intensity)),
                threads=threads,
                query_timeout=self.transport.timeout,
                recorder=self.ctx.recorder,
                extra_args=self.ctx.resolved.tool_args("dnsx"),
            )
        except DnsxError:
            logger.warning("dnsx unavailable, storing subdomains without resolution")
            return None

    @staticmethod
    def _record(rec: dict) -> tuple[str, dict] | None:
        host = (rec.get("host") or "").strip().lower().rstrip(".")
        if not host:
            return None
        ips = [str(x) for x in [*(rec.get("a") or []), *(rec.get("aaaa") or [])]]
        cname_list = rec.get("cname") or []
        cname = str(cname_list[0]) if cname_list else None
        return host, {
            "ips": ips,
            "cname": cname,
            "active": bool(ips) or bool(cname),
        }

    def _run_batch(
        self, client: DnsxClient, names: list[str]
    ) -> tuple[dict[str, dict], bool]:
        out: dict[str, dict] = {}
        with client.stream_query(
            names,
            record_types=["a", "aaaa", "cname"],
            idle_timeout=DNS_IDLE_TIMEOUT,
        ) as stream:
            for rec in stream.records:
                parsed = self._record(rec)
                if parsed is not None:
                    out[parsed[0]] = parsed[1]
                self._check_abort()
        return out, stream.timed_out

    def _resolve(
        self,
        names: list[str],
        wildcard: _Wildcard | None = None,
    ) -> _Resolution:
        state = _Resolution(submitted=len(names))
        if not names:
            return state
        client = self._client()
        if client is None:
            state.unavailable = True
            return state

        shuffled = list(names)
        random.Random(_SHUFFLE_SEED).shuffle(shuffled)  # noqa: S311
        size = DNS_BATCH_SIZE
        batches = [
            _Batch(names=shuffled[i : i + size]) for i in range(0, len(shuffled), size)
        ]
        state.batches = len(batches)

        for done, (batch, (records, stalled)) in enumerate(
            self._resolve_batches(client, batches), start=1
        ):
            state.records.update(records)
            batch.answered = len(records)
            batch.stalled = stalled
            wrote = 0.0
            if wildcard is not None:
                started = time.monotonic()
                self._write_resolution(records, wildcard)
                wrote = time.monotonic() - started
            note = (
                f"resolved {state.answered:,}/{len(names):,} names, "
                f"batch {done}/{len(batches)}, {batch.seconds:.0f}s dns"
            )
            if wrote >= _SLOW_WRITE_SECONDS:
                note += f", {wrote:.0f}s write"
            if stalled:
                note += ", stopped on silence"
            self.emit_progress(note)

        self._retry_degraded(client, batches, state)
        self._retry_silent(client, names, state, wildcard)
        return state

    def _resolve_batches(self, client: DnsxClient, batches: list[_Batch]):
        for batch in batches:
            started = time.monotonic()
            answered = self._run_batch(client, batch.names)
            batch.seconds = time.monotonic() - started
            yield batch, answered

    def _retry_degraded(
        self,
        client: DnsxClient,
        batches: list[_Batch],
        state: _Resolution,
    ) -> None:
        """Resolve again any batch far below its peers."""
        healthy = [b.rate for b in batches if not b.stalled]
        floor = (
            statistics.median(healthy) * _DEGRADED_RATIO
            if len(healthy) >= _MIN_BATCHES_FOR_MEDIAN
            else 0.0
        )
        suspect = [b for b in batches if b.stalled or b.rate < floor]
        if not suspect:
            return
        self.emit_progress(f"re-resolving {len(suspect)} degraded batches")
        retries = [
            (batch, [n for n in batch.names if n not in state.records])
            for batch in suspect
        ]
        retries = [(batch, pending) for batch, pending in retries if pending]
        for batch, pending in retries:
            records, stalled = self._run_batch(client, pending)
            batch.stalled = stalled
            state.records.update(records)
            batch.answered += len(records)
        state.stalled = sum(1 for b in batches if b.stalled)
        state.degraded = sum(
            1 for b in batches if not b.stalled and floor and b.rate < floor
        )

    def _retry_silent(
        self,
        client: DnsxClient,
        names: list[str],
        state: _Resolution,
        wildcard: _Wildcard | None,
    ) -> None:
        size = DNS_BATCH_SIZE
        for _ in range(_SILENCE_PASSES):
            pending = [n for n in names if n not in state.records]
            if not pending:
                return
            self.emit_progress(f"re-resolving {len(pending):,} unanswered names")
            found = 0
            for start in range(0, len(pending), size):
                self._check_abort()
                records, _stalled = self._run_batch(
                    client, pending[start : start + size]
                )
                state.records.update(records)
                found += len(records)
                if wildcard is not None:
                    self._write_resolution(records, wildcard)
            state.recovered += found
            state.still_dropping = bool(found)
            if not found:
                return

    def _clear_once(self) -> None:
        """Drop the previous attempt's rows except seeded ones."""
        if self._cleared:
            return
        seeded = or_(
            *[
                cast(Subdomain.sources, JSONB).contains([source])
                for source in SEED_SOURCES
            ]
        )
        doomed = (Subdomain.scan_id == self.ctx.scan_id, not_(seeded))
        self.session.execute(
            delete(InterestSignal).where(
                InterestSignal.scan_id == self.ctx.scan_id,
                InterestSignal.subdomain_id.in_(select(Subdomain.id).where(*doomed)),
            )
        )
        self.session.execute(delete(Subdomain).where(*doomed))
        self._cleared = True

    def _write_names(self, merged: dict[str, set[str]]) -> int:
        """Upsert what is known so far, each name carrying every source seen for it yet."""
        fresh: dict[str, set[str]] = {}
        for name, sources in merged.items():
            known = self._written.get(name)
            union = set(sources) if known is None else known | sources
            if known is not None and union == known:
                continue
            fresh[name] = union
        if not fresh:
            return 0
        self._clear_once()
        excluded_patterns = self.ctx.resolved.excluded_subdomains
        now = utc_now()
        rows = [
            {
                "id": uuid.uuid4(),
                "scan_id": self.ctx.scan_id,
                "target_id": self.ctx.target_id,
                "project_id": self.ctx.project_id,
                "name": name,
                "sources": sorted(sources),
                "resolved_ips": [],
                "tech": [],
                "interest_kinds": [],
                "is_excluded": matches_any(name, excluded_patterns),
                "discovered_at": now,
                "created_at": now,
            }
            for name, sources in sorted(fresh.items())
        ]
        for start in range(0, len(rows), _WRITE_BATCH):
            statement = insert(Subdomain).values(rows[start : start + _WRITE_BATCH])
            self.session.execute(
                statement.on_conflict_do_update(
                    constraint="uq_subdomain_scan_name",
                    set_={
                        "sources": statement.excluded.sources,
                        "is_excluded": statement.excluded.is_excluded,
                    },
                )
            )
        self.session.commit()
        self._written.update(fresh)
        self.publish_results(SurfaceDimension.WEB_ASSETS.value)
        return len(rows)

    def _write_resolution(self, records: dict[str, dict], wildcard: _Wildcard) -> int:
        """Apply one batch of answers to rows the name write already created."""
        rows = []
        for name, info in sorted(records.items()):
            if name not in self._written:
                continue
            ips = list(info.get("ips") or [])
            row = {
                "b_scan": self.ctx.scan_id,
                "b_name": name,
                "resolved_ips": ips,
                "cname": info.get("cname"),
                "is_active": bool(info.get("active", False)),
                "is_wildcard": wildcard.matches(info),
            }
            if self._resolved.get(name) == row:
                continue
            self._resolved[name] = dict(row)
            rows.append(row)
        if not rows:
            return 0
        for start in range(0, len(rows), _WRITE_BATCH):
            self.session.connection().execute(
                _RESOLUTION_UPDATE, rows[start : start + _WRITE_BATCH]
            )
        self.session.commit()
        self.publish_results(SurfaceDimension.WEB_ASSETS.value)
        return len(rows)

    def _persist(
        self,
        merged: dict[str, set[str]],
        resolution: dict[str, dict],
        wildcard: _Wildcard,
        excluded: set[str],
    ) -> tuple[int, set[str]]:
        """The reconciling write."""
        self._write_resolution(
            {n: info for n, info in resolution.items() if n not in excluded},
            wildcard,
        )
        active = 0
        ips_seen: set[str] = set()
        for name in merged:
            if name in excluded:
                continue
            info = resolution.get(name, {})
            if info.get("active"):
                active += 1
            ips_seen.update(info.get("ips", []))
        return active, ips_seen
