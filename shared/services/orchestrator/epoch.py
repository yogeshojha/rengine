"""The canvas generation a scan task belongs to."""

import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from shared.enums.activity import ActivityEvent
from shared.enums.scan import (
    SCAN_HALTED_STATUSES,
    SCAN_SETTLED_OR_PAUSED,
    ScanActivityStatus,
    ScanStatus,
)
from shared.models.activity_log import ActivityLog


def superseded(scan_epoch: int | None, task_epoch: int | None) -> bool:
    """True when the scan has moved past the canvas this task was queued for."""
    if task_epoch is None:
        return False
    return (scan_epoch or 0) != task_epoch


def stage_halted(
    status: str | None, scan_epoch: int | None, task_epoch: int | None
) -> bool:
    """True when a running stage must stop."""
    return (
        status is None
        or status in SCAN_HALTED_STATUSES
        or superseded(scan_epoch, task_epoch)
    )


def stage_opens(
    status: str | None, scan_epoch: int | None, task_epoch: int | None
) -> bool:
    """True when a stage task may open its activity row."""
    return status not in SCAN_SETTLED_OR_PAUSED and not superseded(
        scan_epoch, task_epoch
    )


def halt_record(
    status: str | None, scan_epoch: int | None, task_epoch: int | None
) -> ScanActivityStatus | None:
    """What a halted stage records, or None when its canvas was superseded."""
    if superseded(scan_epoch, task_epoch):
        return None
    if status == ScanStatus.PAUSED.value:
        return ScanActivityStatus.PAUSED
    return ScanActivityStatus.ABORTED


def resumed_at(session: Session, scan_id: uuid.UUID) -> datetime | None:
    """When the run was last resumed."""
    return session.scalar(
        select(func.max(ActivityLog.timestamp)).where(
            ActivityLog.scan_id == scan_id,
            ActivityLog.event_type == ActivityEvent.SCAN_RESUMED,
        )
    )
