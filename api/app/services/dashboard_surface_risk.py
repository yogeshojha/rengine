from __future__ import annotations

from collections import defaultdict
from uuid import UUID

from sqlalchemy import and_, func, not_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.dashboard_overview import (
    VULNS,
    WEB,
    DashboardOverviewService,
    _act,
    vuln_scope,
)
from app.services.surface_scope import SurfaceScopeService
from app.services.target_scope import Targets
from shared.definitions.vulnerabilities import (
    ACTIONABLE_SEVERITIES,
    coerce_severity,
)
from shared.models.dashboard import DashboardSurfaceRisk, SurfaceRiskTarget
from shared.models.scan import Scan
from shared.models.subdomain import Subdomain
from shared.models.vulnerability import Vulnerability
from shared.services.asset_query import vuln_suppressed
from shared.services.asset_query.predicates import live
from shared.utils.datetime import utc_now


class SurfaceRiskService:
    """Live web assets against open findings, per target."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.overview = DashboardOverviewService(session)

    async def rows(
        self, project_id: UUID, scoped: Targets = None
    ) -> DashboardSurfaceRisk:
        targets, _ = await self.overview._targets(project_id, scoped)
        out = DashboardSurfaceRisk(targets_total=len(targets))
        if not targets:
            return out
        statuses, *_ = await self.overview._run_statuses(project_id, utc_now(), scoped)
        runs_by_target = await self.overview._runs(list(statuses))
        scans: dict[UUID, Scan] = {
            s.id: s for runs in runs_by_target.values() for s in runs
        }
        counts = await self.overview._counts(scans)
        ran, _ = await self.overview._ran(list(scans))
        vuln_covered = await self.overview._vuln_covered(list(scans))
        covered = self.overview._covered(runs_by_target, counts, ran, vuln_covered)
        web_cover = {tid: ids[0] for tid, ids in covered[WEB].items() if ids}
        vuln_cover = {tid: ids[0] for tid, ids in covered[VULNS].items() if ids}

        follow_ups = await SurfaceScopeService(self.session).follow_up_runs(
            project_id, vuln_cover
        )
        live_by_scan = await self._live(list(web_cover.values()))
        findings = await self._findings(vuln_scope(vuln_cover, scans, follow_ups))

        for t in targets:
            runs = runs_by_target.get(t.id)
            if not runs:
                continue
            latest = runs[0]
            web_id = web_cover.get(t.id)
            sev = findings["sev"].get(t.id, {})
            row = SurfaceRiskTarget(
                target_id=t.id,
                target_value=t.target_value,
                target_type=t.target_type.value,
                names=counts[WEB].get(web_id, (0, None))[0] if web_id else 0,
                live=live_by_scan.get(web_id, 0) if web_id else 0,
                findings=sum(sev.values()),
                actionable=sum(sev.get(s, 0) for s in ACTIONABLE_SEVERITIES),
                act=findings["act"].get(t.id, 0),
                kev=findings["kev"].get(t.id, 0),
                by_severity=sev,
                scan_id=latest.id,
                scan_status=latest.status,
                last_at=latest.completed_at or latest.started_at or latest.created_at,
            )
            out.rows.append(row)

        out.rows.sort(key=lambda r: (-r.findings, -r.live, r.target_value))
        out.scanned = len(out.rows)
        out.live = sum(r.live for r in out.rows)
        out.findings = sum(r.findings for r in out.rows)
        out.actionable = sum(r.actionable for r in out.rows)
        out.act = sum(r.act for r in out.rows)
        return out

    async def _live(self, scan_ids: list[UUID]) -> dict[UUID, int]:
        if not scan_ids:
            return {}
        result = await self.session.execute(
            select(Subdomain.scan_id, func.count())
            .where(Subdomain.scan_id.in_(scan_ids), live())
            .group_by(Subdomain.scan_id)
        )
        return {row[0]: int(row[1]) for row in result.all()}

    async def _findings(self, scan_ids: list[UUID]) -> dict[str, dict]:
        out: dict[str, dict] = {"sev": {}, "act": {}, "kev": {}}
        if not scan_ids:
            return out
        open_rows = and_(
            Vulnerability.scan_id.in_(scan_ids), not_(vuln_suppressed(scan_ids))
        )
        rows = await self.session.execute(
            select(Vulnerability.target_id, Vulnerability.severity, func.count())
            .where(open_rows)
            .group_by(Vulnerability.target_id, Vulnerability.severity)
        )
        sev: dict[UUID, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for target_id, severity, n in rows.all():
            sev[target_id][coerce_severity(severity)] += int(n)
        out["sev"] = {k: dict(v) for k, v in sev.items()}
        tiers = await self.session.execute(
            select(
                Vulnerability.target_id,
                func.count().filter(_act()),
                func.count().filter(Vulnerability.is_kev.is_(True)),
            )
            .where(open_rows)
            .group_by(Vulnerability.target_id)
        )
        for target_id, act, kev in tiers.all():
            out["act"][target_id] = int(act or 0)
            out["kev"][target_id] = int(kev or 0)
        return out
