from __future__ import annotations

from reports.analysis.engine import build_issues
from reports.base import RenderContext, Section
from reports.config import SectionConfig, choice, flag, limit, multi
from reports.registry import section as lookup_section
from shared.definitions.ask import SECRET_TAGS
from shared.definitions.compliance import FRAMEWORK_BY_KEY
from shared.definitions.reports import MAX_EVIDENCE_CHARS, SectionGroup
from shared.definitions.surface import SurfaceDimension
from shared.definitions.vulnerabilities import SEVERITY_LABELS, SEVERITY_ORDER, Severity
from shared.services.issue_tracking.body import mask_secrets
from shared.services.scan_resolve import redact_credentials, redact_message
from shared.utils.text import strip_control

_APPENDIX = "appendix_assets"


class FindingsDetailConfig(SectionConfig):
    group_by_issue: bool = flag(
        True,
        title="Group by weakness",
        description="One entry per finding type with all affected assets.",
    )
    severities: list[str] = multi(
        [s for s in SEVERITY_ORDER if s != Severity.UNKNOWN.value],
        title="Severities included",
        options={s: SEVERITY_LABELS[s] for s in SEVERITY_ORDER},
    )
    detail_from: str = choice(
        Severity.MEDIUM.value,
        title="Full detail down to",
        description="Evidence and impact are shown at or above this severity.",
        options={
            s: SEVERITY_LABELS[s] for s in SEVERITY_ORDER if s != Severity.UNKNOWN.value
        },
    )
    roll_up_info: bool = flag(
        True,
        title="Roll informational observations into a table",
        description="One row per informational finding type.",
    )
    max_assets: int = limit(
        25, title="Affected assets listed per weakness", minimum=1, maximum=500
    )
    max_issues: int = limit(60, title="Weaknesses shown", minimum=1, maximum=500)
    show_description: bool = flag(True, title="Show description")
    show_impact: bool = flag(True, title="Show impact")
    show_remediation: bool = flag(True, title="Show remediation")
    show_references: bool = flag(True, title="Show references")
    show_evidence: bool = flag(True, title="Show request and response")
    show_curl: bool = flag(True, title="Show reproduction command")
    show_screenshot: bool = flag(False, title="Show screenshot")
    show_controls: bool = flag(True, title="Show control mapping")
    show_classification: bool = flag(True, title="Show CVE, CWE, CVSS and EPSS")
    evidence_chars: int = limit(
        1200, title="Evidence characters kept", minimum=200, maximum=MAX_EVIDENCE_CHARS
    )
    order: str = choice(
        "risk",
        title="Order",
        options={
            "risk": "Risk score",
            "severity": "Severity",
            "count": "Times observed",
            "name": "Name",
        },
    )


class FindingsDetailSection(Section):
    name = "findings_detail"
    title = "Findings"
    description = "Every weakness with its evidence, affected assets and remediation."
    group = SectionGroup.FINDINGS.value
    order = 10
    launch_fields = frozenset(
        {"severities", "detail_from", "max_assets", "roll_up_info"}
    )
    requires = frozenset({SurfaceDimension.VULNERABILITIES.value})
    config_model = FindingsDetailConfig

    def build(self, ctx: RenderContext, cfg: FindingsDetailConfig) -> dict | None:
        issues = [i for i in build_issues(ctx.data) if i.severity in cfg.severities]
        if not issues:
            return None
        issues = _ordered(issues, cfg.order)[: cfg.max_issues]

        rank = {s: i for i, s in enumerate(SEVERITY_ORDER)}
        cut = rank.get(cfg.detail_from, len(SEVERITY_ORDER))
        quiet = {Severity.INFO.value, Severity.UNKNOWN.value}

        rolled = []
        if cfg.roll_up_info:
            rolled = [i for i in issues if i.severity in quiet]
            issues = [i for i in issues if i.severity not in quiet]

        rows = []
        subs: list[tuple[str, str]] = []
        budget = ctx.spec.narrative.max_explained_issues
        evidence = (
            ctx.data.evidence(
                [
                    i.findings[0].id
                    for i in issues
                    if rank.get(i.severity, len(SEVERITY_ORDER)) <= cut
                ]
            )
            if cfg.show_evidence or cfg.show_curl
            else {}
        )
        for index, issue in enumerate(issues):
            full = rank.get(issue.severity, len(SEVERITY_ORDER)) <= cut
            anchor = f"f-{index}-{issue.template_id.replace('/', '-')[:48]}"
            subs.append((issue.name, anchor))
            sample = issue.findings[0]
            request, response, curl = evidence.get(sample.id, (None, None, None))
            assets = issue.findings[: cfg.max_assets]
            hide = _hides_values(issue.template_id, issue.tags)
            explainer = ""
            if full and budget > 0:
                budget -= 1
                explainer = ctx.narrator.issue_explainer(issue) or ""
            rows.append(
                {
                    "issue": issue,
                    "anchor": anchor,
                    "full": full,
                    "sample": sample,
                    "assets": assets,
                    "details": [_detail(f, hide) for f in assets],
                    "more": max(0, issue.count - cfg.max_assets),
                    "explainer": explainer,
                    "controls": _controls(issue) if cfg.show_controls and full else [],
                    "request": _clip(_message(request), cfg.evidence_chars)
                    if cfg.show_evidence and full
                    else "",
                    "response": _clip(_message(response), cfg.evidence_chars)
                    if cfg.show_evidence and full
                    else "",
                    "curl": _clip(mask_secrets(redact_credentials(curl or "")), 600)
                    if cfg.show_curl and full
                    else "",
                }
            )
        return {
            "rows": rows,
            "toc_subs": subs,
            "appendix": _appendix_lists_locations(ctx),
            "rolled": [
                {
                    "issue": i,
                    "sample": i.findings[0],
                    "hosts": len({f.host for f in i.findings if f.host}),
                }
                for i in rolled
            ],
        }


def _appendix_lists_locations(ctx: RenderContext) -> bool:
    spec = lookup_section(_APPENDIX)
    if spec is None:
        return False
    return any(
        entry.enabled
        and entry.section == _APPENDIX
        and getattr(spec.config(entry.config), "include_findings", False)
        for entry in ctx.spec.sections
    )


def _ordered(issues, key: str):
    if key == "severity":
        rank = {s: i for i, s in enumerate(SEVERITY_ORDER)}
        return sorted(issues, key=lambda i: (rank.get(i.severity, 9), -i.count))
    if key == "count":
        return sorted(issues, key=lambda i: -i.count)
    if key == "name":
        return sorted(issues, key=lambda i: i.name.lower())
    return issues


def _controls(issue) -> list[str]:
    """One line per framework."""
    from html import escape  # noqa: PLC0415

    out: list[str] = []
    for framework, controls in issue.controls.items():
        spec = FRAMEWORK_BY_KEY.get(framework)
        if not spec:
            continue
        lookup = spec.by_id
        parts = []
        for control in controls:
            found = lookup.get(control)
            parts.append(
                f"<b>{escape(control)}</b> {escape(found.title)}"
                if found
                else f"<b>{escape(control)}</b>"
            )
        out.append(f"{escape(spec.name)} {escape(spec.version)}: " + " · ".join(parts))
    return out


def _hides_values(template_id: str, tags) -> bool:
    words = {t.lower() for t in tags} | set(template_id.lower().split("-"))
    return bool(words & SECRET_TAGS)


def _detail(finding, hide: bool) -> str:
    if finding.extracted and not hide:
        return mask_secrets(", ".join(finding.extracted[:2]))
    return finding.asset_title or ""


def _message(value: str | None) -> str:
    return mask_secrets(redact_message(value) or "")


def _clip(value: str | None, length: int) -> str:
    if not value:
        return ""
    text = strip_control(value)
    return text if len(text) <= length else text[:length] + "\n… truncated"
