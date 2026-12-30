"""What the vulnerability scan did on the host a subject sits on."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from sqlalchemy import cast, func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.ask.source import Source
from app.services.finding_timeline import FindingTimelineService, Probe
from app.services.scan_surface import ScanSurfaceService
from shared.definitions.ask import MAX_SOFTWARE_CHECKS, AskPart, FactTone
from shared.definitions.scan_surface import (
    DROP_REASON_LABELS,
    TIER_LABELS,
    SurfaceClass,
    SurfaceState,
)
from shared.definitions.vulnerabilities import CoverageStatus, Scanner
from shared.models.scan import Scan
from shared.models.scan_surface import AssetSurface, ScanSurfaceItem
from shared.models.vuln_template import VulnTemplate
from shared.models.vulnerability import Vulnerability
from shared.utils.text import counted

MAX_PROBED_CHECKS = 25
NOT_RUN = "not_run"
COMPLETED = CoverageStatus.COMPLETED.value


@dataclass
class Checked:
    """The library checks for one CVE and what the run did with them here."""

    total: int = 0
    sent: list[str] = field(default_factory=list)
    fired: list[str] = field(default_factory=list)
    probed: int = 0

    @property
    def quiet(self) -> list[str]:
        return [check for check in self.sent if check not in self.fired]


async def handled(
    session: AsyncSession, scan_id: uuid.UUID, host: str | None, port: int | None = None
) -> AssetSurface | None:
    if not host:
        return None
    asset_id = await session.scalar(
        select(ScanSurfaceItem.http_asset_id)
        .where(
            ScanSurfaceItem.scan_id == scan_id,
            ScanSurfaceItem.host == host.lower(),
            ScanSurfaceItem.class_ == SurfaceClass.ROOT.value,
            ScanSurfaceItem.http_asset_id.isnot(None),
        )
        .order_by((ScanSurfaceItem.port == port).desc(), ScanSurfaceItem.port)
        .limit(1)
    )
    if asset_id is None:
        return None
    return await ScanSurfaceService(session).for_asset(scan_id, asset_id)


async def checked(
    session: AsyncSession,
    scan: Scan,
    *,
    cve: str,
    host: str | None,
    port: int | None,
) -> Checked | None:
    if not host:
        return None
    named = (
        cast(VulnTemplate.cve_ids, JSONB).has_key(cve),
        VulnTemplate.enabled.is_(True),
    )
    total = int(
        await session.scalar(
            select(func.count(func.distinct(VulnTemplate.template_id))).where(*named)
        )
        or 0
    )
    if not total:
        return Checked()
    found_here = (
        select(Vulnerability.id)
        .where(
            Vulnerability.scan_id == scan.id,
            Vulnerability.host == host,
            Vulnerability.template_id == VulnTemplate.template_id,
        )
        .exists()
    )
    rows = (
        await session.execute(
            select(VulnTemplate.template_id, VulnTemplate.tags)
            .where(*named)
            .order_by(found_here.desc(), VulnTemplate.template_id)
            .limit(MAX_PROBED_CHECKS)
        )
    ).all()
    tags = {check: list(found or []) for check, found in rows}
    probes = [
        Probe(Scanner.NUCLEI.value, host, port, check, found, None)
        for check, found in tags.items()
    ]
    sent = await FindingTimelineService(session).sent(scan, probes)
    ran = [probe.template_id for probe, done in zip(probes, sent, strict=True) if done]
    fired = (
        (
            await session.execute(
                select(Vulnerability.template_id)
                .where(
                    Vulnerability.scan_id == scan.id,
                    Vulnerability.host == host,
                    Vulnerability.template_id.in_(ran),
                )
                .distinct()
            )
        )
        .scalars()
        .all()
        if ran
        else []
    )
    return Checked(total=total, sent=ran, fired=list(fired), probed=len(probes))


def _outcome(stamp) -> str:
    return str(stamp or "").split("@", 1)[0] or NOT_RUN


def source(surface: AssetSurface | None, *, asset: bool = False) -> Source | None:
    if surface is None:
        return None
    others = max(0, surface.members - 1)
    tiers = {
        tier: _outcome(surface.tiers_done.get(tier)) for tier in surface.tiers_planned
    }
    out = Source(
        AskPart.TESTED.value,
        "tested",
        label="how the scan handled this host",
        recorded={
            "state": surface.state,
            "one_backend_with": others,
            "cluster_signals": surface.cluster_signals,
            "scanned_through_another_asset": surface.representative_id is not None,
            "drop_reason": DROP_REASON_LABELS.get(surface.drop_reason or ""),
            "check_tiers": {TIER_LABELS.get(t, t): o for t, o in tiers.items()},
        },
    )
    out.write("scanned through", surface.representative_value)
    out.write("scanner note", surface.note)
    unfinished = [TIER_LABELS.get(t, t) for t, o in tiers.items() if o != COMPLETED]
    if surface.state == SurfaceState.SCANNED.value:
        if asset:
            out.fact(
                FactTone.FOR,
                "All planned scan tiers completed",
                ", ".join(TIER_LABELS.get(t, t) for t in tiers) or None,
            )
    elif surface.state == SurfaceState.PARTIAL.value:
        out.fact(
            FactTone.UNKNOWN,
            "Partial scan coverage on this host",
            ", ".join(unfinished) or None,
        )
    elif surface.state == SurfaceState.COVERED.value:
        out.fact(FactTone.UNKNOWN, "Checked through an equivalent web asset")
    else:
        out.fact(
            FactTone.UNKNOWN,
            "Host not scanned for vulnerabilities",
            DROP_REASON_LABELS.get(surface.drop_reason or ""),
        )
    if others:
        out.fact(
            FactTone.FOR if asset else FactTone.UNKNOWN,
            f"One backend with {counted(others, 'other web asset')}",
            ", ".join(surface.cluster_signals) or None,
        )
    return out


def checks_source(found: Checked | None) -> Source | None:
    if found is None or not found.total:
        return None
    quiet = found.quiet
    out = Source(
        AskPart.TESTED.value,
        "checks_for_cve_on_this_host",
        recorded={
            "in_library": found.total,
            "completed_here": len(found.sent),
            "fired_here": len(found.fired),
            "completed_without_firing": quiet[:MAX_SOFTWARE_CHECKS],
            "checks_not_read": max(0, found.total - found.probed),
        },
    )
    if quiet and not found.fired:
        out.fact(
            FactTone.AGAINST,
            f"{counted(len(quiet), 'template')} for this CVE ran on this host without a match",
            ", ".join(quiet[:MAX_SOFTWARE_CHECKS]),
        )
    elif not found.sent and found.probed >= found.total:
        out.fact(
            FactTone.UNKNOWN,
            "No template for this CVE completed on this host",
            f"{counted(found.total, 'template')} in the library",
        )
    return out
