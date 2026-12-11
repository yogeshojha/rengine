"""Start times for tool processes spaced at a request rate."""

from __future__ import annotations

import threading
import time

from tools.runner.abort import StageAbortedError, active_abort

POLL_SECONDS = 1.0


class Pacer:
    """Process start times spaced at the stage's rate."""

    def __init__(self, rate: int | None) -> None:
        self.rate = rate
        self._next = time.monotonic()
        self._lock = threading.Lock()

    def slot(self, cost: int) -> float:
        """Reserve the start time of a process that sends `cost` requests."""
        now = time.monotonic()
        if not self.rate:
            return now
        with self._lock:
            start = max(self._next, now)
            self._next = start + cost / self.rate
        return start

    def wait_seconds(self) -> float:
        """Seconds until the next start is free."""
        if not self.rate:
            return 0.0
        with self._lock:
            return max(0.0, self._next - time.monotonic())

    def wait(self, cost: int) -> None:
        """Reserve a start and sleep until it, raising on the stage's abort check."""
        start = self.slot(cost)
        check = active_abort()
        while (left := start - time.monotonic()) > 0:
            if check is not None and check():
                raise StageAbortedError
            time.sleep(min(POLL_SECONDS, left))
