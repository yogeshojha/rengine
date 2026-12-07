"""Scan status, pause, resume and cancellation."""

from __future__ import annotations

from pydantic import Field
from sqlmodel import select

from mcp import links
from mcp.capabilities import Capability
from mcp.context import ToolContext
from mcp.dimensions import dimension
from mcp.errors import ToolError
from mcp.phrasing import elapsed, number, short_id
from mcp.result import ToolResult
from mcp.tools._scope import (
    active_project_ids,
    find_target,
    parse_id,
    scan_by_id,
)
from mcp.tools.base import Tool, ToolGroup, ToolInput
from shared.definitions.features import Feature
from shared.definitions.surface import SurfaceDimension
from shared.enums.scan import (
    SCAN_LIVE_STATUSES,
    SCAN_OPEN_STATUSES,
    ScanActivityStatus,
)
from shared.enums.scan import ScanStatus as RunStatus
from shared.models.scan import Scan
from shared.models.target import Target
from shared.services.source_ip import addresses
from shared.utils.text import counted
from toolbox.base import cell, fact, facts, hero, table

MAX_RUNS = 20

ROLLUP: dict[str, str] = {
    SurfaceDimension.WEB_ASSETS.value: "subdomains_found",
    SurfaceDimension.IPS.value: "ips_found",
    SurfaceDimension.SERVICES.value: "open_ports_found",
    SurfaceDimension.ENDPOINTS.value: "endpoints_found",
    SurfaceDimension.VULNERABILITIES.value: "vulnerabilities_found",
    SurfaceDimension.SECRETS.value: "secrets_found",
}

DONE = (ScanActivityStatus.SUCCESS.value, ScanActivityStatus.PARTIAL.value)


class StatusInput(ToolInput):
    scan: str | None = Field(
        default=None,
        description="A scan id, as returned by start_scan or focused_rescan.",
    )
    target: str | None = Field(
        default=None, description="A target, to report its most recent run."
    )
    limit: int = Field(
        default=5,
        ge=1,
        le=MAX_RUNS,
        description="How many runs to list when neither scan nor target is named.",
    )


class ScanStatus(Tool):
    name = "scan_status"
    command = "progress"
    value_field = "scan"
    title = "Scan status"
    group = ToolGroup.ORIENT.value
    description = (
        "Status of a scan: stages finished, running and failed, and counts found so "
        "far. Pass a scan id, a target for its most recent run, or neither for every "
        "running scan."
    )
    Input = StatusInput
    examples = (
        "scan_status",
        "scan_status target=example.com",
        "scan_status scan=<id>",
    )

    async def run(self, ctx: ToolContext, args: StatusInput) -> ToolResult:
        if not args.scan and not args.target:
            return await _running(ctx, args.limit)

        row = await _one_run(ctx, args.scan, args.target)
        stages = await _stages(ctx, row)
        live = row.status in SCAN_LIVE_STATUSES
        target = await ctx.session.get(Target, row.target_id)
        return ToolResult(
            summary=_status_line(row, stages, live),
            data=_describe(row, stages),
            pivot=links.scan(ctx.ui_base_url, row.id),
            caveats=_status_caveats(row, row.status in SCAN_OPEN_STATUSES),
            blocks=_status_blocks(row, stages, target),
        )


class CancelInput(ToolInput):
    scan: str | None = Field(default=None, description="The scan id to stop.")
    target: str | None = Field(
        default=None, description="A target, to stop whichever run of it is live."
    )


class CancelScan(Tool):
    name = "cancel_scan"
    command = "cancel"
    value_field = "scan"
    title = "Cancel a scan"
    capability = Capability.LAUNCH.value
    feature = Feature.SCANS
    group = ToolGroup.ACT.value
    description = (
        "Stop a running scan. Stages in flight are aborted. Results written so far "
        "are kept. Takes effect immediately."
    )
    Input = CancelInput
    examples = ("cancel_scan target=example.com", "cancel_scan scan=<id>")

    async def run(self, ctx: ToolContext, args: CancelInput) -> ToolResult:
        from app.services.scan import ScanService  # noqa: PLC0415

        if not args.scan and not args.target:
            msg = "Name the scan to stop, by scan id or by target. scan_status lists what is running."
            raise ToolError(msg)

        row = await _one_run(
            ctx,
            args.scan,
            args.target,
            statuses=SCAN_OPEN_STATUSES,
            state="unfinished",
            hint="Nothing to stop.",
        )
        if row.status not in SCAN_OPEN_STATUSES:
            msg = f"The scan is {row.status}. Nothing to stop."
            raise ToolError(msg)

        result = await ScanService(ctx.session).cancel(
            row.id, row.project_id, actor=ctx.token.name
        )
        target = await ctx.session.get(Target, row.target_id)
        headline = (
            f"Stopped the scan of {target.target_value if target else row.target_id}"
        )
        return ToolResult(
            summary=headline,
            data={
                "scan_id": str(result.id),
                "status": result.status,
                "engine": result.engine_name,
            },
            pivot=links.scan(ctx.ui_base_url, result.id),
            blocks=[hero(headline, sub=short_id(result.id))],
            caveats=[
                "Results written before the stop are kept.",
                "Dimensions the remaining stages would have covered are not scanned.",
                f"Stopped by {ctx.token.name}.",
            ],
        )


class PauseInput(ToolInput):
    scan: str | None = Field(default=None, description="The scan id to pause.")
    target: str | None = Field(
        default=None, description="A target, to pause its running scan."
    )


class PauseScan(Tool):
    name = "pause_scan"
    command = "pause"
    value_field = "scan"
    title = "Pause a scan"
    capability = Capability.LAUNCH.value
    feature = Feature.SCANS
    group = ToolGroup.ACT.value
    description = (
        "Pause a running scan. Stages in flight stop and run again from the start "
        "when the scan resumes. Results written so far are kept."
    )
    Input = PauseInput
    examples = ("pause_scan target=example.com", "pause_scan scan=<id>")

    async def run(self, ctx: ToolContext, args: PauseInput) -> ToolResult:
        from app.services.scan import ScanService  # noqa: PLC0415

        if not args.scan and not args.target:
            msg = "Name the scan to pause, by scan id or by target. scan_status lists what is running."
            raise ToolError(msg)

        row = await _one_run(
            ctx,
            args.scan,
            args.target,
            statuses=(RunStatus.RUNNING.value,),
            state="running",
            hint="Nothing to pause.",
        )
        if row.status != RunStatus.RUNNING.value:
            msg = f"The scan is {row.status}. Nothing to pause."
            raise ToolError(msg)

        result = await ScanService(ctx.session).pause(row.id, row.project_id)
        target = await ctx.session.get(Target, row.target_id)
        headline = (
            f"Paused the scan of {target.target_value if target else row.target_id}"
        )
        return ToolResult(
            summary=headline,
            data={
                "scan_id": str(result.id),
                "status": result.status,
                "engine": result.engine_name,
                "kept": _found(result),
            },
            pivot=links.scan(ctx.ui_base_url, result.id),
            blocks=[hero(headline, sub=short_id(result.id))],
            caveats=[
                "Stages that were running re-run from the start on resume.",
                "resume_scan continues the run at its first unfinished stage.",
                f"Paused by {ctx.token.name}.",
            ],
        )


class ResumeInput(ToolInput):
    scan: str | None = Field(default=None, description="The scan id to resume.")
    target: str | None = Field(
        default=None, description="A target, to resume its paused run."
    )


class ResumeScan(Tool):
    name = "resume_scan"
    command = "resume"
    value_field = "scan"
    title = "Resume a scan"
    capability = Capability.LAUNCH.value
    feature = Feature.SCANS
    group = ToolGroup.ACT.value
    description = (
        "Resume a paused scan. It restarts at its first unfinished stage. Stages "
        "that already succeeded are not run again."
    )
    Input = ResumeInput
    examples = ("resume_scan target=example.com", "resume_scan scan=<id>")

    async def run(self, ctx: ToolContext, args: ResumeInput) -> ToolResult:
        from app.services.scan import ScanService  # noqa: PLC0415

        if not args.scan and not args.target:
            msg = "Name the scan to resume, by scan id or by target."
            raise ToolError(msg)

        row = await _one_run(
            ctx,
            args.scan,
            args.target,
            statuses=(RunStatus.PAUSED.value,),
            state="paused",
            hint="Nothing to resume.",
        )
        if row.status != RunStatus.PAUSED.value:
            msg = f"The scan is {row.status}. Nothing to resume."
            raise ToolError(msg)

        result = await ScanService(ctx.session).resume(row.id, row.project_id)
        target = await ctx.session.get(Target, row.target_id)
        headline = (
            f"Resuming the scan of {target.target_value if target else row.target_id}"
        )
        return ToolResult(
            summary=headline,
            data={
                "scan_id": str(result.id),
                "status": result.status,
                "engine": result.engine_name,
            },
            pivot=links.scan(ctx.ui_base_url, result.id),
            blocks=[hero(headline, sub=short_id(result.id))],
            caveats=[
                "The worker picks the run up. scan_status reports it running.",
                f"Resumed by {ctx.token.name}.",
            ],
        )


async def _one_run(
    ctx: ToolContext,
    scan: str | None,
    target: str | None,
    statuses: tuple[str, ...] | None = None,
    state: str = "",
    hint: str = "Start one with start_scan.",
) -> Scan:
    if scan:
        row = await scan_by_id(ctx, parse_id(scan, "scan"))
        if row is None:
            msg = (
                f"No scan with id {scan!r}. Take the id from start_scan or scan_status."
            )
            raise ToolError(msg)
        return row

    found = await find_target(ctx, target or "")
    statement = select(Scan).where(Scan.target_id == found.id)
    if statuses is not None:
        statement = statement.where(Scan.status.in_(statuses))
    row = (
        await ctx.session.execute(statement.order_by(Scan.created_at.desc()).limit(1))
    ).scalar_one_or_none()
    if row is None:
        named = f"{state} " if state else ""
        msg = f"No {named}scan of {found.target_value}. {hint}"
        raise ToolError(msg)
    return row


async def _running(ctx: ToolContext, limit: int) -> ToolResult:
    active = Scan.project_id.in_(active_project_ids())
    statement = select(Scan).where(Scan.status.in_(SCAN_LIVE_STATUSES), active)
    scoped = ctx.scoped_projects()
    targets = ctx.scoped_targets()
    if scoped is not None:
        statement = statement.where(Scan.project_id.in_(scoped))
    if targets is not None:
        statement = statement.where(Scan.target_id.in_(targets))
    rows = list(
        (
            await ctx.session.execute(
                statement.order_by(Scan.created_at.desc()).limit(limit)
            )
        )
        .scalars()
        .all()
    )
    live = bool(rows)
    if not rows:
        recent = select(Scan).where(active)
        if scoped is not None:
            recent = recent.where(Scan.project_id.in_(scoped))
        if targets is not None:
            recent = recent.where(Scan.target_id.in_(targets))
        rows = list(
            (
                await ctx.session.execute(
                    recent.order_by(Scan.created_at.desc()).limit(limit)
                )
            )
            .scalars()
            .all()
        )

    targets = {t.id: t.target_value for t in await _targets(ctx, rows)}
    return ToolResult(
        summary=(
            f"{counted(len(rows), 'scan')} running"
            if live
            else f"Nothing is running. The {counted(len(rows), 'most recent run')}:"
        ),
        data=[
            {
                "scan_id": str(row.id),
                "target": targets.get(row.target_id),
                "engine": row.engine_name,
                "status": row.status,
                "started_at": row.started_at,
                "elapsed_seconds": _elapsed(row),
            }
            for row in rows
        ],
        pivot=links.scans(ctx.ui_base_url),
        caveats=[] if live else ["Start one with start_scan."],
        blocks=[
            table(
                ["Scan", "Target", "Status", "Elapsed"],
                [
                    [
                        cell(short_id(row.id), mono=True),
                        cell(targets.get(row.target_id) or "", mono=True),
                        cell(row.status),
                        cell(elapsed(_elapsed(row))),
                    ]
                    for row in rows
                ],
                title="Running" if live else "Most recent",
                empty="No scans.",
            )
        ],
    )


async def _targets(ctx: ToolContext, rows: list[Scan]) -> list[Target]:
    ids = {row.target_id for row in rows}
    if not ids:
        return []
    return list(
        (await ctx.session.execute(select(Target).where(Target.id.in_(ids))))
        .scalars()
        .all()
    )


async def _stages(ctx: ToolContext, row: Scan) -> dict[str, list[str]]:
    from app.services.scan import ScanService  # noqa: PLC0415

    activities = await ScanService(ctx.session).list_activities(row.id, row.project_id)
    out: dict[str, list[str]] = {"done": [], "running": [], "failed": [], "skipped": []}
    for activity in activities:
        if activity.status in DONE:
            out["done"].append(activity.title)
        elif activity.status == ScanActivityStatus.RUNNING.value:
            out["running"].append(activity.title)
        elif activity.status in (
            ScanActivityStatus.FAILED.value,
            ScanActivityStatus.ABORTED.value,
        ):
            out["failed"].append(activity.title)
        elif activity.status == ScanActivityStatus.SKIPPED.value:
            out["skipped"].append(activity.title)
    return {key: list(dict.fromkeys(titles)) for key, titles in out.items()}


def _status_blocks(row: Scan, stages: dict[str, list[str]], target) -> list:
    done = len(stages["done"])
    total = sum(len(v) for v in stages.values())
    found = _found(row)
    return [
        hero(
            f"{target.target_value if target else short_id(row.target_id)} · {row.status}",
            sub=f"{row.engine_name} · {elapsed(_elapsed(row))}".rstrip(" ·"),
        ),
        facts(
            fact("Scan", short_id(row.id), mono=True),
            fact("Stages", f"{done} of {total} done"),
            fact("Running", ", ".join(stages["running"][:4]) or None),
            fact("Failed", ", ".join(stages["failed"][:4]) or None),
            fact("Source IP", ", ".join(addresses(row.source_ip)) or None, mono=True),
            fact("Error", row.error or None),
        ),
        facts(
            *[fact(label, number(count)) for label, count in found.items() if count],
            title="Found so far",
        ),
    ]


def _describe(row: Scan, stages: dict[str, list[str]]) -> dict:
    return {
        "scan_id": str(row.id),
        "status": row.status,
        "engine": row.engine_name,
        "started_at": row.started_at,
        "completed_at": row.completed_at,
        "elapsed_seconds": _elapsed(row),
        "stages": {key: value for key, value in stages.items() if value},
        "found_so_far": _found(row),
        "source_ip": addresses(row.source_ip),
        "error": row.error,
    }


def _found(row) -> dict[str, int]:
    return {
        dimension(key).label: int(getattr(row, column, 0) or 0)
        for key, column in ROLLUP.items()
    }


def _status_line(row: Scan, stages: dict[str, list[str]], live: bool) -> str:
    done = len(stages["done"])
    total = (
        done + len(stages["running"]) + len(stages["failed"]) + len(stages["skipped"])
    )
    if live:
        now = ", ".join(stages["running"][:3]) or "starting"
        return f"{row.status}: {done} of {total} stages done, running {now}"
    failed = (
        f", {counted(len(stages['failed']), 'stage')} failed"
        if stages["failed"]
        else ""
    )
    return f"{row.status}: {counted(done, 'stage')} completed{failed}"


def _status_caveats(row: Scan, unfinished: bool) -> list[str]:
    notes = []
    if unfinished:
        notes.append("The run has not finished. Counts are partial.")
    else:
        notes.append(
            "Counts are the run's own rollup. resolve_target gives the target's "
            "current surface."
        )
    if row.error:
        notes.append(f"The run recorded an error: {row.error}")
    return notes


def _elapsed(row: Scan) -> float | None:
    from app.services.scan import scan_duration  # noqa: PLC0415

    return scan_duration(row)
