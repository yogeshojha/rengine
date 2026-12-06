"""The sources each Ask subject reads beyond its own row."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, TypeVar

from sqlalchemy.exc import DBAPIError

from app.services.ask import (
    callback,
    certificate,
    history,
    investigated,
    leaks,
    related,
    render,
    run_setup,
    standing,
    tested,
)
from app.services.ask.source import Source
from shared.definitions.ask import AskPart
from shared.logging import get_logger
from shared.models.scan import Scan

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.services.ask.asset_context import AssetBundle
    from app.services.ask.software_context import SoftwareBundle
    from shared.models.vulnerability import VulnerabilityRead

logger = get_logger(__name__)
T = TypeVar("T")


@dataclass(frozen=True)
class Ask:
    """One subject's reads: where it sits and what the reply is built without."""

    session: AsyncSession
    project_id: uuid.UUID
    target_id: uuid.UUID
    scan_id: uuid.UUID
    without: frozenset[str] = frozenset()
    # a brief skips the reads over a target's runs on a web asset
    brief: bool = False
    programs: bool = False

    def wants(self, part: AskPart) -> bool:
        return part.value not in self.without

    async def held(self, load: Callable[[], Awaitable[T]]) -> T | None:
        """One read in a savepoint, or nothing when the database refuses it."""
        try:
            async with self.session.begin_nested():
                return await load()
        except DBAPIError as exc:
            logger.warning("ask source not read", error=type(exc.orig).__name__)
            return None

    async def alone(self, load: Callable[[], Awaitable[T]]) -> T | None:
        """A read that may roll the session back itself, or nothing when it fails."""
        try:
            return await load()
        except DBAPIError as exc:
            await self.session.rollback()
            logger.warning("ask source not read", error=type(exc.orig).__name__)
            return None


@dataclass
class Early:
    """What a web asset reads before its rows are loaded."""

    history: Source | None = None
    screenshot: dict | None = None


Build = Callable[[], Awaitable["Source | None"]]


async def _gathered(ask: Ask, builds: list[tuple[AskPart, Build]]) -> list[Source]:
    """Each wanted part's source. A part that fails is left out and logged."""
    out: list[Source] = []
    for part, build in builds:
        if not ask.wants(part):
            continue
        try:
            found = await build()
        except Exception as exc:
            logger.warning(
                "ask source failed", part=part.value, error=type(exc).__name__
            )
            continue
        if found is not None and not found.empty:
            out.append(found)
    return out


async def _programs(ask: Ask, host: str | None) -> list:
    if not ask.programs or not host:
        return []
    return await ask.held(lambda: standing.programs(ask.session, host)) or []


async def _setup(ask: Ask, *, finding: bool = False) -> Source | None:
    return run_setup.source(
        await ask.held(lambda: run_setup.load(ask.session, ask.scan_id)),
        finding=finding,
    )


async def for_finding(ask: Ask, v: VulnerabilityRead) -> list[Source]:
    session = ask.session

    async def past() -> Source | None:
        return await ask.alone(
            lambda: history.finding(
                session,
                project_id=ask.project_id,
                target_id=ask.target_id,
                template_id=v.template_id,
                host=v.host,
                fingerprint=v.fingerprint,
            )
        )

    async def scanned() -> Source | None:
        return tested.source(
            await ask.held(lambda: tested.handled(session, ask.scan_id, v.host, v.port))
        )

    async def stands() -> Source | None:
        return standing.source(await _programs(ask, v.host), v.tickets, finding=True)

    async def heard() -> Source | None:
        return callback.source(v)

    async def investigation() -> Source | None:
        return await ask.held(
            lambda: investigated.load(session, ask.target_id, v.fingerprint)
        )

    return await _gathered(
        ask,
        [
            (AskPart.HISTORY, past),
            (AskPart.TESTED, scanned),
            (AskPart.STANDING, stands),
            (AskPart.SETUP, lambda: _setup(ask, finding=True)),
            (AskPart.CALLBACK, heard),
            (AskPart.INVESTIGATION, investigation),
        ],
    )


async def asset_early(ask: Ask, name: str) -> Early:
    early = Early()
    if ask.brief:
        return early
    where = {"project_id": ask.project_id, "target_id": ask.target_id, "name": name}
    reads = (
        (AskPart.HISTORY, "history", history.web_asset),
        (AskPart.SCREENSHOT, "screenshot", history.screenshot),
    )
    for part, slot, read in reads:
        if not ask.wants(part):
            continue
        try:
            setattr(
                early, slot, await ask.alone(lambda r=read: r(ask.session, **where))
            )
        except Exception as exc:
            logger.warning(
                "ask source failed", part=part.value, error=type(exc).__name__
            )
    return early


async def for_asset(ask: Ask, bundle: AssetBundle, early: Early) -> list[Source]:
    session, sub = ask.session, bundle.sub
    name, cname, phash = sub.name, sub.cname, sub.screenshot_phash
    addresses = len(sub.resolved_ips or [])

    async def past() -> Source | None:
        return early.history

    async def scanned() -> Source | None:
        return tested.source(
            await ask.held(lambda: tested.handled(session, ask.scan_id, name)),
            asset=True,
        )

    async def stands() -> Source | None:
        return standing.source(await _programs(ask, name))

    async def presented() -> Source | None:
        cert = await ask.held(lambda: certificate.load(session, ask.scan_id, name))
        return certificate.source(cert, name=name, cname=cname, addresses=addresses)

    async def shared() -> Source | None:
        found = await ask.held(
            lambda: related.load(session, ask.project_id, ask.scan_id, name)
        )
        return related.source(found or [])

    async def rendered() -> Source | None:
        others, targets = await ask.held(
            lambda: render.alike(session, ask.scan_id, phash)
        ) or (0, 0)
        return render.source(
            captured=phash is not None,
            others=others,
            targets=targets,
            over_runs=early.screenshot,
        )

    async def leaked() -> Source | None:
        return await ask.held(
            lambda: leaks.load(
                session, scan_id=ask.scan_id, target_id=ask.target_id, name=name
            )
        )

    return await _gathered(
        ask,
        [
            (AskPart.HISTORY, past),
            (AskPart.TESTED, scanned),
            (AskPart.STANDING, stands),
            (AskPart.SETUP, lambda: _setup(ask)),
            (AskPart.CERTIFICATE, presented),
            (AskPart.RELATED, shared),
            (AskPart.SCREENSHOT, rendered),
            (AskPart.LEAKS, leaked),
        ],
    )


async def for_software(ask: Ask, bundle: SoftwareBundle) -> list[Source]:
    session, row = ask.session, bundle.row
    cve, host, port = row.cve, row.host, row.port

    async def past() -> Source | None:
        return await ask.held(
            lambda: history.software(session, target_id=ask.target_id, row=row)
        )

    async def scanned() -> Source | None:
        return tested.source(
            await ask.held(lambda: tested.handled(session, ask.scan_id, host, port))
        )

    async def checks() -> Source | None:
        scan = await session.get(Scan, ask.scan_id)
        if scan is None:
            return None
        return tested.checks_source(
            await ask.held(
                lambda: tested.checked(session, scan, cve=cve, host=host, port=port)
            )
        )

    return await _gathered(
        ask,
        [
            (AskPart.HISTORY, past),
            (AskPart.TESTED, scanned),
            (AskPart.TESTED, checks),
            (AskPart.SETUP, lambda: _setup(ask)),
        ],
    )
