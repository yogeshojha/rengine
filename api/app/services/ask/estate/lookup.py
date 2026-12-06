"""How the estate spells a value: technologies, networks, targets, tags."""

from __future__ import annotations

import ipaddress
import re
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.ask.estate.blocks import BlockError, dimension_of, groups
from app.services.ask.estate.dimensions import groupable
from app.services.ask.estate.scope import Resolved, target_clause
from app.services.program_coverage import ProgramCoverageService, host_of
from shared.definitions.ask import (
    FOLD_CHARS,
    MAX_LOOKUP_VALUES,
    MAX_PROGRAM_EXCLUSIONS,
    MAX_PROGRAM_TARGETS,
    BlockKind,
    TargetKey,
)
from shared.models.ask import AnswerBlock
from shared.models.organization import Organization
from shared.models.tag import Tag, TargetTag
from shared.models.target import Target, TargetOrganization

MAX_MEMBERS = 30
NO_PROGRAMS = "Bounty program scope is not available to this account."
LOOKUP_GROUPS = 1_000
_HOSTNAME = re.compile(r"[a-z0-9_-]+(\.[a-z0-9_-]+)+")
_SCHEME = re.compile(r"^[a-z][a-z0-9+.-]*://")
EXCLUDED_NOTE = (
    "The query leaves out the hosts the program lists out of scope. On services and "
    "addresses it leaves out the addresses those hosts resolve to."
)


async def _members(
    session: AsyncSession,
    project_id: uuid.UUID,
    link,
    column,
    row_id: uuid.UUID,
    resolved: Resolved,
) -> list[str]:
    stmt = (
        select(Target.target_value)
        .join(link, link.target_id == Target.id)
        .where(
            Target.project_id == project_id,
            column == row_id,
            Target.id.in_(resolved.targets),
        )
        .order_by(Target.target_value)
    )
    return list((await session.execute(stmt)).scalars().all())


async def _targets(
    session: AsyncSession, project_id: uuid.UUID, text: str, resolved: Resolved
) -> list[dict]:
    stmt = (
        select(Target.target_value)
        .where(
            Target.project_id == project_id,
            Target.id.in_(resolved.targets),
            func.lower(Target.target_value).contains(text.lower()),
        )
        .order_by(Target.target_value)
        .limit(MAX_LOOKUP_VALUES)
    )
    return [
        {"value": v, "query": target_clause([v])}
        for v in (await session.execute(stmt)).scalars().all()
    ]


async def _labels(
    session: AsyncSession,
    project_id: uuid.UUID,
    text: str,
    key: str,
    resolved: Resolved,
) -> list[dict]:
    if key == TargetKey.TAG.value:
        model, link, column = Tag, TargetTag, TargetTag.tag_id
    else:
        model, link, column = (
            Organization,
            TargetOrganization,
            TargetOrganization.organization_id,
        )
    stmt = (
        select(model.id, model.name)
        .where(
            model.project_id == project_id,
            func.lower(model.name).contains(text.lower()),
        )
        .order_by(model.name)
        .limit(MAX_LOOKUP_VALUES)
    )
    out = []
    for row in (await session.execute(stmt)).all():
        members = await _members(session, project_id, link, column, row.id, resolved)
        clause = target_clause(members)
        out.append(
            {
                "value": row.name,
                "targets": members[:MAX_MEMBERS],
                "target_count": len(members),
                "query": clause if clause and len(clause) <= FOLD_CHARS else None,
            }
        )
    return out


def _under(name: str, hosts: list[str]) -> bool:
    return any(name == host or name.endswith(f".{host}") for host in hosts)


def _excluded(identifiers: list[str], hosts: list[str]) -> tuple[str | None, int, int]:
    """The clause that leaves a program's exclusions out, how many it holds, how many not."""
    names: dict[str, bool] = {}
    left = 0
    for raw in identifiers:
        entry = _SCHEME.sub("", raw.strip().lower())
        name = host_of(entry)
        if not _under(name, hosts):
            continue
        try:
            ipaddress.ip_address(name)
        except ValueError:
            pass
        else:
            left += 1
            continue
        if "/" in entry.rstrip("/*") or not _HOSTNAME.fullmatch(name):
            left += 1
        elif name in names or len(names) < MAX_PROGRAM_EXCLUSIONS:
            names[name] = names.get(name, False) or entry.startswith("*.")
        else:
            left += 1
    if not names:
        return None, 0, left
    parts = [f"host=[{','.join(sorted(names))}]"]
    parts += [f"host:.{name}" for name in sorted(names) if names[name]]
    return f"not ({' or '.join(parts)})", len(names), left


async def _programs(
    session: AsyncSession, project_id: uuid.UUID, text: str, resolved: Resolved
) -> dict:
    """Bounty programs whose scope names a target in scope."""
    stmt = (
        select(Target.target_value)
        .where(Target.project_id == project_id, Target.id.in_(resolved.targets))
        .order_by(Target.target_value)
        .limit(MAX_PROGRAM_TARGETS)
    )
    by_host: dict[str, list[str]] = {}
    for value in (await session.execute(stmt)).scalars().all():
        by_host.setdefault(host_of(value), []).append(value)
    coverage = ProgramCoverageService(session)
    found = await coverage.every_for_hosts(set(by_host))
    programs: dict[uuid.UUID, dict] = {}
    for host, matches in found.items():
        for match in matches:
            entry = programs.setdefault(
                match.program_id,
                {
                    "value": match.name,
                    "platform": match.platform,
                    "offers_bounties": match.offers_bounties,
                    "in": set(),
                    "out": set(),
                    "hosts": set(),
                },
            )
            entry["in" if match.in_scope else "out"].update(by_host[host])
            if match.in_scope:
                entry["hosts"].add(host)
    low = text.casefold()
    kept = {
        program_id: entry
        for program_id, entry in programs.items()
        if not low or low in entry["value"].casefold()
    }
    listed = await coverage.out_of_scope(set(kept))
    out = []
    for program_id, entry in kept.items():
        inside, outside = sorted(entry.pop("in")), sorted(entry.pop("out"))
        hosts = sorted(entry.pop("hosts"))
        clause = target_clause(inside)
        without, held, left = _excluded(listed.get(program_id, []), hosts)
        narrowed = f"{clause} and {without}" if clause and without else clause
        if narrowed and len(narrowed) > FOLD_CHARS:
            narrowed, held, left = clause, 0, held + left
        out.append(
            entry
            | {
                "targets_in_scope": inside[:MAX_MEMBERS],
                "targets_out_of_scope": outside[:MAX_MEMBERS],
                "target_count": len(inside),
                "hosts_left_out": held,
                "exclusions_not_applied": left,
                "query": narrowed if narrowed and len(narrowed) <= FOLD_CHARS else None,
            }
        )
    out.sort(key=lambda e: (-e["target_count"], e["value"]))
    covered = {v for host in found for v in by_host[host]}
    return {
        "key": TargetKey.PROGRAM.value,
        "matches": out[:MAX_LOOKUP_VALUES],
        "programs_not_listed": max(0, len(out) - MAX_LOOKUP_VALUES),
        "targets_read": sum(len(v) for v in by_host.values()),
        "targets_not_read": max(0, len(resolved.targets) - MAX_PROGRAM_TARGETS),
        "targets_no_program_names": sum(len(v) for v in by_host.values())
        - len(covered),
        "note": EXCLUDED_NOTE,
    }


async def lookup(
    session: AsyncSession,
    project_id: uuid.UUID,
    resolved: Resolved,
    *,
    key: str,
    text: str,
    dimension: str | None = None,
    programs: bool = False,
) -> dict:
    """Values of a group key, a target, a tag, an organization or a program."""
    needle = " ".join((text or "").split())
    if key == TargetKey.PROGRAM.value:
        if not programs:
            raise BlockError(NO_PROGRAMS)
        return await _programs(session, project_id, needle, resolved)
    if not needle:
        msg = "Pass the text to look up."
        raise BlockError(msg)
    if key == TargetKey.TARGET.value:
        return {
            "key": key,
            "matches": await _targets(session, project_id, needle, resolved),
        }
    if key in (TargetKey.TAG.value, TargetKey.ORGANIZATION.value):
        return {
            "key": key,
            "matches": await _labels(session, project_id, needle, key, resolved),
        }
    dim = dimension_of(dimension)
    if not groupable(dim.key):
        msg = f"{dim.label} values cannot be looked up. Use a field in a query."
        raise BlockError(msg)
    block = AnswerBlock(
        id="lookup", kind=BlockKind.GROUPS.value, dimension=dim.key, group_by=key
    )
    data = await groups(session, project_id, resolved, block, cap=LOOKUP_GROUPS)
    low = needle.casefold()
    matches = [
        {"value": g.value, "label": g.label, "count": g.count, "query": g.query}
        for g in data.groups
        if low in g.label.casefold() or low in g.value.casefold()
    ][:MAX_LOOKUP_VALUES]
    return {"key": key, "dimension": dim.key, "matches": matches}
