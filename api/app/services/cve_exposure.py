"""One CVE across both findings dimensions, counted on the evidence ladder."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import cast, func, not_, select, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, defer

from app.services.surface_scope import SurfaceScopeService
from app.services.target_scope import Targets
from shared.definitions.evidence import (
    EVIDENCE_HELP,
    EVIDENCE_LABELS,
    EVIDENCE_ORDER,
    EVIDENCE_RANK,
    Evidence,
    evidence_rank,
)
from shared.definitions.software import CAVEAT_LABELS
from shared.definitions.surface import SurfaceDimension
from shared.definitions.threat_intel import exploit_band
from shared.definitions.vulnerabilities import (
    SEVERITY_RANK,
    SUPPRESSED_STATES,
    VulnState,
)
from shared.models.cve_exposure import (
    CveExposure,
    CveIndex,
    CveIndexRow,
    CveLadderStep,
    CveLocation,
    CveTargetRow,
)
from shared.models.software import CveRecord, NvdCpeMatch, NvdCve, SoftwareCve
from shared.models.target import Target
from shared.models.threat_intel import EpssScore, KevEntry
from shared.models.vulnerability import Vulnerability, VulnerabilityTriage
from shared.services.asset_query import (
    NO_JIT,
    QueryScope,
    lead_cache,
    vuln_corroborated_ids,
    vuln_evidence,
    vuln_suppressed,
)
from shared.utils.datetime import utc_now

MAX_LOCATIONS = 500
_STATED_FIELDS = (
    "severity",
    "cvss_score",
    "cvss_vector",
    "description",
    "published_at",
)
MAX_INDEX_ROWS = 200
DEFAULT_PAGE_SIZE = 50
_DEFERRED = (
    Vulnerability.request,
    Vulnerability.response,
    Vulnerability.curl_command,
    Vulnerability.interaction,
)

_AGG = """
WITH sw AS (
    SELECT cve, target_id, coalesce(host, ip) AS asset, discovered_at, severity,
           cvss_score, epss_score, is_kev, kev_ransomware, exploit_score, evidence
      FROM software_cves
     WHERE scan_id = ANY(:software_scans)
), vu AS (
    SELECT c.value AS cve, v.target_id, coalesce(v.host, v.ip) AS asset, v.discovered_at,
           v.severity, v.cvss_score, v.epss_score, v.is_kev, v.kev_ransomware,
           v.exploit_score, v.evidence
      FROM vulnerabilities v, jsonb_array_elements_text(v.cve_ids::jsonb) c
     WHERE v.scan_id = ANY(:finding_scans)
       AND NOT EXISTS (
           SELECT 1 FROM vulnerability_triage t
            WHERE t.target_id = v.target_id AND t.fingerprint = v.fingerprint
              AND t.state = ANY(:suppressed))
), rows AS (
    SELECT 's' AS src, * FROM sw
    UNION ALL
    SELECT 'v' AS src, * FROM vu
), agg AS (
    SELECT r.cve,
           count(DISTINCT r.asset) AS assets,
           count(DISTINCT r.target_id) AS targets,
           count(*) FILTER (WHERE r.src = 's') AS software,
           count(*) FILTER (WHERE r.src = 'v') AS findings,
           bool_or(r.is_kev) AS is_kev,
           bool_or(r.kev_ransomware) AS kev_ransomware,
           max(r.exploit_score) AS exploit_score,
           max(r.cvss_score) AS cvss_score,
           max(r.epss_score) AS epss_score,
           min(r.discovered_at) AS first_seen,
           coalesce(max(n.severity), max(d.severity), {sev_label}) AS severity,
           {ev_label} AS top_evidence
      FROM rows r
      LEFT JOIN nvd_cves n ON n.cve = r.cve
      LEFT JOIN cve_records d ON d.cve = r.cve
     WHERE (:needle = '' OR r.cve ILIKE :needle)
     GROUP BY r.cve
)
"""

_SORTS: dict[str, str] = {
    "rank": "is_kev {dir}, exploit_score {dir}, cvss_score {dir} NULLS LAST, assets {dir}",
    "cve": "cve {dir}",
    "severity": "severity_rank {adir}, cvss_score {dir} NULLS LAST",
    "cvss": "cvss_score {dir} NULLS LAST",
    "epss": "epss_score {dir} NULLS LAST",
    "assets": "assets {dir}",
    "targets": "targets {dir}",
    "first_seen": "first_seen {dir} NULLS LAST",
}

_FILTERS: dict[str, str] = {
    "kev": "is_kev",
    "ransomware": "kev_ransomware",
}

_FACETS = """(SELECT json_object_agg(coalesce(severity, ''), n)
   FROM (SELECT severity, count(*) AS n FROM agg WHERE {where} GROUP BY severity) f
) AS facets"""

_PAST_END = """{agg}
SELECT (SELECT count(*) FROM agg WHERE {where}) AS matched, {facets}"""

_INDEX_TOTAL = """
SELECT count(DISTINCT cve) FROM (
    SELECT cve FROM software_cves WHERE scan_id = ANY(:software_scans)
    UNION ALL
    SELECT c.value FROM vulnerabilities v, jsonb_array_elements_text(v.cve_ids::jsonb) c
     WHERE v.scan_id = ANY(:finding_scans)
       AND NOT EXISTS (
           SELECT 1 FROM vulnerability_triage t
            WHERE t.target_id = v.target_id AND t.fingerprint = v.fingerprint
              AND t.state = ANY(:suppressed))
) x WHERE (:needle = '' OR cve ILIKE :needle)
"""


_ONE = """
WITH sw AS (
    SELECT target_id, coalesce(host, ip) AS asset, discovered_at,
           1 AS is_software, 0 AS is_finding
      FROM software_cves
     WHERE scan_id = ANY(:software_scans) AND cve = :cve
), vu AS (
    SELECT v.target_id, coalesce(v.host, v.ip) AS asset, v.discovered_at,
           0 AS is_software, 1 AS is_finding
      FROM vulnerabilities v
     WHERE v.scan_id = ANY(:finding_scans)
       AND v.cve_ids::jsonb ? :cve
       AND NOT EXISTS (
           SELECT 1 FROM vulnerability_triage t
            WHERE t.target_id = v.target_id AND t.fingerprint = v.fingerprint
              AND t.state = ANY(:suppressed))
), rows AS (
    SELECT * FROM sw
    UNION ALL
    SELECT * FROM vu
)
SELECT target_id,
       count(*) AS locations,
       count(DISTINCT asset) AS assets,
       sum(is_software) AS software,
       sum(is_finding) AS findings,
       min(discovered_at) AS first_seen
  FROM rows
 GROUP BY GROUPING SETS ((), (target_id))
"""


def _case(ranks: dict[str, int], column: str) -> str:
    arms = " ".join(f"WHEN '{k}' THEN {v}" for k, v in ranks.items())
    return f"(CASE {column} {arms} ELSE {len(ranks)} END)"


def _label(ranks: dict[str, int], expr: str) -> str:
    arms = " ".join(f"WHEN {v} THEN '{k}'" for k, v in ranks.items())
    return f"(CASE {expr} {arms} ELSE NULL END)"


_SEV_RANK = _case(SEVERITY_RANK, "r.severity")
_AGG_SQL = _AGG.format(
    sev_label=_label(SEVERITY_RANK, f"min({_SEV_RANK})"),
    ev_label=_label(EVIDENCE_RANK, f"max({_case(EVIDENCE_RANK, 'r.evidence')})"),
)


class CveExposureService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.scopes = SurfaceScopeService(session)

    async def _scopes(
        self, project_id: UUID, targets: Targets = None
    ) -> tuple[QueryScope, QueryScope]:
        software = await self.scopes.scope(
            project_id, SurfaceDimension.SOFTWARE.value, targets
        )
        findings = await self.scopes.scope(
            project_id, SurfaceDimension.VULNERABILITIES.value, targets
        )
        return software, findings

    async def _corpus_ready(self) -> bool:
        return bool(await self.session.scalar(select(NvdCpeMatch.cve).limit(1)))

    def _params(
        self, software: QueryScope, findings: QueryScope, q: str = ""
    ) -> dict[str, object]:
        return {
            "software_scans": [str(i) for i in software.ids],
            "finding_scans": [str(i) for i in findings.ids],
            "suppressed": list(SUPPRESSED_STATES),
            "needle": f"%{q.strip()}%" if q.strip() else "",
        }

    async def total(self, project_id: UUID) -> int:
        software, findings = await self._scopes(project_id)
        if not software and not findings:
            return 0
        await self.session.execute(text(NO_JIT))
        counted = await self.session.scalar(
            text(_INDEX_TOTAL), self._params(software, findings)
        )
        return int(counted or 0)

    async def index(
        self,
        project_id: UUID,
        q: str = "",
        *,
        page: int = 1,
        size: int = DEFAULT_PAGE_SIZE,
        sort: str = "rank",
        direction: str = "desc",
        severity: str | None = None,
        kev: bool = False,
        ransomware: bool = False,
        evidence: Sequence[str] = (),
    ) -> CveIndex:
        software, findings = await self._scopes(project_id)
        size = max(1, min(size, MAX_INDEX_ROWS))
        page = max(1, page)
        args = (q, page, size, sort, direction, severity, kev, ransomware, evidence)
        return await lead_cache.cached(
            self.session,
            name="cves:index",
            scans=tuple(dict.fromkeys((*software.ids, *findings.ids))),
            facets=lead_cache.fingerprint(project_id, *args),
            model=CveIndex,
            build=lambda: self._index(software, findings, *args),
            ttl=lead_cache.SEARCH_TTL_SECONDS,
        )

    async def _index(
        self,
        software: QueryScope,
        findings: QueryScope,
        q: str,
        page: int,
        size: int,
        sort: str,
        direction: str,
        severity: str | None,
        kev: bool,
        ransomware: bool,
        evidence: Sequence[str],
    ) -> CveIndex:
        params = self._params(software, findings, q)
        rungs = [e for e in evidence if e in EVIDENCE_RANK]

        where: list[str] = []
        if kev:
            where.append(_FILTERS["kev"])
        if ransomware:
            where.append(_FILTERS["ransomware"])
        if rungs:
            where.append("top_evidence = ANY(:evidence)")
            params["evidence"] = rungs
        facet_where = " AND ".join(where) or "true"
        if severity in SEVERITY_RANK:
            where.append("severity = :severity")
            params["severity"] = severity
        row_where = " AND ".join(where) or "true"

        desc = direction.lower() != "asc"
        order = _SORTS.get(sort, _SORTS["rank"]).format(
            dir="DESC" if desc else "ASC", adir="ASC" if desc else "DESC"
        )
        rank = _case(SEVERITY_RANK, "severity")
        facet_sql = _FACETS.format(where=facet_where)

        await self.session.execute(text(NO_JIT))
        rows = (
            await self.session.execute(
                text(
                    f"{_AGG_SQL}\nSELECT *, {rank} AS severity_rank,"
                    f" count(*) OVER () AS matched, {facet_sql}"
                    f"\n  FROM agg WHERE {row_where}"
                    f"\n ORDER BY {order}, cve LIMIT :size OFFSET :offset"
                ),
                {**params, "size": size, "offset": (page - 1) * size},
            )
        ).all()
        if rows:
            total, facets = int(rows[0].matched), rows[0].facets
        else:
            empty = (
                await self.session.execute(
                    text(
                        _PAST_END.format(
                            agg=_AGG_SQL, where=row_where, facets=facet_sql
                        )
                    ),
                    params,
                )
            ).one()
            total, facets = int(empty.matched or 0), empty.facets

        counts = dict.fromkeys(SEVERITY_RANK, 0)
        for key, n in (facets or {}).items():
            if key in counts:
                counts[key] = int(n or 0)
        return CveIndex(
            items=[
                CveIndexRow(
                    cve=r.cve,
                    severity=r.severity,
                    cvss_score=r.cvss_score,
                    epss_score=r.epss_score,
                    is_kev=bool(r.is_kev),
                    kev_ransomware=bool(r.kev_ransomware),
                    exploit_score=int(r.exploit_score or 0),
                    assets=int(r.assets or 0),
                    targets=int(r.targets or 0),
                    software=int(r.software or 0),
                    findings=int(r.findings or 0),
                    top_evidence=r.top_evidence or Evidence.INFERRED.value,
                    first_seen=r.first_seen,
                )
                for r in rows
            ],
            total=total,
            page=page,
            size=size,
            severity_counts=counts,
            matched=sum(counts.values()),
            software_scans=len(software.ids),
            finding_scans=len(findings.ids),
            corpus_ready=await self._corpus_ready(),
            generated_at=utc_now(),
        )

    async def exposure(
        self, project_id: UUID, cve: str, targets: Targets = None
    ) -> CveExposure:
        software, findings = await self._scopes(project_id, targets)
        out = CveExposure(
            cve=cve,
            software_scans=len(software.ids),
            finding_scans=len(findings.ids),
            corpus_ready=await self._corpus_ready(),
            generated_at=utc_now(),
        )
        await self._intel(out)
        await self.session.execute(text(NO_JIT))
        await self._rank(out, software, findings)

        software_rows = await self._software_rows(software, cve)
        finding_rows, suppressed = await self._finding_rows(findings, cve)
        out.suppressed = suppressed
        out.ladder = await self._ladder(software, findings, cve)
        out.software_rows = sum(step.software for step in out.ladder)
        out.finding_rows = sum(step.findings for step in out.ladder)

        locations = software_rows + finding_rows
        locations.sort(
            key=lambda x: (
                -evidence_rank(x.evidence),
                x.host or x.ip or "",
                x.port or 0,
            )
        )
        names = await self._targets(project_id)
        for loc in locations:
            loc.target_value = names.get(loc.target_id, (None, None))[0]
        out.locations = locations[:MAX_LOCATIONS]
        await self._counted(out, software, findings, names)
        return out

    async def _counted(
        self,
        out: CveExposure,
        software: QueryScope,
        findings: QueryScope,
        names: dict[UUID, tuple[str, str]],
    ) -> None:
        """Count every row the CVE holds."""
        rows = (
            await self.session.execute(
                text(_ONE), {**self._params(software, findings), "cve": out.cve}
            )
        ).all()
        by_target: list[CveTargetRow] = []
        for row in rows:
            if row.target_id is None:
                out.locations_total = int(row.locations or 0)
                out.assets = int(row.assets or 0)
                out.first_seen = row.first_seen
                continue
            value, kind = names.get(row.target_id, ("", ""))
            by_target.append(
                CveTargetRow(
                    target_id=row.target_id,
                    target_value=value,
                    target_type=kind,
                    assets=int(row.assets or 0),
                    software=int(row.software or 0),
                    findings=int(row.findings or 0),
                    first_seen=row.first_seen,
                )
            )
        out.by_target = sorted(
            by_target, key=lambda r: (-r.assets, -r.findings, r.target_value)
        )
        out.targets = len(out.by_target)

    async def _intel(self, out: CveExposure) -> None:
        nvd = await self.session.get(NvdCve, out.cve)
        for stated in (nvd, await self.session.get(CveRecord, out.cve)):
            if stated is None:
                continue
            out.known = True
            for name in _STATED_FIELDS:
                if getattr(out, name) is None:
                    setattr(out, name, getattr(stated, name))
        if nvd is not None:
            out.last_modified_at = nvd.last_modified_at
        epss = await self.session.get(EpssScore, out.cve)
        if epss is not None:
            out.epss_score = epss.score
            out.epss_percentile = epss.percentile
            out.band = exploit_band(epss.score)
        kev = await self.session.get(KevEntry, out.cve)
        if kev is not None:
            out.is_kev = True
            out.kev_ransomware = bool(kev.known_ransomware)
            out.kev_date_added = kev.date_added
            out.kev_due_date = kev.due_date
            out.kev_required_action = kev.required_action

    async def _rank(
        self, out: CveExposure, software: QueryScope, findings: QueryScope
    ) -> None:
        """The exploitation rank the feeds gave this CVE on the rows that carry it."""
        best: tuple[int, list[str]] = (0, [])
        if software.ids:
            row = (
                await self.session.execute(
                    select(SoftwareCve.exploit_score, SoftwareCve.intel_kinds)
                    .where(
                        software.match(SoftwareCve.scan_id), SoftwareCve.cve == out.cve
                    )
                    .order_by(SoftwareCve.exploit_score.desc())
                    .limit(1)
                )
            ).first()
            if row and int(row[0] or 0) >= best[0]:
                best = (int(row[0] or 0), list(row[1] or []))
        if findings.ids:
            row = (
                await self.session.execute(
                    select(Vulnerability.exploit_score, Vulnerability.intel_kinds)
                    .where(
                        findings.match(Vulnerability.scan_id),
                        cast(Vulnerability.cve_ids, JSONB).has_key(out.cve),
                    )
                    .order_by(Vulnerability.exploit_score.desc())
                    .limit(1)
                )
            ).first()
            if row and int(row[0] or 0) > best[0]:
                best = (int(row[0] or 0), list(row[1] or []))
        out.exploit_score, out.intel_kinds = best

    async def _ladder(
        self, software: QueryScope, findings: QueryScope, cve: str
    ) -> list[CveLadderStep]:
        by_software: dict[str, int] = {}
        if software.ids:
            rows = await self.session.execute(
                select(SoftwareCve.evidence, func.count())
                .where(software.match(SoftwareCve.scan_id), SoftwareCve.cve == cve)
                .group_by(SoftwareCve.evidence)
            )
            by_software = {k: int(n) for k, n in rows.all()}
        by_finding: dict[str, int] = {}
        if findings.ids:
            named = cast(Vulnerability.cve_ids, JSONB).has_key(cve)
            counts = [
                func.count().filter(vuln_evidence(findings, step)).label(step)
                for step in EVIDENCE_ORDER
                if step != Evidence.INFERRED.value
            ]
            row = (
                await self.session.execute(
                    select(*counts).where(
                        findings.match(Vulnerability.scan_id),
                        named,
                        not_(vuln_suppressed(findings)),
                    )
                )
            ).one()
            by_finding = {step: int(row._mapping[step] or 0) for step in row._mapping}
        return [
            CveLadderStep(
                evidence=step,
                label=EVIDENCE_LABELS[step],
                help=EVIDENCE_HELP[step],
                software=by_software.get(step, 0),
                findings=by_finding.get(step, 0),
                count=by_software.get(step, 0) + by_finding.get(step, 0),
            )
            for step in EVIDENCE_ORDER
        ]

    async def _software_rows(self, scope: QueryScope, cve: str) -> list[CveLocation]:
        if not scope.ids:
            return []
        rows = (
            (
                await self.session.execute(
                    select(SoftwareCve)
                    .where(scope.match(SoftwareCve.scan_id), SoftwareCve.cve == cve)
                    .order_by(SoftwareCve.host, SoftwareCve.ip, SoftwareCve.port)
                    .limit(MAX_LOCATIONS * 2)
                )
            )
            .scalars()
            .all()
        )
        return [
            CveLocation(
                dimension=SurfaceDimension.SOFTWARE.value,
                id=r.id,
                scan_id=r.scan_id,
                target_id=r.target_id,
                host=r.host,
                ip=r.ip,
                port=r.port,
                url=r.url,
                evidence=r.evidence,
                basis=f"{r.name} {r.version}",
                detail=r.cpe,
                severity=r.severity,
                confidence=r.confidence,
                caveats=[CAVEAT_LABELS.get(c, c) for c in (r.caveats or [])],
                discovered_at=r.discovered_at,
            )
            for r in rows
        ]

    async def _finding_rows(
        self, scope: QueryScope, cve: str
    ) -> tuple[list[CveLocation], int]:
        if not scope.ids:
            return [], 0
        named = cast(Vulnerability.cve_ids, JSONB).has_key(cve)
        suppressed = int(
            await self.session.scalar(
                select(func.count()).where(
                    scope.match(Vulnerability.scan_id), named, vuln_suppressed(scope)
                )
            )
            or 0
        )
        corroborated = vuln_corroborated_ids(scope).subquery("cve_corroborated")
        triage = aliased(VulnerabilityTriage)
        rows = (
            await self.session.execute(
                select(
                    Vulnerability,
                    corroborated.c.id.isnot(None).label("agreed"),
                    triage.state,
                )
                .options(*(defer(column) for column in _DEFERRED))
                .outerjoin(corroborated, corroborated.c.id == Vulnerability.id)
                .outerjoin(
                    triage,
                    (triage.target_id == Vulnerability.target_id)
                    & (triage.fingerprint == Vulnerability.fingerprint),
                )
                .where(
                    scope.match(Vulnerability.scan_id),
                    named,
                    not_(vuln_suppressed(scope)),
                )
                .order_by(Vulnerability.host, Vulnerability.matched_at)
                .limit(MAX_LOCATIONS * 2)
            )
        ).all()
        out = []
        for v, agreed, state in rows:
            if v.evidence == Evidence.PROVEN.value:
                evidence = Evidence.PROVEN.value
            elif agreed:
                evidence = Evidence.CROSS_CHECKED.value
            else:
                evidence = Evidence.OBSERVED.value
            out.append(
                CveLocation(
                    dimension=SurfaceDimension.VULNERABILITIES.value,
                    id=v.id,
                    scan_id=v.scan_id,
                    target_id=v.target_id,
                    host=v.host,
                    ip=v.ip,
                    port=v.port,
                    url=v.matched_at,
                    evidence=evidence,
                    basis=v.template_name,
                    detail=v.template_id,
                    severity=v.severity,
                    state=state or VulnState.OPEN.value,
                    discovered_at=v.discovered_at,
                )
            )
        return out, suppressed

    async def _targets(self, project_id: UUID) -> dict[UUID, tuple[str, str]]:
        rows = await self.session.execute(
            select(Target.id, Target.target_value, Target.target_type).where(
                Target.project_id == project_id
            )
        )
        return {
            row[0]: (row[1], str(getattr(row[2], "value", row[2]) or ""))
            for row in rows.all()
        }
