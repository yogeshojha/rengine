"""The update check as the api serves it."""

from __future__ import annotations

import asyncio
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from shared.definitions.updates import MIN_CHECK_INTERVAL_SECONDS, InstallKind
from shared.models.instance_settings import SINGLETON_KEY, InstanceSettings
from shared.models.release import Release, UpdateRead
from shared.services import update_check
from shared.services.update_check import UpdateCheckError
from shared.utils.datetime import utc_now

_checking = asyncio.Lock()


def install_kind() -> InstallKind:
    """How this install was put on the host, read from the installer's .env."""
    if settings.RENGINE_SRC:
        return InstallKind.SOURCE
    if settings.RENGINE_TAG:
        return InstallKind.RELEASE
    return InstallKind.DEVELOPMENT


class UpdateService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def _settings(self) -> InstanceSettings | None:
        return await self.session.scalar(
            select(InstanceSettings).where(
                InstanceSettings.singleton_key == SINGLETON_KEY
            )
        )

    async def read(self) -> UpdateRead:
        row = await self._settings()
        releases = list((await self.session.execute(select(Release))).scalars())
        return update_check.summary(row, releases, install_kind())

    def _skips(self, row: InstanceSettings | None) -> bool:
        if not update_check.comparable():
            return True
        if row is None:
            return False
        if not row.update_checks:
            return True
        fresh = utc_now() - timedelta(seconds=MIN_CHECK_INTERVAL_SECONDS)
        return (
            row.update_check_error is None
            and row.update_checked_at is not None
            and row.update_checked_at > fresh
        )

    async def check(self) -> UpdateRead:
        async with _checking:
            if self._skips(await self._settings()):
                return await self.read()
            await self.session.commit()
            try:
                found = update_check.newer(
                    await asyncio.to_thread(update_check.fetch_published)
                )
            except UpdateCheckError as exc:
                await self.session.run_sync(update_check.record_failure, str(exc))
            else:
                await self.session.run_sync(update_check.record, found)
            return await self.read()
