"""A target's mobile apps and what each lookup changed."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.definitions.mobile_apps import (
    MAX_CHANGES_SHOWN,
    NEW_FOR,
    Build,
    Platform,
)
from shared.models.mobile_app import (
    ChangedApp,
    MobileApp,
    MobileAppChange,
    MobileAppChangeRead,
    MobileAppRead,
    MobileAppsBetween,
    MobileAppsSummary,
    TargetMobileApps,
    TargetMobileAppsRead,
)
from shared.utils.datetime import utc_now
from tools.applinks.fold import platform_rank


def is_new(first_seen: datetime, first_checked_at: datetime, now: datetime) -> bool:
    """Added after the target's first lookup, within NEW_FOR."""
    return first_seen > first_checked_at and now - first_seen <= NEW_FOR


def net(changes: list[MobileAppChange]) -> MobileAppsBetween:
    """Apps added and removed across the changes, oldest first."""
    added: set[tuple[str, str]] = set()
    removed: set[tuple[str, str]] = set()
    for change in changes:
        for gained, lost, apps in (
            (added, removed, change.added),
            (removed, added, change.removed),
        ):
            for app in apps or []:
                key = (app.get("platform", ""), app.get("identifier", ""))
                if key in lost:
                    lost.discard(key)
                else:
                    gained.add(key)
    return MobileAppsBetween(added=len(added), removed=len(removed))


class MobileAppsService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def _record(self, target_id: UUID) -> TargetMobileApps | None:
        return await self.session.scalar(
            select(TargetMobileApps).where(TargetMobileApps.target_id == target_id)
        )

    async def _apps(self, target_id: UUID) -> list[MobileApp]:
        rows = await self.session.scalars(
            select(MobileApp).where(MobileApp.target_id == target_id)
        )
        return sorted(
            rows,
            key=lambda r: (platform_rank(r.platform), r.app_id, r.identifier),
        )

    def _summary(
        self, record: TargetMobileApps, apps: list[MobileApp]
    ) -> MobileAppsSummary:
        now = utc_now()
        return MobileAppsSummary(
            checked_at=record.checked_at,
            hosts_checked=len(record.hosts or []),
            hosts_failed=record.hosts_failed,
            total=len(apps),
            ios=sum(1 for a in apps if a.platform == Platform.IOS.value),
            android=sum(1 for a in apps if a.platform == Platform.ANDROID.value),
            not_production=sum(1 for a in apps if a.build != Build.PRODUCTION.value),
            new=sum(
                1 for a in apps if is_new(a.first_seen, record.first_checked_at, now)
            ),
        )

    async def summary(self, target_id: UUID) -> MobileAppsSummary | None:
        record = await self._record(target_id)
        if record is None:
            return None
        return self._summary(record, await self._apps(target_id))

    async def _changes(self, target_id: UUID) -> list[MobileAppChangeRead]:
        rows = await self.session.scalars(
            select(MobileAppChange)
            .where(MobileAppChange.target_id == target_id)
            .order_by(MobileAppChange.checked_at.desc())
            .limit(MAX_CHANGES_SHOWN)
        )
        return [
            MobileAppChangeRead(
                id=row.id,
                scan_id=row.scan_id,
                checked_at=row.checked_at,
                previous_checked_at=row.previous_checked_at,
                apps_from=row.apps_from,
                apps_to=row.apps_to,
                added=[ChangedApp.model_validate(a) for a in row.added or []],
                removed=[ChangedApp.model_validate(a) for a in row.removed or []],
            )
            for row in rows
        ]

    async def report(self, target_id: UUID) -> TargetMobileAppsRead | None:
        record = await self._record(target_id)
        if record is None:
            return None
        apps = await self._apps(target_id)
        now = utc_now()
        summary = self._summary(record, apps)
        return TargetMobileAppsRead(
            **summary.model_dump(),
            first_checked_at=record.first_checked_at,
            hosts=list(record.hosts or []),
            declaring_hosts=len(
                {host for app in apps for host in app.hosts or []}
                & set(record.hosts or [])
            ),
            apps=[
                MobileAppRead(
                    platform=app.platform,
                    identifier=app.identifier,
                    app_id=app.app_id,
                    team_id=app.team_id,
                    build=app.build,
                    fingerprints=app.fingerprints,
                    hosts=list(app.hosts or []),
                    grants=list(app.grants or []),
                    name=app.name,
                    seller=app.seller,
                    store_url=app.store_url,
                    first_seen=app.first_seen,
                    is_new=is_new(app.first_seen, record.first_checked_at, now),
                )
                for app in apps
            ],
            changes=await self._changes(target_id),
        )

    async def between(
        self,
        target_id: UUID,
        after: datetime,
        until: datetime,
        *,
        older_scan: UUID,
        newer_scan: UUID,
    ) -> MobileAppsBetween:
        """What lookups after the older run, up to the newer run's own, changed."""
        rows = await self.session.scalars(
            select(MobileAppChange)
            .where(
                MobileAppChange.target_id == target_id,
                or_(
                    MobileAppChange.scan_id.is_(None),
                    MobileAppChange.scan_id != older_scan,
                ),
                or_(
                    MobileAppChange.scan_id == newer_scan,
                    (MobileAppChange.checked_at > after)
                    & (MobileAppChange.checked_at <= until),
                ),
            )
            .order_by(MobileAppChange.checked_at)
        )
        return net(list(rows.all()))
