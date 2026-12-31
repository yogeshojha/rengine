"""Focused scans: re-run stages against assets chosen in an earlier run."""

from __future__ import annotations

import uuid
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import cast, false, func, not_, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.scan import ScanService
from app.services.seed_selection import SeedSelectionService
from shared.definitions.default_engine import VULNERABILITY_STAGE
from shared.definitions.new_checks import NEW_CHECKS_KEY
from shared.definitions.rescan import (
    MAX_RUN_ASSETS,
    MAX_RUN_SCANS,
    RESCANNABLE_STAGES,
    SeedKind,
    seed_kind_for,
    seed_noun,
    stages_for,
)
from shared.definitions.surface import SURFACE_LABELS, SURFACE_NOUN, SURFACE_ORDER
from shared.enums.scan import SCAN_OPEN_STATUSES, ScanScope
from shared.models.recheck import AssetRecheck, RecheckRead
from shared.models.scan import (
    FocusedRunRead,
    RescanCreate,
    RescanDimension,
    RescanSchema,
    RunPreview,
    Scan,
    ScanCreate,
    ScanRead,
    SeedAsset,
    SeedGroupSummary,
    SeedSelection,
    run_seconds,
)
from shared.models.target import Target
from shared.models.vuln_template import VulnTemplate
from shared.services import target_seeds
from shared.services.credential_access import run_carried_credentials
from shared.services.focused import focused_overrides
from shared.services.recheck import seed_keys
from shared.utils.validation import validate_ip
from stages.registry import stage_by_name


def _seed_kind(value: str, default: str) -> str:
    """A URL is a URL seed and an IP value an address seed in every dimension."""
    if "://" in value:
        return SeedKind.URL.value
    return SeedKind.ADDRESS.value if validate_ip(value) else default


def _seeds(values: list[str], kind: str) -> list[SeedAsset]:
    return [SeedAsset(kind=_seed_kind(value, kind), value=value) for value in values]


def _keys(values: list[str], kind: str) -> list[tuple[str, str]]:
    """The assets the seeds are rechecked as."""
    return seed_keys([seed.model_dump() for seed in _seeds(values, kind)])


def _counted(groups, kind: str) -> tuple[list[int], tuple[str, str]]:
    """Rechecked assets per group and the noun that names them."""
    keyed = [_keys(group.values, kind) for group in groups]
    noun = seed_noun({asset_kind for keys in keyed for asset_kind, _ in keys})
    return [len(keys) for keys in keyed], noun


_MAX_RUNS = 50


def rescan_schema() -> RescanSchema:
    return RescanSchema(
        dimensions=[
            RescanDimension(
                dimension=dimension,
                label=SURFACE_LABELS[dimension],
                noun=SURFACE_NOUN[dimension][0],
                noun_plural=SURFACE_NOUN[dimension][1],
                seed_kind=seed_kind_for(dimension),
                default_stages=list(stages_for(dimension)),
            )
            for dimension in SURFACE_ORDER
        ],
        rescannable_stages=sorted(RESCANNABLE_STAGES),
        max_assets=MAX_RUN_ASSETS,
        max_scans=MAX_RUN_SCANS,
    )


class RescanService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.scans = ScanService(session)

    async def create(
        self, data: RescanCreate, project_id: UUID, created_by: UUID
    ) -> FocusedRunRead:
        """One focused scan per target in the selection."""
        resolved = await self._resolve(data.selection, project_id)
        picked = self._stages(data.stages, data.dimension)
        overrides = await self._overrides(picked, data)
        kind = seed_kind_for(data.dimension)
        run_group_id = uuid.uuid4()
        known = stage_by_name()

        scans: list[ScanRead] = []
        for group in resolved.groups:
            parent = await self._parent(group.scan_id, project_id)
            context_id = data.context_id or parent.context_id
            scans.append(
                await self.scans.create(
                    ScanCreate(
                        engine_id=None,
                        context_id=context_id,
                        target_id=parent.target_id,
                        overrides=overrides,
                        intensity=data.intensity
                        or (parent.execution_config or {}).get("intensity"),
                        seed_assets=_seeds(group.values, kind),
                        parent_scan_id=self._anchor(parent),
                        run_group_id=run_group_id,
                        dimension=data.dimension,
                    ),
                    project_id,
                    created_by,
                    reused_context=context_id == parent.context_id
                    and run_carried_credentials(parent),
                )
            )
        counts, (noun, noun_plural) = _counted(resolved.groups, kind)
        return FocusedRunRead(
            run_group_id=run_group_id,
            scans=scans,
            noun=noun,
            noun_plural=noun_plural,
            asset_count=sum(counts),
            matched=resolved.matched if sum(counts) == resolved.total else None,
            target_count=len(resolved.groups),
            capped=resolved.capped,
            stage_titles=sorted(known[name].title for name in picked if name in known),
        )

    async def preview(self, data: RescanCreate, project_id: UUID) -> RunPreview:
        """Resolve a selection without starting anything."""
        resolved = await self._resolve(data.selection, project_id)
        picked = self._stages(data.stages, data.dimension)
        known = stage_by_name()
        kind = seed_kind_for(data.dimension)
        await self._accepted(resolved.groups, kind)
        counts, (noun, noun_plural) = _counted(resolved.groups, kind)
        return RunPreview(
            dimension=data.dimension,
            seed_kind=kind,
            noun=noun,
            noun_plural=noun_plural,
            asset_count=sum(counts),
            matched=resolved.matched if sum(counts) == resolved.total else None,
            target_count=len(resolved.groups),
            capped=resolved.capped,
            targets=[
                SeedGroupSummary(
                    target_id=group.target_id,
                    target_value=group.target_value,
                    scan_id=group.scan_id,
                    count=count,
                )
                for group, count in zip(resolved.groups, counts, strict=True)
            ],
            stage_titles=sorted(known[name].title for name in picked if name in known),
        )

    async def _resolve(self, selection: SeedSelection | None, project_id: UUID):
        if selection is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Select at least one asset to rescan.",
            )
        await self._named_scans(selection, project_id)
        try:
            resolved = await SeedSelectionService(self.session).resolve(
                selection, project_id
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
            ) from exc
        if not resolved.groups:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="The selection matched no assets in a completed scan.",
            )
        return resolved

    async def _accepted(self, groups, kind: str) -> None:
        """Refuse the seeds a launch would refuse."""
        for group in groups:
            target = await self.session.get(Target, group.target_id)
            if target is None:
                continue
            assets = [seed.model_dump() for seed in _seeds(group.values, kind)]
            problem = await target_seeds.launch_refusal(self.session, assets, target)
            if problem:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, detail=problem
                )

    async def _named_scans(self, selection: SeedSelection, project_id: UUID) -> None:
        named = {p.scan_id for p in selection.picks if p.scan_id is not None}
        if selection.query is not None:
            named.update(selection.query.scan_ids)
        if not named:
            return
        held = await self.session.scalar(
            select(func.count(Scan.id)).where(
                Scan.id.in_(named), Scan.project_id == project_id
            )
        )
        if held != len(named):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Scan not found."
            )

    @staticmethod
    def _anchor(parent: Scan) -> UUID:
        """Anchor to the census scan, one level up at most."""
        if parent.scope == ScanScope.FOCUSED.value and parent.parent_scan_id:
            return parent.parent_scan_id
        return parent.id

    async def rechecks(
        self, parent_scan_id: UUID, project_id: UUID
    ) -> list[RecheckRead]:
        """Every rescan of this run, newest first, one entry per asset it touched."""
        runs = (
            (
                await self.session.execute(
                    select(Scan)
                    .where(
                        Scan.parent_scan_id == parent_scan_id,
                        Scan.project_id == project_id,
                        not_(
                            func.coalesce(
                                cast(Scan.execution_config, JSONB).has_key(
                                    NEW_CHECKS_KEY
                                ),
                                false(),
                            )
                        ),
                    )
                    .order_by(Scan.created_at.desc())
                    .limit(_MAX_RUNS)
                )
            )
            .scalars()
            .all()
        )
        if not runs:
            return []
        rows = (
            (
                await self.session.execute(
                    select(AssetRecheck).where(
                        AssetRecheck.scan_id.in_([r.id for r in runs])
                    )
                )
            )
            .scalars()
            .all()
        )
        diffed = {(row.scan_id, row.asset_key): row for row in rows}
        known = stage_by_name()

        out: list[RecheckRead] = []
        for run in runs:
            config = run.execution_config or {}
            titles = [
                known[name].title
                for name, values in (config.get("stages") or {}).items()
                if name in known
                and name in RESCANNABLE_STAGES
                and (values or {}).get("enabled")
            ]
            duration = run_seconds(run)
            for asset_kind, key in seed_keys(config.get("seed_assets") or []):
                row = diffed.get((run.id, key))
                out.append(
                    RecheckRead(
                        id=row.id if row else run.id,
                        scan_id=run.id,
                        parent_scan_id=parent_scan_id,
                        dimension=config.get("_dimension") or "",
                        asset_kind=asset_kind,
                        asset_key=key,
                        changed=bool(row.changed) if row else False,
                        changes=row.changes if row else [],
                        created_at=run.created_at,
                        status=run.status,
                        stage_titles=sorted(titles),
                        duration_seconds=duration,
                    )
                )
        return out

    async def _parent(self, scan_id: UUID, project_id: UUID) -> Scan:
        scan = await self.session.get(Scan, scan_id)
        if scan is None or scan.project_id != project_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Scan not found."
            )
        if scan.status in SCAN_OPEN_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="The run has not finished. Wait for it to complete before rescanning.",
            )
        return scan

    @staticmethod
    def _stages(requested: list[str], dimension: str) -> list[str]:
        picked = list(dict.fromkeys(requested)) or list(stages_for(dimension))
        unknown = [name for name in picked if name not in RESCANNABLE_STAGES]
        if unknown:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"'{unknown[0]}' cannot run on chosen assets. "
                    f"Rescannable stages: {', '.join(sorted(RESCANNABLE_STAGES))}."
                ),
            )
        return picked

    async def _overrides(self, picked: list[str], data: RescanCreate) -> dict:
        known = stage_by_name()
        overrides = focused_overrides(picked)
        for name, values in (data.overrides or {}).items():
            if name in known and not known[name].catalog_hidden:
                overrides[name] = {**(overrides.get(name) or {}), **(values or {})}
        if data.template_ids and VULNERABILITY_STAGE in picked:
            overrides[VULNERABILITY_STAGE] = {
                **overrides[VULNERABILITY_STAGE],
                **await self._only_templates(data.template_ids),
            }
        return overrides

    async def _only_templates(self, template_ids: list[str]) -> dict:
        """Restrict the vulnerability scan to the selected checks."""
        rows = (
            (
                await self.session.execute(
                    select(VulnTemplate.id).where(
                        VulnTemplate.template_id.in_(template_ids)
                    )
                )
            )
            .scalars()
            .all()
        )
        if not rows:
            return {}
        return {
            "template_sets": [],
            "include_tags": [],
            "custom_templates": [str(row) for row in rows],
        }
