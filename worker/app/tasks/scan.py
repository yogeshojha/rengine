"""Scan orchestrator tasks."""

import json
import re
import uuid
from datetime import timedelta

import redis
from celery import shared_task
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.celery import celery_app
from app.config import settings
from app.database import get_sync_session
from app.orchestrator import (
    apply_counts,
    build_canvas,
    build_step,
    finalize_scan_run,
    run_stage,
)
from shared.definitions.constants import SCAN_QUEUES
from shared.definitions.source_ip import SourceIpPhase
from shared.enums.scan import (
    ACTIVITY_TERMINAL_STATUSES,
    SCAN_HALTED_STATUSES,
    SCAN_SETTLED_OR_PAUSED,
    ScanActivityStatus,
    ScanStatus,
)
from shared.logging import get_logger
from shared.models.scan import Scan
from shared.models.scan_activity import ScanActivity
from shared.services import scan_admission, source_ip
from shared.services import worker_presence as presence
from shared.services.celery_dispatch import (
    dispatch_scan_run,
    dispatch_source_ip_check,
)
from shared.services.orchestrator import resumed_at, superseded
from shared.services.orchestrator.events import ScanEventPublisher
from shared.utils.datetime import utc_now
from stages.registry import get_stage, resume_point

logger = get_logger(__name__)

_DISPATCHED_TASK_IDS = 2

STALL_GRACE_SECONDS = 600
PENDING_GRACE_SECONDS = 300
STALL_ABANDON_SECONDS = settings.TASK_HARD_TIME_LIMIT
_INSPECT_TIMEOUT = 5.0
_ABANDON_REASON = "Worker stopped without a result."
_SCAN_ID_RE = re.compile(r"'scan_id': '([0-9a-f-]{36})'")

_broker_client: redis.Redis | None = None


@shared_task(bind=True, name="app.tasks.scan.run_scan", max_retries=0)
def run_scan(self, scan_id: str, epoch: int = 0) -> dict:
    """Orchestrator entrypoint: claim RUNNING, dispatch the stage canvas, then notify."""
    with get_sync_session() as session:
        scan = session.get(Scan, uuid.UUID(scan_id), with_for_update=True)
        if scan is None:
            logger.warning("scan %s not found", scan_id)
            return {"error": "scan not found"}
        refused = _launch_refused(session, scan, epoch)
        if refused is not None:
            session.commit()
            return refused

        was_pending = scan.status == ScanStatus.PENDING.value
        if was_pending:
            scan.status = ScanStatus.RUNNING.value
            scan.started_at = utc_now()
            scan.error = None

        try:
            result = build_canvas(scan_id, epoch).apply_async()
        except Exception as exc:
            logger.exception("scan %s canvas dispatch failed", scan_id)
            scan.status = ScanStatus.FAILED.value
            scan.error = f"Scan not queued: {exc}"[:2000]
            scan.completed_at = utc_now()
            apply_counts(session, scan)
            return {"error": "dispatch failed"}
        scan.celery_task_ids = [self.request.id, result.id]
        if was_pending and scan.source_ip is None:
            scan.source_ip = source_ip.initial(source_ip.lookups_enabled(session))
        session.commit()
        logger.info("scan %s canvas dispatched (root=%s)", scan_id, result.id)

        if was_pending:
            if source_ip.wants_check(scan.source_ip, SourceIpPhase.START):
                dispatch_source_ip_check(scan_id, SourceIpPhase.START.value)
            events = ScanEventPublisher(
                scan_id=scan_id, project_id=str(scan.project_id)
            )
            events.scan_started(status=scan.status, engine=scan.engine_name)
        return {"dispatched": True, "task_id": result.id}


def _launch_refused(session: Session, scan: Scan, epoch: int) -> dict | None:
    if superseded(scan.run_epoch, epoch):
        logger.info("launch of scan %s belongs to a superseded canvas", scan.id)
        return {"skipped": "superseded canvas"}
    if scan.status in SCAN_HALTED_STATUSES:
        logger.info("scan %s is %s, not launching", scan.id, scan.status)
        return {"skipped": scan.status}
    if (
        scan.status == ScanStatus.RUNNING.value
        and len(scan.celery_task_ids or []) >= _DISPATCHED_TASK_IDS
    ):
        logger.info("scan %s canvas already dispatched, skipping", scan.id)
        return {"skipped": "already dispatched"}
    if scan.status == ScanStatus.PENDING.value and not scan_admission.admits(
        session, scan
    ):
        logger.info("scan %s waits for a run slot", scan.id)
        return {"queued": True}
    return None


@shared_task(name="app.tasks.scan.run_scan_step", max_retries=0)
def run_scan_step(scan_id: str, epoch: int, steps: list[list[str]], index: int) -> dict:
    """Dispatch one step of the canvas once the step before it has settled."""
    with get_sync_session() as session:
        scan = session.get(Scan, uuid.UUID(scan_id), with_for_update=True)
        if scan is None:
            return {"error": "scan not found"}
        if superseded(scan.run_epoch, epoch):
            logger.info(
                "step %s belongs to a superseded canvas of scan %s", index, scan_id
            )
            return {"skipped": "superseded canvas", "step": index}
        if scan.status == ScanStatus.CANCELLED.value:
            index = len(steps)
        elif scan.status != ScanStatus.RUNNING.value:
            logger.info(
                "step %s not dispatched, scan %s is %s", index, scan_id, scan.status
            )
            return {"skipped": scan.status, "step": index}
        result = build_step(scan_id, epoch, steps, index).apply_async()
        scan.celery_task_ids = [*(scan.celery_task_ids or []), result.id]
        session.commit()
    logger.info("scan %s step %s dispatched (%s)", scan_id, index, result.id)
    return {"step": index, "task_id": result.id}


@shared_task(bind=True, name="app.tasks.scan.run_scan_stage", max_retries=0)
def run_scan_stage(self, scan_id: str, stage_name: str, epoch: int = 0) -> dict:
    """Run one stage with activity tracking."""
    spec = get_stage(stage_name)
    if spec is None:
        logger.warning("unknown scan stage %s", stage_name)
        return {"error": "unknown stage", "stage": stage_name}

    with get_sync_session() as session:
        scan = session.get(Scan, uuid.UUID(scan_id))
        if scan is None:
            return {"error": "scan not found"}
        if superseded(scan.run_epoch, epoch):
            logger.info(
                "stage %s belongs to a superseded canvas of scan %s",
                stage_name,
                scan_id,
            )
            return {"skipped": "superseded canvas", "stage": stage_name}
        if scan.status in SCAN_SETTLED_OR_PAUSED:
            logger.info(
                "stage %s not started, scan %s is %s", stage_name, scan_id, scan.status
            )
            return {"skipped": scan.status, "stage": stage_name}
        run_stage(session, scan, spec, celery_task_id=self.request.id, epoch=epoch)
    return {"stage": stage_name}


@shared_task(name="app.tasks.scan.finalize_scan", max_retries=0)
def finalize_scan(scan_id: str, epoch: int | None = None) -> dict:
    """Aggregate stage outcomes into the final scan status + terminal notif."""
    with get_sync_session() as session:
        scan = session.get(Scan, uuid.UUID(scan_id))
        if scan is None:
            return {"error": "scan not found"}
        if superseded(scan.run_epoch, epoch):
            logger.info("finalize of scan %s belongs to a superseded canvas", scan_id)
            return {"skipped": "superseded canvas"}
        finalize_scan_run(session, scan)
    return {"finalized": True, "scan_id": scan_id}


@shared_task(bind=True, name="app.tasks.scan.resume_scan", max_retries=0)
def resume_scan(self, scan_id: str, epoch: int) -> dict:
    """Dispatch a fresh canvas for a run the api has already moved back to RUNNING."""
    with get_sync_session() as session:
        scan = session.get(Scan, uuid.UUID(scan_id), with_for_update=True)
        if scan is None:
            logger.warning("scan %s not found", scan_id)
            return {"error": "scan not found"}
        if superseded(scan.run_epoch, epoch):
            logger.info("resume of scan %s belongs to a superseded canvas", scan_id)
            return {"skipped": "superseded canvas"}
        if scan.status != ScanStatus.RUNNING.value:
            logger.info("scan %s is %s, not resuming", scan_id, scan.status)
            return {"skipped": scan.status}

        level, done, left = resume_point(_activities(session, scan))
        scan.celery_task_ids = [*(scan.celery_task_ids or []), self.request.id]
        session.commit()

        try:
            result = build_canvas(
                scan_id, epoch, start_level=level, done=done
            ).apply_async()
        except Exception as exc:
            logger.exception("scan %s canvas dispatch failed on resume", scan_id)
            scan.status = ScanStatus.FAILED.value
            scan.error = f"Scan not resumed: {exc}"[:2000]
            scan.completed_at = utc_now()
            apply_counts(session, scan)
            return {"error": "dispatch failed"}
        scan.celery_task_ids = [*(scan.celery_task_ids or []), result.id]
        session.commit()
        logger.info("scan %s resumed at level %s (epoch %s)", scan_id, level, epoch)
        return {"resumed": True, "task_id": result.id, "stages_left": left}


@shared_task(name="app.tasks.scan.admit", max_retries=0)
def admit() -> dict:
    """Launch the pending scans whose turn has come."""
    with get_sync_session() as session:
        started = scan_admission.admit_waiting(session)
    return {"started": started}


@shared_task(name="app.tasks.scan.reap_stalled", max_retries=0)
def reap_stalled() -> dict:
    """Resume a RUNNING scan whose canvas died, and settle one that never comes back."""
    resumed = []
    abandoned = []
    with get_sync_session() as session:
        running = session.execute(
            select(Scan.id, Scan.run_epoch).where(
                Scan.status == ScanStatus.RUNNING.value
            )
        ).all()
        session.commit()
        before = _queued_scan_ids()
        if before is None:
            return {"skipped": "queue unreadable"}
        active = _active_task_ids()
        if active is None:
            return {"skipped": "no worker replied"}
        after = _queued_scan_ids()
        if after is None:
            return {"skipped": "queue unreadable"}
        queued = before | after
        requeued = _requeue_pending(session, queued)
        for scan_id, seen in running:
            if str(scan_id) in queued:
                continue
            scan = session.get(Scan, scan_id, populate_existing=True)
            if (
                scan is None
                or scan.status != ScanStatus.RUNNING.value
                or scan.run_epoch != seen
                or active.intersection(scan.celery_task_ids or [])
            ):
                continue
            resume = _resume_level(session, scan, active)
            if resume is None:
                continue
            level, done, idle = resume
            if idle >= STALL_ABANDON_SECONDS:
                if _abandon(session, scan.id, seen):
                    logger.error(
                        "scan %s abandoned after %.0fs with no task in flight",
                        scan.id,
                        idle,
                    )
                    abandoned.append(str(scan.id))
                continue
            locked = session.get(
                Scan, scan.id, with_for_update=True, populate_existing=True
            )
            if (
                locked is None
                or locked.status != ScanStatus.RUNNING.value
                or locked.run_epoch != seen
            ):
                session.commit()
                continue
            logger.warning(
                "scan %s stalled with no task in flight, resuming at level %s",
                locked.id,
                level,
            )
            locked.run_epoch = epoch = (locked.run_epoch or 0) + 1
            session.commit()
            build_canvas(
                str(locked.id), epoch, start_level=level, done=done
            ).apply_async()
            resumed.append(str(locked.id))
    return {"resumed": resumed, "abandoned": abandoned, "requeued": requeued}


def _requeue_pending(session: Session, queued: set[str]) -> list[str]:
    """Send the launch again for a PENDING scan whose turn has come and whose launch is nowhere in the queue."""
    cutoff = utc_now() - timedelta(seconds=PENDING_GRACE_SECONDS)
    requeued = []
    for scan in scan_admission.admissible(session):
        if str(scan.id) in queued or scan.created_at >= cutoff:
            continue
        try:
            dispatch_scan_run(str(scan.id), scan.run_epoch or 0)
        except Exception:
            logger.warning(
                "pending scan %s could not be queued again", scan.id, exc_info=True
            )
            continue
        logger.warning("pending scan %s had no launch queued, queued again", scan.id)
        requeued.append(str(scan.id))
    return requeued


def _abandon(session: Session, scan_id: uuid.UUID, seen: int | None) -> bool:
    """Close the ledger and hand the run to finalize."""
    scan = session.get(Scan, scan_id, with_for_update=True, populate_existing=True)
    if (
        scan is None
        or scan.status != ScanStatus.RUNNING.value
        or scan.run_epoch != seen
    ):
        session.commit()
        return False
    scan.run_epoch = epoch = (scan.run_epoch or 0) + 1
    session.execute(
        update(ScanActivity)
        .where(
            ScanActivity.scan_id == scan.id,
            ScanActivity.status.not_in(ACTIVITY_TERMINAL_STATUSES),
        )
        .values(
            status=ScanActivityStatus.FAILED.value,
            error=_ABANDON_REASON,
            completed_at=utc_now(),
        )
    )
    stages = session.scalar(
        select(func.count())
        .select_from(ScanActivity)
        .where(ScanActivity.scan_id == scan.id)
    )
    if stages:
        session.commit()
        finalize_scan.apply_async(kwargs={"scan_id": str(scan.id), "epoch": epoch})
        return True

    scan.status = ScanStatus.FAILED.value
    scan.error = _ABANDON_REASON
    scan.completed_at = utc_now()
    session.add(scan)
    session.commit()
    return True


def _broker() -> redis.Redis:
    global _broker_client  # noqa: PLW0603
    if _broker_client is None:
        _broker_client = redis.from_url(settings.celery_broker_url)
    return _broker_client


def _queued_scan_ids() -> set[str] | None:
    """The scans with a task still waiting in a scan queue."""
    try:
        client = _broker()
        keys = {key for queue in SCAN_QUEUES for key in client.keys(f"{queue}*")}
        raw = [
            m
            for key in keys
            if client.type(key) == b"list"
            for m in client.lrange(key, 0, -1)
        ]
    except Exception:
        logger.warning("stall check could not read the scan queues", exc_info=True)
        return None
    ids: set[str] = set()
    for message in raw:
        try:
            kwargs = json.loads(message)["headers"]["kwargsrepr"]
        except (ValueError, KeyError, TypeError):
            continue
        match = _SCAN_ID_RE.search(kwargs)
        if match:
            ids.add(match.group(1))
    return ids


def _active_task_ids() -> set[str] | None:
    try:
        replies = celery_app.control.inspect(timeout=_INSPECT_TIMEOUT).active()
    except Exception:
        logger.warning("stall check could not inspect the workers", exc_info=True)
        return None
    if not replies:
        return None
    live = presence.live_workers()
    if live is None:
        return None
    silent = live - replies.keys()
    if silent:
        logger.warning(
            "stall check skipped, scan workers did not reply: %s", sorted(silent)
        )
        return None
    return {t.get("id") for tasks in replies.values() for t in tasks}


def _activities(session: Session, scan: Scan) -> list[ScanActivity]:
    return list(
        session.execute(select(ScanActivity).where(ScanActivity.scan_id == scan.id))
        .scalars()
        .all()
    )


def _resume_level(
    session: Session, scan: Scan, active: set[str]
) -> tuple[int, set[str], float] | None:
    rows = _activities(session, scan)
    if any(
        r.status not in ACTIVITY_TERMINAL_STATUSES and r.celery_task_id in active
        for r in rows
    ):
        return None
    last = max(
        (r.completed_at or r.started_at or r.created_at for r in rows),
        default=scan.started_at or scan.created_at,
    )
    resumed = resumed_at(session, scan.id)
    if resumed is not None:
        last = max(last, resumed)
    idle = (utc_now() - last).total_seconds()
    if idle < STALL_GRACE_SECONDS:
        return None
    level, done, _left = resume_point(rows)
    return level, done, idle
