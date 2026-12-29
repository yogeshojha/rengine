"""One CVE, ranked from the local EPSS and KEV feeds and the provider cache."""

from __future__ import annotations

from pydantic import Field, field_validator

from shared.definitions.threat_intel import FEEDS_BY_KIND, FeedKind
from shared.definitions.toolbox import (
    MAX_INPUT_LENGTH,
    Pivot,
    Tone,
    ToolExecution,
    ToolGroup,
)
from shared.definitions.vulnerabilities import CVE_ID, EPSS_HIGH, Severity
from shared.models.threat_intel import CveIntel, EpssScore, KevEntry
from shared.services.threat_intel import missing_feeds
from toolbox import estate
from toolbox.base import (
    Tool,
    ToolContext,
    ToolInput,
    ToolOutcome,
    cell,
    code,
    fact,
    facts,
    glyph,
    hero,
    mark,
    meter,
    metric,
    note,
    table,
    tag,
    tags,
)

MAX_POCS = 12

_SEVERITY_TONE = {
    Severity.CRITICAL.value: Tone.CRITICAL.value,
    Severity.HIGH.value: Tone.CRITICAL.value,
    Severity.MEDIUM.value: Tone.WARNING.value,
    Severity.LOW.value: Tone.INFO.value,
}


class Input(ToolInput):
    cve: str = Field(
        ...,
        min_length=1,
        max_length=MAX_INPUT_LENGTH,
        title="CVE identifier",
        description="CVE-2021-44228",
    )

    @field_validator("cve")
    @classmethod
    def _cve(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not CVE_ID.match(cleaned):
            msg = f"{value} is not a CVE identifier."
            raise ValueError(msg)
        return cleaned


class CveLookup(Tool):
    name = "cve"
    title = "CVE"
    description = (
        "Exploitation likelihood, known exploited status and published exploits."
    )
    group = ToolGroup.INTEL.value
    icon = "shield-alert"
    execution = ToolExecution.INLINE.value
    order = 10
    value_field = "cve"
    placeholder = "CVE-2021-44228"
    examples = ("CVE-2021-44228", "CVE-2014-0160")
    Input = Input

    async def run(self, ctx: ToolContext, args: Input) -> ToolOutcome:
        epss = await ctx.session.get(EpssScore, args.cve)
        kev = await ctx.session.get(KevEntry, args.cve)
        findings, inferred = await estate.cve_counts(
            ctx.session, ctx.project_id, args.cve
        )
        intel = (
            await ctx.session.get(CveIntel, args.cve) if findings or inferred else None
        )
        checks, loaded = await estate.library_checks(ctx.session, args.cve)
        template = _template(intel, checks, loaded)

        blocks = [
            _hero(args.cve, epss, kev, intel, findings, checks, template),
            facts(
                fact(
                    "Severity",
                    (intel.severity or "").title() if intel else "",
                    tone=_SEVERITY_TONE.get(
                        (intel.severity or "").lower() if intel else "",
                        Tone.NEUTRAL.value,
                    ),
                ),
                fact("CVSS", intel.cvss_score if intel else ""),
                fact(
                    "Published",
                    intel.published_at.date().isoformat()
                    if intel and intel.published_at
                    else "",
                ),
                title="Risk",
            ),
            facts(
                fact("Vendor", kev.vendor if kev else ""),
                fact("Product", kev.product if kev else ""),
                fact(
                    "Added to KEV",
                    kev.date_added.isoformat() if kev and kev.date_added else "",
                ),
                fact(
                    "Patch due",
                    kev.due_date.isoformat() if kev and kev.due_date else "",
                    tone=Tone.WARNING.value,
                ),
                fact("Required action", kev.required_action if kev else ""),
                title="CISA catalogue",
                empty="Not in the CISA catalogue",
            ),
            facts(
                fact(
                    "Nuclei template",
                    template,
                    tone=Tone.WARNING.value
                    if template == NO_TEMPLATE
                    else Tone.NEUTRAL.value,
                    note=_library_note(checks, template),
                ),
                fact("Remote", "yes" if intel and intel.is_remote else ""),
                fact(
                    "Needs authentication", "yes" if intel and intel.needs_auth else ""
                ),
                fact(
                    "Patch available", "yes" if intel and intel.patch_available else ""
                ),
                fact(
                    "Internet-exposed hosts",
                    f"{intel.exposure_hosts:,}"
                    if intel and intel.exposure_hosts
                    else "",
                ),
                title="Exploitability",
                empty="No provider detail cached",
            ),
            code(intel.description.strip(), title="Description")
            if intel and intel.description
            else None,
            tags(
                [tag(w) for w in (intel.weaknesses if intel else [])],
                title="Weaknesses",
                empty="No CWE mapping cached",
            ),
            table(
                ["Exploit", "Source"],
                [_poc_row(p) for p in (intel.pocs if intel else [])[:MAX_POCS]],
                title="Published exploits",
                empty="No published exploit cached",
                total=intel.poc_count if intel else 0,
            ),
        ]
        if epss is None and kev is None and intel is None:
            blocks = [
                blocks[0],
                note(
                    _no_record(await ctx.session.run_sync(missing_feeds)),
                    tone=Tone.WARNING.value,
                ),
            ]
        else:
            blocks = [b for b in blocks if b is not None]

        caveats = []
        if intel is not None:
            caveats.append(
                "Severity, exploits and exposure counts are ProjectDiscovery data, "
                "not scan observations."
            )

        return ToolOutcome(
            summary=_summary(epss, kev, findings, inferred),
            blocks=blocks,
            caveats=caveats,
            pivot=Pivot(label="Open exposure", href=f"/surface/cve/{args.cve}")
            if findings or inferred
            else None,
            raw={
                "cve": args.cve,
                "epss": epss.model_dump(mode="json") if epss else None,
                "kev": kev.model_dump(mode="json") if kev else None,
                "intel": intel.model_dump(mode="json") if intel else None,
                "findings": findings,
                "library_checks": checks,
            },
        )


NEAR_ONE = 0.999


def _pct(value: float) -> str:
    """A likelihood above 99.9% is not rounded to 100%."""
    return "over 99.9%" if value >= NEAR_ONE else f"{value:.1%}"


def _rank(percentile: float) -> str:
    if percentile >= NEAR_ONE:
        return "in the top 0.1% of all CVEs"
    return f"higher than {percentile:.0%} of all CVEs"


def _no_record(missing: list[str]) -> str:
    labels = [
        FEEDS_BY_KIND[kind].label
        for kind in (FeedKind.EPSS.value, FeedKind.KEV.value)
        if kind in missing
    ]
    if not labels:
        return "No local record for this identifier."
    return (
        f"The {' and '.join(labels)} feed{'s are' if len(labels) > 1 else ' is'} "
        "not loaded."
    )


HAS_TEMPLATE = "available"
NO_TEMPLATE = "none"


def _template(intel: CveIntel | None, checks: int, loaded: bool) -> str:
    """The library decides first, the provider cache second."""
    if checks:
        return HAS_TEMPLATE
    if intel is not None and intel.template_available is not None:
        return HAS_TEMPLATE if intel.template_available else NO_TEMPLATE
    return NO_TEMPLATE if loaded else ""


def _library_note(checks: int, template: str) -> str | None:
    if checks:
        return f"{checks:,} {'template' if checks == 1 else 'templates'} in the library"
    if template == HAS_TEMPLATE:
        return "not in the library"
    return None


def _poc_row(poc) -> list:
    if isinstance(poc, dict):
        url = poc.get("url") or poc.get("link") or ""
        source = poc.get("source") or poc.get("type") or ""
    else:
        url, source = str(poc), ""
    href = url if str(url).lower().startswith(("https://", "http://")) else None
    return [cell(url, href=href, mono=True), cell(source, tone=Tone.MUTED.value)]


def _hero(
    cve: str, epss, kev, intel, findings: int, checks: int, template: str
) -> object:
    severity = (intel.severity or "").lower() if intel else ""
    tone = (
        Tone.CRITICAL.value
        if kev is not None or (epss is not None and epss.score >= EPSS_HIGH)
        else _SEVERITY_TONE.get(severity, Tone.NEUTRAL.value)
    )
    product = " ".join(
        p for p in ((kev.vendor if kev else ""), (kev.product if kev else "")) if p
    )
    return hero(
        cve,
        sub=product or (severity.title() if severity else None),
        identity=glyph("shield-alert"),
        metric=metric(
            _pct(epss.score) if epss else "",
            "Exploitation likelihood",
            tone=Tone.CRITICAL.value
            if epss and epss.score >= EPSS_HIGH
            else Tone.NEUTRAL.value,
        ),
        meter=meter(
            epss.percentile,
            caption=_rank(epss.percentile),
            tone=Tone.CRITICAL.value if epss.score >= EPSS_HIGH else Tone.NEUTRAL.value,
        )
        if epss
        else None,
        marks=[
            mark(
                "Known exploited",
                tone=Tone.CRITICAL.value if kev else Tone.MUTED.value,
                note="CISA KEV" if kev else "not in the catalogue",
            ),
            mark(
                "Ransomware",
                tone=Tone.CRITICAL.value
                if kev and kev.known_ransomware
                else Tone.MUTED.value,
                note="campaign use"
                if kev and kev.known_ransomware
                else "none recorded",
            ),
            mark(
                "Nuclei template",
                tone=Tone.WARNING.value
                if template == NO_TEMPLATE
                else Tone.NEUTRAL.value,
                note=f"{checks:,} in the library" if checks else template or "unknown",
            ),
            mark(
                "In this project",
                tone=Tone.CRITICAL.value if findings else Tone.MUTED.value,
                note=f"{findings} finding{'s' if findings != 1 else ''}"
                if findings
                else "no findings",
            ),
        ],
        tone=tone,
    )


def _summary(epss, kev, findings: int, inferred: int = 0) -> str:
    parts = []
    if kev is not None:
        parts.append("Known exploited")
    if epss is not None:
        parts.append(f"EPSS {_pct(epss.score)}")
    if not parts:
        parts.append("No local record")
    if findings:
        parts.append(
            f"{findings} finding{'s' if findings != 1 else ''} in this project"
        )
    if inferred:
        parts.append(f"{inferred} software match{'es' if inferred != 1 else ''}")
    return " · ".join(parts)
