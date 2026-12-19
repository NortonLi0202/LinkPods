"""Deterministic discrete-event virtual clock (millisecond resolution)."""
from __future__ import annotations

from dataclasses import dataclass, field
import heapq
from typing import Callable


@dataclass(order=True)
class TimerHandle:
    fire_at_ms: int
    seq: int
    callback: Callable[[], None] = field(compare=False)
    label: str = field(default="", compare=False)
    cancelled: bool = field(default=False, compare=False)

    def cancel(self) -> None:
        self.cancelled = True


class VirtualClock:
    """Monotonic event-driven simulation clock with deterministic FIFO tie-breaking."""

    def __init__(self, start_ms: int = 0) -> None:
        self._now_ms = start_ms
        self._seq = 0
        self._queue: list[TimerHandle] = []

    @property
    def now_ms(self) -> int:
        return self._now_ms

    def schedule_in(self, delay_ms: int, callback: Callable[[], None], label: str = "") -> TimerHandle:
        return self.schedule_at(self._now_ms + max(0, int(delay_ms)), callback, label=label)

    def schedule_at(self, at_ms: int, callback: Callable[[], None], label: str = "") -> TimerHandle:
        target = max(self._now_ms, int(at_ms))
        self._seq += 1
        handle = TimerHandle(fire_at_ms=target, seq=self._seq, callback=callback, label=label)
        heapq.heappush(self._queue, handle)
        return handle

    def cancel(self, handle: TimerHandle | None) -> None:
        if handle is not None:
            handle.cancel()

    def advance_by(self, delta_ms: int) -> int:
        return self.advance_to(self._now_ms + max(0, int(delta_ms)))

    def advance_to(self, target_ms: int) -> int:
        executed = 0
        while self._queue and self._queue[0].fire_at_ms <= target_ms:
            handle = heapq.heappop(self._queue)
            if handle.cancelled:
                continue
            self._now_ms = handle.fire_at_ms
            handle.callback()
            executed += 1
        if target_ms > self._now_ms:
            self._now_ms = target_ms
        return executed

    def drain(self, max_events: int = 50000) -> int:
        executed = 0
        while self._queue and executed < max_events:
            handle = heapq.heappop(self._queue)
            if handle.cancelled:
                continue
            self._now_ms = handle.fire_at_ms
            handle.callback()
            executed += 1
        return executed

    def pending_count(self) -> int:
        return sum(1 for item in self._queue if not item.cancelled)
