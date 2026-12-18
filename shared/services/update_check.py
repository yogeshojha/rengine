"""Reads the published releases and records the ones newer than the install."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx
from sqlalchemy import delete, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from shared.config import APP_VERSION
from shared.definitions.updates import (
    CHECK_TIMEOUT_SECONDS,
    LIMIT_SPENT,
    MAX_ERROR_LENGTH,
    MAX_LISTED_RELEASES,
    MAX_NOTES_CHARS,
    MAX_RESPONSE_BYTES,
    MAX_VERSION_LENGTH,
    NO_ANSWER,
    REFUSED,
    RELEASE_COMMAND,
    RELEASE_NOTE,
    RELEASES_API,
    RELEASES_PER_CHECK,
    RELEASES_URL,
    SECURITY_HEADING,
    SOURCE_COMMANDS,
    SOURCE_NOTE,
    UNREADABLE,
    UPDATE_GUIDE_URL,
    InstallKind,
    UpdateStatus,
)
from shared.http import fetch
from shared.logging import get_logger
from shared.models.instance_settings import SINGLETON_KEY, InstanceSettings
from shared.models.release import Release, ReleaseRead, UpdateRead
from shared.services import locks
from shared.utils.datetime import utc_now
from shared.utils.release import bare_version, is_stable, release_key
from shared.utils.text import clip, strip_control

logger = get_logger(__name__)

_LIMITED = 429
_FORBIDDEN = 403


class UpdateCheckError(Exception):
    """A check that read no releases, worded for the Settings row."""


@dataclass(frozen=True)
class Published:
    version: str
    tag: str
    published_at: datetime | None
    notes: str
    security: bool


def _stamp(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        found = datetime.fromisoformat(value)
    except ValueError:
        return None
    return found if found.tzinfo else found.replace(tzinfo=UTC)


def _notes(value: object) -> str:
    text = strip_control(value if isinstance(value, str) else "")
    return clip(text.replace("\r\n", "\n").replace("\r", "\n").strip(), MAX_NOTES_CHARS)


def published(payload: object) -> list[Published]:
    """The stable releases in a GitHub releases answer."""
    if not isinstance(payload, list):
        raise UpdateCheckError(UNREADABLE)
    found: dict[str, Published] = {}
    for entry in payload:
        if not isinstance(entry, dict) or entry.get("draft") or entry.get("prerelease"):
            continue
        tag = entry.get("tag_name")
        if not isinstance(tag, str) or len(tag) > MAX_VERSION_LENGTH:
            continue
        key = release_key(tag)
        if key is None or not is_stable(key):
            continue
        notes = _notes(entry.get("body"))
        found[bare_version(tag)] = Published(
            version=bare_version(tag),
            tag=tag.strip(),
            published_at=_stamp(entry.get("published_at")),
            notes=notes,
            security=bool(SECURITY_HEADING.search(notes)),
        )
    return list(found.values())


def newer(found: list[Published], installed: str | None = None) -> list[Published]:
    """The releases above the installed version, newest first."""
    base = release_key(installed or APP_VERSION)
    if base is None:
        return []
    keyed = [(release_key(item.tag), item) for item in found]
    ahead = [(key, item) for key, item in keyed if key is not None and key > base]
    return [item for _, item in sorted(ahead, key=lambda pair: pair[0], reverse=True)]


def fetch_published() -> list[Published]:
    """Ask GitHub for the published releases."""
    try:
        body = fetch(
            f"{RELEASES_API}?per_page={RELEASES_PER_CHECK}",
            timeout=CHECK_TIMEOUT_SECONDS,
            max_bytes=MAX_RESPONSE_BYTES,
        )
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        spent = exc.response.headers.get("x-ratelimit-remaining") == "0"
        limited = status == _LIMITED or (status == _FORBIDDEN and spent)
        message = LIMIT_SPENT if limited else REFUSED.format(status=status)
        raise UpdateCheckError(message) from None
    except Exception:
        logger.debug("release list not fetched", exc_info=True)
        raise UpdateCheckError(NO_ANSWER) from None
    try:
        payload = json.loads(body)
    except ValueError:
        raise UpdateCheckError(UNREADABLE) from None
    return published(payload)


def _row(session: Session) -> InstanceSettings | None:
    return session.scalar(
        select(InstanceSettings).where(InstanceSettings.singleton_key == SINGLETON_KEY)
    )


def _settings(session: Session) -> InstanceSettings:
    row = _row(session)
    if row is not None:
        return row
    row = InstanceSettings(singleton_key=SINGLETON_KEY)
    session.add(row)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        row = _row(session)
        if row is None:
            raise
    return row


def comparable(installed: str | None = None) -> bool:
    """Whether the installed version is a release version."""
    return release_key(installed or APP_VERSION) is not None


def enabled(session: Session) -> bool:
    row = _row(session)
    return True if row is None else bool(row.update_checks)


def never_checked(session: Session) -> bool:
    """An instance with the check on and no answer stored."""
    if not comparable():
        return False
    row = _row(session)
    return row is None or (bool(row.update_checks) and row.update_checked_at is None)


def record(session: Session, found: list[Published]) -> None:
    """Replace the stored releases with what a check read."""
    row = _settings(session)
    with locks.unbounded(session):
        session.execute(
            text("SELECT pg_advisory_xact_lock(:key)"), {"key": locks.UPDATE_CHECK}
        )
    session.execute(delete(Release))
    session.add_all(
        Release(
            version=item.version,
            tag=item.tag,
            published_at=item.published_at,
            notes=item.notes,
            security=item.security,
        )
        for item in found
    )
    row.update_checked_at = utc_now()
    row.update_check_error = None
    session.commit()


def record_failure(session: Session, message: str) -> None:
    """Keep the stored releases and store why the check failed."""
    row = _settings(session)
    row.update_check_error = message[:MAX_ERROR_LENGTH]
    session.commit()


def run(session: Session) -> dict:
    """One check, for the daily job."""
    if not comparable():
        return {"skipped": UpdateStatus.UNSUPPORTED.value}
    if not enabled(session):
        return {"skipped": UpdateStatus.OFF.value}
    try:
        found = newer(fetch_published())
    except UpdateCheckError as exc:
        record_failure(session, str(exc))
        return {"failed": True, "reason": str(exc)}
    record(session, found)
    return {"newer": len(found), "latest": found[0].version if found else APP_VERSION}


def commands(install: InstallKind, release: Release) -> tuple[list[str], str | None]:
    """The lines that move an install of this kind to a release, and their note."""
    if install is InstallKind.RELEASE:
        return (
            [RELEASE_COMMAND.format(tag=release.tag)],
            RELEASE_NOTE.format(version=release.version),
        )
    if install is InstallKind.SOURCE:
        return list(SOURCE_COMMANDS), SOURCE_NOTE
    return [], None


def summary(
    settings: InstanceSettings | None,
    rows: list[Release],
    install: InstallKind,
    installed: str | None = None,
) -> UpdateRead:
    """Where the install stands against the stored releases."""
    installed = installed or APP_VERSION
    on = True if settings is None else bool(settings.update_checks)
    checked_at = None if settings is None else settings.update_checked_at
    base = release_key(installed)
    keyed = [(release_key(row.tag), row) for row in rows]
    ahead = sorted(
        ((key, row) for key, row in keyed if base and key is not None and key > base),
        key=lambda pair: pair[0],
        reverse=True,
    )
    if base is None:
        status = UpdateStatus.UNSUPPORTED
    elif not on:
        status = UpdateStatus.OFF
    elif ahead:
        status = UpdateStatus.AVAILABLE
    elif checked_at is None:
        status = UpdateStatus.UNCHECKED
    else:
        status = UpdateStatus.CURRENT
    shown = [row for _, row in ahead] if status is UpdateStatus.AVAILABLE else []
    latest = shown[0] if shown else None
    command, note = commands(install, latest) if latest else ([], None)
    return UpdateRead(
        status=status.value,
        enabled=on,
        installed=installed,
        latest=latest.version if latest else None,
        behind=len(shown),
        security=any(row.security for row in shown),
        releases=[
            ReleaseRead(
                version=row.version,
                tag=row.tag,
                published_at=row.published_at,
                url=f"{RELEASES_URL}/tag/{row.tag}",
                notes=row.notes,
                security=row.security,
            )
            for row in shown[:MAX_LISTED_RELEASES]
        ],
        checked_at=checked_at,
        error=settings.update_check_error if settings and on and base else None,
        install=install.value,
        command=command,
        command_note=note,
        guide_url=UPDATE_GUIDE_URL,
        releases_url=RELEASES_URL,
    )
