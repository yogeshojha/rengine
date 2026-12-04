from __future__ import annotations

import pytest

from shared.enums.scan import ScanActivityStatus, ScanStatus
from shared.models.scan_activity import ScanActivity
from shared.services.orchestrator import (
    aggregate_status,
    halt_record,
    stage_halted,
    stage_opens,
    stages_done,
    superseded,
)
from stages.registry import ordered_levels, resume_level

pytestmark = pytest.mark.pipeline


def _row(name: str, status: str) -> ScanActivity:
    return ScanActivity(name=name, title=name, status=status)


def _names(level: int) -> set[str]:
    return {spec.name for lvl in ordered_levels()[:level] for spec in lvl}


def test_a_paused_stage_is_not_done():
    assert stages_done([_row("http_probe", ScanActivityStatus.PAUSED.value)]) == set()


def test_a_paused_stage_leaves_the_run_unsettled():
    rows = [
        _row("subdomain_discovery", ScanActivityStatus.SUCCESS.value),
        _row("http_probe", ScanActivityStatus.PAUSED.value),
    ]

    assert aggregate_status(rows) == ScanStatus.RUNNING.value


def test_a_superseded_paused_row_does_not_cancel_the_resumed_run():
    rows = [
        _row("http_probe", ScanActivityStatus.SKIPPED.value),
        _row("http_probe", ScanActivityStatus.SUCCESS.value),
    ]

    assert aggregate_status(rows) == ScanStatus.COMPLETED.value
    assert stages_done(rows) == {"http_probe"}


def test_an_aborted_stage_still_cancels_the_run():
    rows = [_row("http_probe", ScanActivityStatus.ABORTED.value)]

    assert aggregate_status(rows) == ScanStatus.CANCELLED.value


def test_a_run_with_nothing_done_resumes_at_the_first_level():
    assert resume_level(frozenset()) == 0


def test_a_run_with_every_stage_done_resumes_past_the_last_level():
    assert resume_level(frozenset(_names(len(ordered_levels())))) == len(
        ordered_levels()
    )


@pytest.mark.parametrize("level", range(1, len(ordered_levels())))
def test_a_finished_level_is_not_run_again(level):
    assert resume_level(frozenset(_names(level))) == level


def test_a_paused_stage_sets_the_resume_level_to_its_own():
    done = _names(1)
    paused = next(spec.name for spec in ordered_levels()[1])
    rows = [_row(name, ScanActivityStatus.SUCCESS.value) for name in done]
    rows.append(_row(paused, ScanActivityStatus.PAUSED.value))

    assert resume_level(frozenset(stages_done(rows))) == 1


# ---------- the canvas epoch ----------


def test_a_task_from_the_current_canvas_runs():
    assert superseded(3, 3) is False


@pytest.mark.parametrize("task_epoch", [0, 1, 2])
def test_a_task_from_a_torn_down_canvas_is_refused(task_epoch):
    assert superseded(3, task_epoch) is True


def test_a_task_ahead_of_the_scan_is_refused():
    assert superseded(1, 2) is True


def test_a_legacy_row_with_no_epoch_reads_as_zero():
    assert superseded(None, 0) is False
    assert superseded(None, 1) is True


def test_a_task_that_carries_no_epoch_always_runs():
    assert superseded(0, None) is False
    assert superseded(7, None) is False


# ---------- a stage in flight ----------


def test_a_stage_of_the_current_canvas_keeps_running():
    assert stage_halted(ScanStatus.RUNNING.value, 2, 2) is False


def test_a_stage_missing_a_short_pause_stops_once_the_run_is_resumed():
    assert stage_halted(ScanStatus.RUNNING.value, 3, 2) is True


@pytest.mark.parametrize(
    "status",
    [
        ScanStatus.PAUSED.value,
        ScanStatus.CANCELLED.value,
        ScanStatus.COMPLETED.value,
        ScanStatus.FAILED.value,
        None,
    ],
)
def test_a_stage_stops_on_a_run_that_is_not_running(status):
    assert stage_halted(status, 1, 1) is True


def test_a_stage_with_no_epoch_follows_the_status_alone():
    assert stage_halted(ScanStatus.RUNNING.value, 4, None) is False


# ---------- a stage task opening its row ----------


def test_a_stage_task_of_the_current_canvas_opens_its_row():
    assert stage_opens(ScanStatus.RUNNING.value, 2, 2) is True


def test_a_stage_task_queued_before_a_resume_opens_no_row():
    assert stage_opens(ScanStatus.RUNNING.value, 3, 2) is False


@pytest.mark.parametrize(
    "status",
    [ScanStatus.PAUSED.value, ScanStatus.COMPLETED.value, ScanStatus.FAILED.value],
)
def test_a_stage_task_opens_no_row_on_a_paused_or_settled_run(status):
    assert stage_opens(status, 1, 1) is False


def test_a_cancelled_run_opens_the_row_that_records_the_abort():
    assert stage_opens(ScanStatus.CANCELLED.value, 1, 1) is True


# ---------- what a halted stage records ----------


def test_a_stage_halted_by_a_pause_records_paused():
    assert halt_record(ScanStatus.PAUSED.value, 2, 2) is ScanActivityStatus.PAUSED


def test_a_stage_halted_by_a_cancel_records_aborted():
    assert halt_record(ScanStatus.CANCELLED.value, 2, 2) is ScanActivityStatus.ABORTED


def test_a_stage_of_a_resumed_run_records_nothing():
    assert halt_record(ScanStatus.RUNNING.value, 3, 2) is None


def test_a_stage_superseded_while_paused_again_records_nothing():
    assert halt_record(ScanStatus.PAUSED.value, 3, 2) is None


def test_a_stage_with_no_epoch_records_the_status():
    assert halt_record(ScanStatus.PAUSED.value, 5, None) is ScanActivityStatus.PAUSED
