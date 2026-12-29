"""Mobile app lookups for domain and URL targets."""

from uuid import UUID

from sqlalchemy import select

from app.celery import celery_app
from app.database import get_sync_session
from shared.definitions.mobile_apps import (
    LOOKUPS_OFF_REASON,
    NO_ANSWER,
    NOT_APPLICABLE_REASON,
    RATE_LIMITED,
)
from shared.enums.target import ENRICHMENT_FAILED
from shared.enums.task_status import TaskStatus
from shared.logging import get_logger
from shared.models.target import Target
from shared.services import mobile_apps
from tools.applinks.client import AppLinksClient
from tools.applinks.stores import StoreClient, listings

logger = get_logger(__name__)


def _resolve(
    session,
    client: AppLinksClient,
    target: Target,
    *,
    scan_id: UUID | None = None,
    keep_status: bool = False,
) -> tuple[bool, bool]:
    """Whether the lookup stored an answer, and whether a source rate limited it."""
    try:
        hosts = mobile_apps.candidate_hosts(session, target)
        session.commit()
        report = client.collect(hosts)
        if not report.answered:
            if not keep_status:
                reason = RATE_LIMITED if report.rate_limited else NO_ANSWER
                mobile_apps.mark(target, TaskStatus.FAILED, reason)
                session.commit()
            return False, report.rate_limited
        change = mobile_apps.store(session, target.id, report, scan_id=scan_id)
        mobile_apps.mark(target, TaskStatus.SUCCESS)
        session.commit()
    except Exception:
        logger.exception("mobile app lookup failed", target=str(target.id))
        session.rollback()
        if not keep_status:
            mobile_apps.mark(target, TaskStatus.FAILED, ENRICHMENT_FAILED)
            session.commit()
        return False, False
    _list_on_stores(session, target)
    if change is not None and change.added:
        try:
            mobile_apps.announce(session, target, change)
        except Exception:
            logger.warning("mobile app notification not sent", exc_info=True)
    return True, report.rate_limited


def _list_on_stores(session, target: Target) -> None:
    try:
        wanted = mobile_apps.unlisted(session, target.id)
        session.commit()
        if not wanted:
            return
        with StoreClient() as stores:
            found = listings(stores, wanted)
        mobile_apps.record_listings(session, target.id, found)
        session.commit()
    except Exception:
        session.rollback()
        logger.warning("store listings not read", exc_info=True)


def _look_up(session, targets: list[Target]) -> dict:
    counts = {"success": 0, "failed": 0, "skipped": 0}
    applicable: list[Target] = []
    for target in targets:
        if mobile_apps.lookup_host(target.target_value, target.target_type) is None:
            mobile_apps.mark(target, TaskStatus.NOT_APPLICABLE, NOT_APPLICABLE_REASON)
            counts["skipped"] += 1
        else:
            mobile_apps.mark(target, TaskStatus.QUERYING)
            applicable.append(target)
    session.commit()

    limited = False
    try:
        with AppLinksClient() as client:
            for target in applicable:
                if limited:
                    mobile_apps.mark(target, TaskStatus.FAILED, RATE_LIMITED)
                    session.commit()
                    counts["failed"] += 1
                    continue
                stored, limited = _resolve(session, client, target)
                counts["success" if stored else "failed"] += 1
    finally:
        stuck = [t for t in applicable if t.mobile_apps_status == TaskStatus.QUERYING]
        if stuck:
            session.rollback()
            for target in stuck:
                mobile_apps.mark(target, TaskStatus.FAILED, ENRICHMENT_FAILED)
            session.commit()
    return counts


@celery_app.task(
    name="app.tasks.mobile_apps.perform_mobile_app_lookups",
    max_retries=0,
    soft_time_limit=1500,
    time_limit=1800,
)
def perform_mobile_app_lookups(target_ids: list[str]) -> dict:
    """Look up a batch of targets, each across its own hosts."""
    if not target_ids:
        return {"success": 0, "failed": 0, "skipped": 0}

    with get_sync_session() as session:
        targets = list(
            session.scalars(select(Target).where(Target.id.in_(target_ids))).all()
        )
        if not mobile_apps.lookups_enabled(session):
            for target in targets:
                mobile_apps.mark(target, TaskStatus.SKIPPED, LOOKUPS_OFF_REASON)
            session.commit()
            return {"success": 0, "failed": 0, "skipped": len(targets)}
        return _look_up(session, targets)


@celery_app.task(
    name="app.tasks.mobile_apps.follow_up",
    max_retries=0,
    soft_time_limit=600,
    time_limit=900,
)
def follow_up(target_id: str, scan_id: str) -> dict:
    """Look a target up after a scan when its answer is stale or misses a host."""
    with get_sync_session() as session:
        target = session.get(Target, UUID(target_id))
        if target is None or not mobile_apps.lookups_enabled(session):
            return {"skipped": True}
        if not mobile_apps.due(session, target):
            return {"skipped": True}
        with AppLinksClient() as client:
            stored, _ = _resolve(
                session, client, target, scan_id=UUID(scan_id), keep_status=True
            )
        return {"stored": stored}
