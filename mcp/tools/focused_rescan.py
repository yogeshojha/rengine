"""Rescan named assets as their own run."""

from __future__ import annotations

from pydantic import Field, ValidationError

from mcp import links
from mcp.capabilities import Capability
from mcp.context import ToolContext
from mcp.dimensions import DIMENSION_KEYS, dimension
from mcp.errors import ToolError
from mcp.result import ToolResult
from mcp.tools._scope import operator, resolve
from mcp.tools.base import Tool, ToolGroup, ToolInput
from shared.definitions.features import Feature

MAX_ASSETS = 200


class Input(ToolInput):
    target: str = Field(description="The target the assets belong to.")
    dimension: str = Field(
        description=(f"Which surface to refresh. One of: {', '.join(DIMENSION_KEYS)}.")
    )
    assets: list[str] = Field(
        min_length=1,
        max_length=MAX_ASSETS,
        description=(
            "The assets to rescan: hostnames for web assets and endpoints, "
            "IP addresses for services and addresses. Take them from query_assets."
        ),
    )
    stages: list[str] = Field(
        default_factory=list,
        max_length=20,
        description="Stages to run. Omit to use the dimension's defaults.",
    )


class FocusedRescan(Tool):
    name = "focused_rescan"
    title = "Focused rescan"
    capability = Capability.LAUNCH.value
    feature = Feature.SCANS
    group = ToolGroup.ACT.value
    description = (
        "Re-run a set of stages against named assets as a separate scan. Sends "
        "traffic to the target. Results are recorded on the new run, not on the "
        "parent scan."
    )
    Input = Input
    examples = (
        "focused_rescan target=example.com dimension=web_assets "
        "assets=['a.example.com','b.example.com']",
    )

    async def run(self, ctx: ToolContext, args: Input) -> ToolResult:
        from fastapi import HTTPException  # noqa: PLC0415

        from app.core.validation_errors import detail_text  # noqa: PLC0415
        from app.services.rescan import RescanService, rescan_schema  # noqa: PLC0415
        from shared.models.scan import RescanCreate  # noqa: PLC0415

        issued_by = operator(ctx)
        dim = dimension(args.dimension)
        scope = await resolve(ctx, args.target)
        parent_scan_id = scope.require(dim)

        schema = rescan_schema()
        spec = next((d for d in schema.dimensions if d.dimension == dim.key), None)
        if spec is None:
            allowed = ", ".join(d.dimension for d in schema.dimensions)
            msg = f"{dim.label} cannot be rescanned. Use one of: {allowed}."
            raise ToolError(msg)

        unknown = [s for s in args.stages if s not in schema.rescannable_stages]
        if unknown:
            allowed = ", ".join(schema.rescannable_stages)
            msg = f"Not rescannable: {', '.join(unknown)}. Choose from: {allowed}."
            raise ToolError(msg)

        assets = [a.strip() for a in args.assets if a and a.strip()]
        stages = args.stages or list(spec.default_stages)
        try:
            data = RescanCreate.model_validate(
                {
                    "parent_scan_id": parent_scan_id,
                    "dimension": dim.key,
                    "assets": assets,
                    "stages": stages,
                }
            )
            run = await RescanService(ctx.session).create(
                data=data,
                project_id=scope.project_id,
                created_by=issued_by,
            )
        except HTTPException as exc:
            msg = f"Rescan not started: {detail_text(exc.detail)}"
            raise ToolError(msg) from exc
        except ValidationError as exc:
            reason = str(exc.errors()[0].get("msg", "invalid input")).rstrip(".")
            msg = f"Rescan not started: {reason}."
            raise ToolError(msg) from exc
        if not run.scans:
            msg = "Rescan not started: no asset matched the parent scan."
            raise ToolError(msg)

        scan = run.scans[0]
        noun = run.noun if run.asset_count == 1 else run.noun_plural
        return ToolResult(
            summary=(
                f"Rescanning {run.asset_count} {noun} on "
                f"{scope.target.target_value} with {', '.join(run.stage_titles or stages)}"
            ),
            data={
                "scan_id": str(scan.id),
                "parent_scan_id": str(parent_scan_id),
                "dimension": dim.key,
                "assets": run.asset_count,
                "stages": stages,
                "status": scan.status,
            },
            pivot=links.scan(ctx.ui_base_url, scan.id),
            caveats=[
                "Traffic is being sent to these assets.",
                "Results are recorded on this run, not on the parent scan.",
            ],
        )
