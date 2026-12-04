from collections import defaultdict
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import Select, cast, func, not_, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession

from app.services import scan_deltas as stored_deltas
from app.services.scan import ScanService
from app.services.surface_scope import TABLES
from shared.definitions.ports import SENSITIVE_PORTS
from shared.definitions.surface import (
    SURFACE_LABELS,
    SURFACE_ORDER,
    SurfaceDimension,
)
from shared.definitions.vulnerabilities import (
    ACTIONABLE_SEVERITIES,
    SEVERITY_LABELS,
    SEVERITY_ORDER,
    Severity,
    coerce_severity,
)
from shared.enums.scan import SCAN_LIVE_STATUSES, ScanActivityStatus, ScanStatus
from shared.enums.scan_schedule import ScheduleStatus
from shared.models.port import Port
from shared.models.scan import Scan
from shared.models.scan_activity import ScanActivity
from shared.models.scan_schedule import ScanSchedule
from shared.models.subdomain import Subdomain
from shared.models.target_summary import (
    SurfaceMetric,
    TargetMonitoring,
    TargetRisk,
    TargetSummaryRead,
)
from shared.models.vulnerability import SeverityCount, Vulnerability
from shared.services import new_checks, scan_deltas
from shared.services.asset_query import lead_cache, vuln_suppressed
from shared.services.project_access import ProjectSet
from shared.services.scan_scope import census_only, covering_stages, covers
from shared.services.schedule_timing import describe_schedule

_MAX_RUNS = 25


class _Inventory(BaseModel):
    total: int


_STARTED = func.coalesce(Scan.started_at, Scan.created_at)


class TargetSummaryService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.scans = ScanService(session)

    async def summary(
        self, target_id: UUID, project_id: UUID, access: ProjectSet
    ) -> TargetSummaryRead:
        recent = await self._runs(target_id, project_id)
        summary = TargetSummaryRead(target_id=target_id)
        if not recent:
            await self._monitored(summary, target_id, project_id)
            return summary

        await self._totals(summary, target_id, project_id)
        latest = await self.scans.get(recent[0].id, project_id, access)
        summary.latest_scan = latest

        counts = await self._counts(recent)
        covered = await self._covered(recent, counts)
        summary.surface = self._surface(recent, covered, counts, latest)

        vuln_scan = _pick(recent, covered[SurfaceDimension.VULNERABILITIES.value])
        if vuln_scan is not None:
            summary.risk = await self._risk(vuln_scan)
        service_scan = _pick(recent, covered[SurfaceDimension.SERVICES.value])
        if service_scan is not None:
            summary.sensitive_services = await self._sensitive(service_scan.id)

        summary.inventory_total = await self._inventory(target_id, recent)
        await self._monitored(summary, target_id, project_id)
        return summary

    @staticmethod
    def _census(target_id: UUID, project_id: UUID) -> tuple:
        return (
            Scan.target_id == target_id,
            Scan.project_id == project_id,
            census_only(),
        )

    async def _runs(self, target_id: UUID, project_id: UUID) -> list[Scan]:
        result = await self.session.execute(
            select(Scan)
            .where(*self._census(target_id, project_id))
            .order_by(_STARTED.desc())
            .limit(_MAX_RUNS)
        )
        return list(result.scalars().all())

    async def _totals(
        self, summary: TargetSummaryRead, target_id: UUID, project_id: UUID
    ) -> None:
        census = self._census(target_id, project_id)
        n = func.count()
        total, running, failed, first = (
            await self.session.execute(
                select(
                    n,
                    n.filter(Scan.status.in_(SCAN_LIVE_STATUSES)),
                    n.filter(Scan.status == ScanStatus.FAILED.value),
                    func.min(_STARTED),
                ).where(*census)
            )
        ).one()
        summary.scans_total = int(total or 0)
        summary.scans_running = int(running or 0)
        summary.scans_failed = int(failed or 0)
        summary.first_scan_at = first
        summary.last_completed_at = await self.session.scalar(
            select(Scan.completed_at)
            .where(*census, Scan.status == ScanStatus.COMPLETED.value)
            .order_by(_STARTED.desc())
            .limit(1)
        )

    async def _counts(self, runs: list[Scan]) -> dict[str, dict[UUID, int]]:
        """Rows this target's scans hold, per dimension."""
        ids = [r.id for r in runs]
        out: dict[str, dict[UUID, int]] = {}
        for key, model in TABLES.items():
            if key in scan_deltas.FIRST_SEEN:
                out[key] = await stored_deltas.held(self.session, key, ids)
                continue
            query: Select = (
                select(model.scan_id, func.count())
                .where(model.scan_id.in_(ids))
                .group_by(model.scan_id)
            )
            if key == SurfaceDimension.VULNERABILITIES.value:
                query = query.where(not_(vuln_suppressed(ids[0])))
            result = await self.session.execute(query)
            out[key] = {row[0]: row[1] for row in result.all()}
        return out

    async def _covered(
        self, runs: list[Scan], counts: dict[str, dict[UUID, int]]
    ) -> dict[str, list[UUID]]:
        """Per dimension, the scans that ran it or hold its rows, newest first."""
        ids = [r.id for r in runs]
        result = await self.session.execute(
            select(ScanActivity.scan_id, ScanActivity.name).where(
                ScanActivity.scan_id.in_(ids),
                ScanActivity.status == ScanActivityStatus.SUCCESS.value,
            )
        )
        ran: dict[UUID, set[str]] = defaultdict(set)
        for scan_id, name in result.all():
            ran[scan_id].add(name)

        vuln = SurfaceDimension.VULNERABILITIES.value
        vuln_covered = set(
            (
                await self.session.execute(
                    select(Scan.id).where(Scan.id.in_(ids), covers(Vulnerability, vuln))
                )
            ).scalars()
        )
        by_dimension = covering_stages()
        out = {
            key: [
                r.id
                for r in runs
                if (ran[r.id] & names) or counts[key].get(r.id, 0) > 0
            ]
            for key, names in by_dimension.items()
        }
        out[vuln] = [r.id for r in runs if r.id in vuln_covered]
        return out

    def _surface(
        self,
        runs: list[Scan],
        covered: dict[str, list[UUID]],
        counts: dict[str, dict[UUID, int]],
        latest,
    ) -> list[SurfaceMetric]:
        by_id = {r.id: r for r in runs}
        metrics: list[SurfaceMetric] = []
        for key in SURFACE_ORDER:
            metric = SurfaceMetric(key=key, label=SURFACE_LABELS[key])
            scan_ids = covered[key][:2]
            if scan_ids:
                scan = by_id[scan_ids[0]]
                metric.covered = True
                metric.value = counts[key].get(scan.id, 0)
                metric.scan_id = scan.id
                metric.scan_status = scan.status
                metric.observed_at = _started(scan)
                metric.current = scan.id == runs[0].id
                if len(scan_ids) > 1:
                    metric.previous = counts[key].get(scan_ids[1], 0)
                    metric.delta = metric.value - metric.previous
            if (
                key == SurfaceDimension.WEB_ASSETS.value
                and latest is not None
                and metric.scan_id == latest.id
                and len(scan_ids) > 1
            ):
                metric.added = latest.new_subdomains
                metric.gone = latest.gone_subdomains
            metrics.append(metric)
        return metrics

    async def _risk(self, scan: Scan) -> TargetRisk:
        hidden = vuln_suppressed(scan.id)
        n = func.count()
        result = await self.session.execute(
            select(
                Vulnerability.severity,
                n.filter(not_(hidden)),
                n.filter(hidden),
                n.filter(Vulnerability.is_kev.is_(True), not_(hidden)),
            )
            .where(Vulnerability.scan_id == scan.id)
            .group_by(Vulnerability.severity)
        )
        tally: dict[str, int] = defaultdict(int)
        suppressed = kev = 0
        for severity, shown, hid, known in result.all():
            if shown:
                tally[coerce_severity(severity)] += shown
            suppressed += hid
            kev += known
        return TargetRisk(
            scan_id=scan.id,
            observed_at=_started(scan),
            total=sum(tally.values()),
            actionable=sum(tally[s] for s in ACTIONABLE_SEVERITIES),
            kev=int(kev or 0),
            suppressed=int(suppressed or 0),
            by_severity=[
                SeverityCount(
                    severity=s, label=SEVERITY_LABELS[s], count=tally.get(s, 0)
                )
                for s in SEVERITY_ORDER
                if tally.get(s, 0) > 0 or s != Severity.UNKNOWN.value
            ],
        )

    async def _sensitive(self, scan_id: UUID) -> int:
        value = await self.session.scalar(
            select(func.count())
            .select_from(Port)
            .where(Port.scan_id == scan_id, Port.number.in_(SENSITIVE_PORTS))
        )
        return int(value or 0)

    async def _inventory(self, target_id: UUID, runs: list[Scan]) -> int:
        held = await self.session.scalar(
            select(func.count()).select_from(Scan).where(Scan.target_id == target_id)
        )

        async def build() -> _Inventory:
            total = await self.session.scalar(
                select(func.count(func.distinct(Subdomain.name))).where(
                    Subdomain.target_id == target_id
                )
            )
            return _Inventory(total=int(total or 0))

        cached = await lead_cache.cached(
            self.session,
            name="target_inventory",
            scans=tuple(r.id for r in runs),
            facets=f"{target_id}|{held}",
            model=_Inventory,
            build=build,
        )
        return cached.total

    async def _monitored(
        self, summary: TargetSummaryRead, target_id: UUID, project_id: UUID
    ) -> None:
        summary.monitoring = await self._monitoring(target_id, project_id)
        summary.new_checks_refused = await self.session.run_sync(
            lambda s: new_checks.monitoring_refusal(s, target_id)
        )

    async def _monitoring(
        self, target_id: UUID, project_id: UUID
    ) -> TargetMonitoring | None:
        result = await self.session.execute(
            select(ScanSchedule)
            .where(
                ScanSchedule.project_id == project_id,
                ScanSchedule.status == ScheduleStatus.ACTIVE.value,
                cast(ScanSchedule.target_ids, JSONB).contains([str(target_id)]),
            )
            .order_by(ScanSchedule.next_run_at.asc().nullslast())
            .limit(1)
        )
        schedule = result.scalar_one_or_none()
        if schedule is None:
            return None
        return TargetMonitoring(
            cadence=describe_schedule(schedule),
            next_run_at=schedule.next_run_at,
        )


def _started(scan: Scan) -> datetime:
    return scan.started_at or scan.created_at


def _pick(runs: list[Scan], scan_ids: list[UUID]) -> Scan | None:
    if not scan_ids:
        return None
    return next((r for r in runs if r.id == scan_ids[0]), None)
