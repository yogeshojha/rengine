from __future__ import annotations

import uuid
from urllib.parse import urlsplit, urlunsplit

from sqlalchemy import select

from shared.definitions.scan_surface import Tier
from shared.models.vuln_template import VulnTemplate
from shared.services.scan_surface import (
    SurfaceItem,
    SurfacePlan,
    batches,
    by_origin,
    chunk,
    cost,
    wants_callback,
)
from shared.services.vuln_templates import (
    dast_predicate,
    exposure_selection,
    selection_predicate,
    under_base,
)
from stages.vulnerability_scan.scanners.base import ScannerResult
from stages.vulnerability_scan.scanners.nuclei import (
    WAF_RATE_DIVISOR,
    Job,
    NucleiScanner,
    _by_lane,
    _deadline,
    _resolve,
)

_REQUESTS_PER_INVOCATION = 100
_CALLBACK_REQUESTS = 2000
FUZZ_PARAM_FREQUENCY = 10


def dast_templates(session, cfg) -> list[VulnTemplate]:
    """The fuzzing checks the stage's settings select."""
    predicate = dast_predicate(cfg.severities, headless=cfg.headless)
    return list(session.execute(select(VulnTemplate).where(predicate)).scalars())


def exposure_templates(session, cfg) -> list[VulnTemplate]:
    """Exposure checks that probe a path under the input, the ones a directory changes."""
    selection = exposure_selection(cfg.severities)
    rows = session.execute(
        select(VulnTemplate).where(selection_predicate(selection))
    ).scalars()
    return [row for row in rows if under_base(row)]


class NucleiDastScanner(NucleiScanner):
    honeypot_threshold = 0
    evidence_recovery = 0
    fuzz_param_frequency = FUZZ_PARAM_FREQUENCY

    def run(self) -> ScannerResult:
        ctx = self.ctx
        ok, reason = self.availability()
        if not ok:
            return self.skipped(reason or "scanner unavailable")
        plan: SurfacePlan = ctx.surface
        if not (plan.requests or plan.bases):
            return self.skipped("This scan found no request to fuzz.")

        fuzz_rows, unheard = self._selectable(dast_templates(ctx.session, ctx.cfg))
        exposure_rows: list = []
        if plan.bases:
            exposure_rows, skipped = self._selectable(
                exposure_templates(ctx.session, ctx.cfg)
            )
            unheard += skipped
        fuzz = _resolve(fuzz_rows)
        exposure = _resolve(exposure_rows)
        lanes = (
            self._schedule_requests(plan, fuzz, exposure)
            if fuzz.paths or exposure.paths
            else {}
        )
        if not any(lanes.values()):
            if unheard and not fuzz_rows and not exposure_rows:
                return self.skipped(
                    f"Every check in the selection needs a callback. {self._off_reason()}"
                )
            if not fuzz.paths and not exposure.paths:
                return self.skipped(
                    "No fuzzing check in the library matches this plan."
                )
            return self.skipped("No fuzzing check applies to what this scan found.")

        result = ScannerResult()
        self._deadline = (
            ctx.deadline if ctx.deadline is not None else _deadline(ctx.cfg.max_minutes)
        )
        self._fuzzing = set(fuzz.files(fuzz.rows))
        library = fuzz if fuzz.paths else exposure
        library.rows = [*fuzz.rows, *exposure.rows]
        library.paths = {**fuzz.paths, **exposure.paths}
        self._run_lanes(lanes, library, result)
        self._replay(plan, library, result)
        self._note_callbacks(result.coverage)
        if unheard:
            result.coverage.append(self._unheard_row(unheard))
        return result

    def _schedule_requests(
        self, plan: SurfacePlan, fuzz, exposure
    ) -> dict[str, list[Job]]:
        rates = self._rates(plan)
        lanes: dict[str, list[Job]] = {}
        counter: dict[str, int] = {}

        def _push(job: Job) -> None:
            counter[job.lane] = counter.get(job.lane, 0) + 1
            job.batch = counter[job.lane]
            lanes.setdefault(job.lane, []).append(job)

        def _jobs(tier, groups, files, *, dast=False, oast=False) -> None:
            for lane, items in groups:
                _push(
                    Job(
                        tier=tier,
                        lane=lane,
                        batch=0,
                        items=items,
                        templates=files,
                        rate=rates[lane],
                        dast=dast,
                        oast=oast,
                    )
                )

        fuzz_plain, fuzz_called = _by_callback(fuzz.rows)
        exposure_plain, exposure_called = _by_callback(exposure.rows)
        requests = {
            lane: [i for g in by_origin(wanted) for i in g]
            for lane, wanted in _by_lane(plan.requests, WAF_RATE_DIVISOR).items()
        }
        bases = _by_lane(plan.bases, WAF_RATE_DIVISOR)

        if files := fuzz.files(fuzz_plain):
            groups = [
                (lane, items)
                for lane, wanted in requests.items()
                for items in chunk(wanted, _REQUESTS_PER_INVOCATION)
            ]
            _jobs(Tier.DAST.value, groups, files, dast=True)
        if files := exposure.files(exposure_plain):
            per_host = cost(exposure_plain)
            groups = [
                (lane, items)
                for lane, wanted in bases.items()
                for items in batches(wanted, per_host, rates[lane])
            ]
            _jobs(Tier.BASES.value, groups, files)
        if files := fuzz.files(fuzz_called):
            groups = [
                (lane, items)
                for lane, wanted in requests.items()
                for items in chunk(wanted, _CALLBACK_REQUESTS)
            ]
            _jobs(Tier.OAST.value, groups, files, dast=True, oast=True)
        if files := exposure.files(exposure_called):
            _jobs(Tier.OAST.value, list(bases.items()), files, oast=True)
        self._plan_scheduled(plan, lanes)
        return lanes

    def _plan_scheduled(self, plan: SurfacePlan, lanes: dict[str, list[Job]]) -> None:
        """Each request and directory plans the tiers of the jobs that carry it."""
        carried: dict[uuid.UUID, list[str]] = {}
        for jobs in lanes.values():
            for job in jobs:
                for item in job.items:
                    tiers = carried.setdefault(item.id, [])
                    if job.tier not in tiers:
                        tiers.append(job.tier)
        changed: dict[tuple[str, ...], list[uuid.UUID]] = {}
        for item in [*plan.requests, *plan.bases]:
            tiers = carried.get(item.id)
            if tiers and tiers != item.tiers_planned:
                item.tiers_planned = list(tiers)
                changed.setdefault(tuple(tiers), []).append(item.id)
        for tiers, ids in changed.items():
            self.ctx.plan(ids, list(tiers))

    @staticmethod
    def _replay_targets(
        plan: SurfacePlan, root: str, locator: str | None
    ) -> list[tuple[SurfaceItem, str]]:
        """The same request on each web asset the origin stands for."""
        url = locator or ""
        if "://" not in url:
            return []
        parsed = urlsplit(url)
        out: list[tuple[SurfaceItem, str]] = []
        for member in plan.members_of(root):
            netloc = urlsplit(member.value).netloc
            target = urlunsplit((parsed.scheme, netloc, parsed.path, parsed.query, ""))
            out.append((member, target))
        return out


def _by_callback(rows: list) -> tuple[list, list]:
    """The checks that need no callback, then the ones that wait for one."""
    return (
        [row for row in rows if not wants_callback(row)],
        [row for row in rows if wants_callback(row)],
    )


__all__ = ["NucleiDastScanner", "dast_templates", "exposure_templates"]
