"""Prose written from the brief with no model."""

from __future__ import annotations

from reports.analysis.brief import (
    NO_VULNERABILITY_FINDINGS,
    ReportBrief,
    kev_sentence,
)
from reports.narrate.base import Narrator
from shared.definitions.surface import SURFACE_NOUN, SurfaceDimension
from shared.definitions.vulnerabilities import SEVERITY_LABELS

_DIM = SurfaceDimension


def _join(items: list[str], last: str = "and") -> str:
    values = [i for i in items if i]
    if not values:
        return ""
    if len(values) == 1:
        return values[0]
    return f"{', '.join(values[:-1])} {last} {values[-1]}"


def _count(value: int, noun: str, plural: str | None = None) -> str:
    word = noun if value == 1 else (plural or f"{noun}s")
    return f"{value:,} {word}"


class PlainNarrator(Narrator):
    def executive_summary(self, brief: ReportBrief) -> str:
        parts: list[str] = [self._opening(brief), self._position(brief)]
        paths = self._paths(brief)
        if paths:
            parts.append(paths)
        change = self._change(brief)
        if change:
            parts.append(change)
        first = self._first_action(brief)
        if first:
            parts.append(first)
        caveat = self._caveat(brief)
        if caveat:
            parts.append(caveat)
        return "\n\n".join(p for p in parts if p)

    def _opening(self, brief: ReportBrief) -> str:
        parts = [
            f"{brief.subject} was assessed on {brief.observed_at:%d %B %Y}."
            if brief.observed_at
            else f"{brief.subject} · Date unavailable."
        ]
        covered = [
            SURFACE_NOUN[c["dimension"]][1]
            for c in brief.coverage
            if c["covered"] and c["dimension"] in SURFACE_NOUN
        ]
        parts.append(
            f"Coverage included {_join(covered)}."
            if covered
            else "Coverage unavailable."
        )
        if brief.headline:
            parts.append(brief.headline)
        return " ".join(parts)

    def _position(self, brief: ReportBrief) -> str:
        severity = brief.severity
        if not severity:
            covered = any(
                c["covered"]
                for c in brief.coverage
                if c["dimension"] == _DIM.VULNERABILITIES.value
            )
            if not covered:
                return "No vulnerability scan coverage recorded."
            return (
                ""
                if brief.headline == NO_VULNERABILITY_FINDINGS
                else NO_VULNERABILITY_FINDINGS
            )
        listed = [
            key
            for key in ("critical", "high", "medium", "low", "info")
            if severity.get(key)
        ]
        ordered = [
            f"{severity[key]:,} {SEVERITY_LABELS[key].lower()}" for key in listed
        ]
        total = sum(severity[key] for key in listed)
        unrated = sum(severity.values()) - total
        if unrated and ordered:
            ordered.append(f"{unrated:,} unknown-severity")
        count = total + unrated
        lead = (
            f"The scan recorded {_join(ordered)} finding{'s' if count != 1 else ''}."
            if ordered
            else f"The scan recorded {_count(unrated, 'finding', 'findings')} "
            "of unknown severity."
        )
        posture = brief.posture
        detail = ""
        if posture.deductions:
            top = posture.deductions[0]
            points = round(top["points"])
            detail = (
                f" Posture score · {posture.score}/100 · Grade {posture.grade}. "
                f"Largest deduction · {top['label']}, {_count(points, 'point')}."
            )
        kev = brief.kev_count
        if kev and kev_sentence(kev) != brief.headline:
            detail += f" {kev_sentence(kev)}"
        return lead + detail

    def _paths(self, brief: ReportBrief) -> str:
        if not brief.paths:
            return ""
        lines = [f"**{path.title}.** {path.detail}" for path in brief.paths[:3]]
        return "\n\n".join(lines)

    def _change(self, brief: ReportBrief) -> str:
        if brief.first_run:
            return "No previous completed scan for this target."
        if not brief.changes:
            return "No additions or removals recorded since the previous scan."
        pieces = []
        for line in brief.changes[:4]:
            noun = SURFACE_NOUN[line.dimension][1]
            bits = []
            if line.added:
                bits.append(f"{line.added:,} new")
            if line.gone:
                bits.append(f"{line.gone:,} no longer present")
            if bits:
                pieces.append(f"{_join(bits)} {noun}")
        return (
            f"Changes since the previous scan include {_join(pieces)}."
            if pieces
            else ""
        )

    def _first_action(self, brief: ReportBrief) -> str:
        if not brief.actions:
            return ""
        first = brief.actions[0]
        rest = len(brief.actions) - 1
        tail = (
            f" {_count(rest, 'further action')} {'follows' if rest == 1 else 'follow'} in the remediation plan."
            if rest > 0
            else ""
        )
        return (
            f"The first priority is {first.title}. It addresses "
            f"{_count(first.clears, 'observation')} across {_count(first.assets, 'asset')}.{tail}"
        )

    def _caveat(self, brief: ReportBrief) -> str:
        if not brief.caveats:
            return ""
        return "**Limitations.** " + " ".join(c.text for c in brief.caveats[:3])

    def risk_narrative(self, brief: ReportBrief) -> str:
        if not brief.risks:
            return ""
        top = brief.risks[:3]
        lines = [
            (
                f"{item.name} ranks first. It was observed {_count(item.count, 'time')} "
                f"across {_count(item.hosts, 'asset')}. Ranking signals: "
                + _join([s.lower() for s in item.signals] or ["severity"])
                + "."
            )
            if index == 0
            else (
                f"{item.name} accounted for {_count(item.count, 'observation')} across "
                f"{_count(item.hosts, 'asset')}."
            )
            for index, item in enumerate(top)
        ]
        if brief.concentration:
            worst = brief.concentration[0]
            lines.append(
                f"Risk is concentrated on {worst.label}, with "
                f"{_count(worst.count, 'finding')} and a worst severity of {worst.worst.lower()}."
            )
        return " ".join(lines)

    def remediation_plan(self, brief: ReportBrief) -> str:
        if not brief.actions:
            return "No remediation actions listed."
        return "Actions are listed in priority order."

    def surface_narrative(self, brief: ReportBrief) -> str:
        hosting = brief.hosting
        if not hosting.get("hosts"):
            return ""
        parts = [
            f"{_count(hosting['hosts'], 'web asset')} "
            f"{'was' if hosting['hosts'] == 1 else 'were'} catalogued. "
            f"{hosting['resolving']:,} resolve and {hosting['live']:,} answered a request."
        ]
        edge, cloud, direct = hosting["edge"], hosting["cloud"], hosting["direct"]
        if edge or cloud:
            parts.append(
                f"{edge:,} sit behind a CDN or WAF edge, {cloud:,} on cloud infrastructure "
                f"and {direct:,} answer directly from an origin."
            )
        if hosting.get("networks"):
            parts.append(f"The largest networks are {_join(hosting['networks'][:3])}.")
        if hosting.get("countries"):
            parts.append(f"Addresses resolve in {_join(hosting['countries'][:3])}.")
        exposure = brief.exposure
        if exposure.get("total"):
            parts.append(
                f"{_count(exposure['total'], 'service')} answered on "
                f"{_count(exposure['addresses'], 'address', 'addresses')}, "
                f"{exposure['web']:,} of them answering HTTP."
            )
            if exposure.get("sensitive"):
                parts.append(
                    f"{_count(exposure['sensitive'], 'service')} {'is' if exposure['sensitive'] == 1 else 'are'} administrative or data."
                )
        return " ".join(parts)
