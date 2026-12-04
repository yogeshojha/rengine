from __future__ import annotations

import pytest

from tools.runner.abort import StageAbortedError, aborting_on
from tools.runner.pacing import Pacer

pytestmark = pytest.mark.pipeline


def test_starts_are_spaced_by_cost_over_rate():
    pacer = Pacer(10)
    first = pacer.slot(35)
    second = pacer.slot(35)
    assert second - first == pytest.approx(3.5)
    assert 3.0 < pacer.wait_seconds() <= 7.0


def test_no_rate_starts_at_once():
    pacer = Pacer(None)
    first = pacer.slot(10_000)
    assert pacer.slot(10_000) - first < 1
    assert pacer.wait_seconds() == 0


def test_a_wait_stops_on_the_abort_check():
    pacer = Pacer(1)
    pacer.slot(60)
    with aborting_on(lambda: True), pytest.raises(StageAbortedError):
        pacer.wait(1)


def test_the_first_wait_returns_at_once():
    pacer = Pacer(1)
    with aborting_on(lambda: True):
        pacer.wait(60)
