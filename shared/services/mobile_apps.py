"""Mobile apps per target: the hosts asked, storage and what a lookup changed."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from shared.definitions.domains import registrable_domain
from shared.definitions.mobile_apps import (
    MAX_CHANGE_APPS,
    MAX_ERROR_LENGTH,
    MAX_HOST_NAMES_READ,
    MAX_HOSTS,
    MAX_HOSTS_PER_APP,
    STALE_AFTER,
    STORE_RECHECK,
    ascii_host,
    hosts_for,
)
from shared.definitions.notifications import (
    AddedApp,
    MobileAppsAdded,
    mobile_apps_added,
)
from shared.enums.target import TargetType
from shared.enums.task_status import TaskStatus
from shared.models.instance_settings import SINGLETON_KEY, InstanceSettings
from shared.models.mobile_app import MobileApp, MobileAppChange, TargetMobileApps
from shared.models.subdomain import Subdomain
from shared.models.target import Target
from shared.services.notification_sync import SyncNotificationPublisher
from shared.utils.datetime import utc_now
from shared.utils.validation import dns_lookup_name
from tools.applinks.fold import by_reach, fold, ordered_grants
from tools.applinks.models import AppLinksReport
from tools.applinks.stores import StoreListing


def lookup_host(value: str, target_type: TargetType) -> str | None:
    """The hostname a target is looked up under, or None when it has none."""
    host = dns_lookup_name(value, target_type)
    return ascii_host(host) if host else None


def lookups_enabled(session: Session | None) -> bool:
    if session is None:
        return False
    value = session.scalar(
        select(InstanceSettings.mobile_app_lookups).where(
            InstanceSettings.singleton_key == SINGLETON_KEY
        )
    )
    return True if value is None else bool(value)


def stored(session: Session, target_id: UUID) -> TargetMobileApps | None:
    return session.scalar(
        select(TargetMobileApps).where(TargetMobileApps.target_id == target_id)
    )


def is_stale(record: TargetMobileApps | None) -> bool:
    return record is None or utc_now() - record.checked_at > STALE_AFTER


def mark(target: Target, status: TaskStatus, error: str | None = None) -> None:
    target.mobile_apps_status = status
    target.mobile_apps_error = error[:MAX_ERROR_LENGTH] if error else None
    target.updated_at = utc_now()


def candidate_hosts(session: Session, target: Target) -> list[str]:
    """The target's host, its www name, then its web assets, shortest names first."""
    host = lookup_host(target.target_value, target.target_type)
    if host is None:
        return []
    hosts = hosts_for(host, registrable_domain(host) == host)
    seen = set(hosts)
    names = session.scalars(
        select(Subdomain.name)
        .where(Subdomain.target_id == target.id, Subdomain.http_status.is_not(None))
        .group_by(Subdomain.name)
        .order_by(func.length(Subdomain.name), Subdomain.name)
        .limit(MAX_HOST_NAMES_READ)
    )
    found = {ascii_host(n) for n in names if n} - {None} - seen
    for name in sorted(found, key=by_reach):
        if len(hosts) >= MAX_HOSTS:
            break
        hosts.append(name)
    return hosts[:MAX_HOSTS]


def due(session: Session, target: Target) -> bool:
    """Whether the stored answer is stale or misses a host the target now has."""
    hosts = candidate_hosts(session, target)
    if not hosts:
        return False
    record = stored(session, target.id)
    if is_stale(record):
        return True
    return bool(set(hosts) - set(record.hosts or []))


def _changed(row: MobileApp) -> dict:
    return {
        "platform": row.platform,
        "identifier": row.identifier,
        "app_id": row.app_id,
        "team_id": row.team_id,
        "build": row.build,
        "hosts": list(row.hosts or []),
    }


def _lock_key(target_id: UUID) -> int:
    return int.from_bytes(target_id.bytes[:8], "big", signed=True)


def store(
    session: Session,
    target_id: UUID,
    report: AppLinksReport,
    *,
    scan_id: UUID | None = None,
) -> MobileAppChange | None:
    """Write what the lookup found. Returns what it added or removed after the first."""
    session.execute(select(func.pg_advisory_xact_lock(_lock_key(target_id))))
    now = utc_now()
    record = stored(session, target_id)
    first = record is None
    if record is None:
        record = TargetMobileApps(target_id=target_id, first_checked_at=now)
    previous_checked_at = None if first else record.checked_at
    asked_before = set(record.hosts or [])
    existing = {
        (row.platform, row.identifier): row
        for row in session.scalars(
            select(MobileApp).where(MobileApp.target_id == target_id)
        )
    }
    before = len(existing)
    added: list[MobileApp] = []
    baseline = 0
    found = {(app.platform, app.identifier): app for app in fold(report.apps)}
    for key, app in found.items():
        row = existing.get(key)
        hosts, grants = app.hosts, app.grants
        if row is None:
            row = MobileApp(
                target_id=target_id,
                platform=app.platform,
                identifier=app.identifier,
                app_id=app.app_id,
                team_id=app.team_id,
                build=app.build,
                first_seen=now,
            )
            if first or app.hosts & asked_before:
                added.append(row)
            else:
                row.first_seen = record.first_checked_at
                baseline += 1
        else:
            unasked = set(row.hosts or []) - report.settled(app.platform)
            if unasked:
                hosts = hosts | unasked
                grants = grants | set(row.grants or [])
        row.hosts = sorted(hosts, key=by_reach)[:MAX_HOSTS_PER_APP]
        row.grants = ordered_grants(grants)
        row.fingerprints = app.fingerprints
        row.last_seen = now
        session.add(row)
    removed = [
        row
        for key, row in existing.items()
        if key not in found and set(row.hosts or []) <= report.settled(row.platform)
    ]
    for row in removed:
        session.delete(row)

    record.checked_at = now
    record.hosts = list(report.hosts)
    record.hosts_failed = len(report.failed)
    session.add(record)
    if first or not (added or removed):
        return None
    change = MobileAppChange(
        target_id=target_id,
        scan_id=scan_id,
        checked_at=now,
        previous_checked_at=previous_checked_at,
        apps_from=before + baseline,
        apps_to=before + baseline + len(added) - len(removed),
        added=[_changed(row) for row in added[:MAX_CHANGE_APPS]],
        removed=[_changed(row) for row in removed[:MAX_CHANGE_APPS]],
    )
    session.add(change)
    return change


def unlisted(session: Session, target_id: UUID) -> list[tuple[str, str]]:
    """Platform and app ID of each app due a store lookup."""
    now = utc_now()
    rows = session.scalars(
        select(MobileApp).where(
            MobileApp.target_id == target_id, MobileApp.store_url.is_(None)
        )
    )
    return [
        (row.platform, row.app_id)
        for row in rows
        if row.store_checked_at is None or now - row.store_checked_at > STORE_RECHECK
    ]


def record_listings(
    session: Session,
    target_id: UUID,
    found: dict[tuple[str, str], StoreListing | None],
) -> None:
    """Write the store answers onto the target's apps."""
    now = utc_now()
    rows = session.scalars(
        select(MobileApp).where(
            MobileApp.target_id == target_id, MobileApp.store_url.is_(None)
        )
    )
    for row in rows:
        key = (row.platform, row.app_id)
        if key not in found:
            continue
        row.store_checked_at = now
        listing = found[key]
        if listing is not None:
            row.store_url = listing.url
            row.name = listing.name
            row.seller = listing.seller


def announce(session: Session, target: Target, change: MobileAppChange) -> None:
    """Notify about the apps a lookup added."""
    payload = mobile_apps_added(
        MobileAppsAdded(
            target_id=str(target.id),
            target=target.target_value,
            total=len(change.added),
            apps=[
                AddedApp(
                    identifier=app["identifier"],
                    platform=app["platform"],
                    build=app["build"],
                )
                for app in change.added
            ],
            scan_id=str(change.scan_id) if change.scan_id else None,
        )
    )
    if payload is None:
        return
    SyncNotificationPublisher().publish(
        session=session,
        type=payload["type"],
        severity=payload["severity"],
        title=payload["title"],
        message=payload["message"],
        metadata=payload["metadata"],
        project_id=target.project_id,
    )
