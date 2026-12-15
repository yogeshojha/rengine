"""Census and coverage predicates for scans."""

from __future__ import annotations

from functools import lru_cache

from sqlalchemy import and_, exists, func, select

from shared.definitions.surface import SURFACE_KINDS, SURFACE_ORDER, SurfaceDimension
from shared.definitions.threat_intel import FeedKind
from shared.definitions.vulnerabilities import Scanner
from shared.enums.scan import ScanActivityStatus, ScanScope, ScanStatus, StageRole
from shared.models.scan import Scan
from shared.models.scan_activity import ScanActivity
from shared.models.threat_intel import ThreatFeed


def census_only(model=Scan):
    """Runs that describe a target's whole surface."""
    return model.scope == ScanScope.FULL.value


def ran_stages(model=Scan):
    """Runs that started a stage."""
    return exists(select(1).where(ScanActivity.scan_id == model.id))


def staged_census(model=Scan):
    """Census runs that started a stage."""
    return and_(census_only(model), ran_stages(model))


def basis_run(model=Scan):
    """Completed census runs that started a stage."""
    return and_(model.status == ScanStatus.COMPLETED.value, staged_census(model))


@lru_cache(maxsize=1)
def producing_stages() -> dict[str, frozenset[str]]:
    """Dimension -> every stage that can write its rows."""
    from stages.registry import stages  # noqa: PLC0415

    out: dict[str, set[str]] = {key: set() for key in SURFACE_ORDER}
    for spec in stages():
        for key, kinds in SURFACE_KINDS.items():
            if spec.produces & kinds:
                out[key].add(spec.name)
    return {key: frozenset(names) for key, names in out.items()}


@lru_cache(maxsize=1)
def covering_stages() -> dict[str, frozenset[str]]:
    """Dimension -> the stages whose success means the dimension was scanned."""
    from stages.registry import stages  # noqa: PLC0415

    capability = {s.name for s in stages() if s.role == StageRole.CAPABILITY.value}
    always = {s.name for s in stages() if s.always_on}
    producing = producing_stages()
    out = {key: (names & capability) or names for key, names in producing.items()}
    software = SurfaceDimension.SOFTWARE.value
    out[software] = producing[software] & (capability | always)
    return out


def run_target_type(scan: Scan) -> str | None:
    """The target type the run was launched with."""
    return (scan.execution_config or {}).get("target_type") or None


def latest_statuses(rows) -> dict[str, str]:
    """Each stage's last status; a skip never replaces an earlier attempt."""
    skipped = ScanActivityStatus.SKIPPED.value
    out: dict[str, str] = {}
    for name, state in rows:
        if state == skipped and out.get(name, skipped) != skipped:
            continue
        out[name] = state
    return out


@lru_cache(maxsize=64)
def deciding_stages(dimension: str, target_type: str | None) -> frozenset[str]:
    """Covering stages that apply to the target type, else its producers that do."""
    from stages.registry import stage_by_name  # noqa: PLC0415

    known = stage_by_name()

    def applying(names: frozenset[str]) -> frozenset[str]:
        return frozenset(
            name
            for name in names
            if target_type is None
            or name not in known
            or target_type in known[name].applies_to
        )

    return applying(covering_stages()[dimension]) or applying(
        producing_stages()[dimension]
    )


def finished_clean(
    statuses: dict[str, str], dimension: str, target_type: str | None = None
) -> bool:
    """Every deciding stage that ran succeeded, and at least one ran."""
    skipped = ScanActivityStatus.SKIPPED.value
    states = [
        statuses[name]
        for name in deciding_stages(dimension, target_type)
        if statuses.get(name) not in (None, skipped)
    ]
    return bool(states) and all(s == ScanActivityStatus.SUCCESS.value for s in states)


def corpus_loaded():
    """The NVD corpus holds rows to match software against."""
    return exists(
        select(1).where(ThreatFeed.kind == FeedKind.NVD.value, ThreatFeed.rows > 0)
    )


def covers(model, dimension: str):
    """The scan wrote covering rows for the dimension, or a covering stage succeeded."""
    rows = select(1).where(model.scan_id == Scan.id)
    if dimension == SurfaceDimension.VULNERABILITIES.value:
        rows = rows.where(model.scanner != Scanner.RENGINE.value)
    staged = exists(
        select(1).where(
            ScanActivity.scan_id == Scan.id,
            ScanActivity.status == ScanActivityStatus.SUCCESS.value,
            ScanActivity.name.in_(covering_stages()[dimension]),
        )
    )
    if dimension == SurfaceDimension.SOFTWARE.value:
        staged = and_(staged, corpus_loaded())
    return exists(rows) | staged


def run_started(model=Scan):
    """When a run started, or when it was created if it never started."""
    return func.coalesce(model.started_at, model.created_at)


def newest_covering(model, dimension: str):
    """The newest census run of each target that covered the dimension."""
    started = run_started()
    return (
        select(
            Scan.id,
            Scan.target_id,
            Scan.project_id,
            Scan.status,
            started.label("at"),
        )
        .where(census_only(), covers(model, dimension))
        .distinct(Scan.target_id)
        .order_by(Scan.target_id, started.desc())
    )


@lru_cache(maxsize=1)
def observing_stages() -> dict[str, frozenset[str]]:
    """Dimension -> the stages whose outcome says whether a run observed its state."""
    from stages.registry import stages  # noqa: PLC0415

    always = {s.name for s in stages() if s.always_on}
    producing = producing_stages()
    covering = covering_stages()
    return {key: covering[key] | (names & always) for key, names in producing.items()}


@lru_cache(maxsize=1)
def required_stages() -> dict[str, frozenset[str]]:
    """Dimension -> the always-on stages that observe it."""
    from stages.registry import stages  # noqa: PLC0415

    always = {s.name for s in stages() if s.always_on}
    return {key: names & always for key, names in observing_stages().items()}


def observed(dimension: str, model=Scan):
    """A covering stage succeeded and every always-on stage observing the dimension ran."""
    ran = (ScanActivityStatus.SUCCESS.value, ScanActivityStatus.PARTIAL.value)
    clauses = [
        exists(
            select(1).where(
                ScanActivity.scan_id == model.id,
                ScanActivity.status == ScanActivityStatus.SUCCESS.value,
                ScanActivity.name.in_(covering_stages()[dimension]),
            )
        )
    ]
    clauses += [
        exists(
            select(1).where(
                ScanActivity.scan_id == model.id,
                ScanActivity.name == name,
                ScanActivity.status.in_(ran),
            )
        )
        for name in sorted(required_stages()[dimension])
    ]
    return and_(*clauses)
