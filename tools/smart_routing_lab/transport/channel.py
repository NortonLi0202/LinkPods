"""Fault-injecting L2CAP / AACP virtual transport with deterministic RNG."""
from __future__ import annotations

from dataclasses import dataclass, field
import random
from typing import Callable

from .clock import VirtualClock


@dataclass
class FaultProfile:
    """Configurable network/Bluetooth fault injection parameters."""

    base_latency_ms: int = 15
    jitter_ms: int = 10
    drop_prob: float = 0.0
    reorder_prob: float = 0.0
    duplicate_prob: float = 0.0
    truncate_prob: float = 0.0
    corrupt_prob: float = 0.0
    extra_reorder_delay_ms: int = 45
    duplicate_delay_ms: int = 25


@dataclass
class RecordedFrame:
    timestamp_ms: int
    src: str
    dst: str
    direction: str
    raw_hex: str
    fault: str = "none"


class VirtualTransport:
    """Delivers AACP frames between endpoints over VirtualClock with optional faults."""

    def __init__(
        self,
        clock: VirtualClock,
        *,
        seed: int = 0,
        faults: FaultProfile | None = None,
        record_frames: bool = True,
    ) -> None:
        self.clock = clock
        self.rng = random.Random(seed)
        self.faults = faults or FaultProfile()
        self.record_frames = record_frames
        self.frames: list[RecordedFrame] = []
        self._endpoints: dict[str, Callable[[str, bytes], None]] = {}
        self._link_up: dict[tuple[str, str], bool] = {}

    def register(self, endpoint_id: str, handler: Callable[[str, bytes], None]) -> None:
        self._endpoints[endpoint_id] = handler

    def set_link(self, a: str, b: str, up: bool) -> None:
        self._link_up[(a, b)] = up
        self._link_up[(b, a)] = up

    def is_link_up(self, a: str, b: str) -> bool:
        return self._link_up.get((a, b), False)

    def send(self, src: str, dst: str, payload: bytes, *, bypass_faults: bool = False) -> bool:
        if not self.is_link_up(src, dst) or dst not in self._endpoints:
            if self.record_frames:
                self.frames.append(RecordedFrame(self.clock.now_ms, src, dst, "TX_LINK_DOWN", payload.hex(), "link_down"))
            return False

        f = self.faults
        if not bypass_faults and f.drop_prob > 0.0 and self.rng.random() < f.drop_prob:
            if self.record_frames:
                self.frames.append(RecordedFrame(self.clock.now_ms, src, dst, "TX_DROPPED", payload.hex(), "drop"))
            return True

        data = bytes(payload)
        fault_tag = "none"

        if not bypass_faults and f.truncate_prob > 0.0 and len(data) > 6 and self.rng.random() < f.truncate_prob:
            cut = self.rng.randint(1, len(data) - 1)
            data = data[:cut]
            fault_tag = "truncate"
        elif not bypass_faults and f.corrupt_prob > 0.0 and len(data) > 4 and self.rng.random() < f.corrupt_prob:
            mut = bytearray(data)
            idx = self.rng.randint(4, len(mut) - 1)
            mut[idx] ^= 0xFF
            data = bytes(mut)
            fault_tag = "corrupt"

        delay = f.base_latency_ms
        if f.jitter_ms > 0:
            delay += self.rng.randint(0, f.jitter_ms)
        if not bypass_faults and f.reorder_prob > 0.0 and self.rng.random() < f.reorder_prob:
            delay += f.extra_reorder_delay_ms
            fault_tag = "reorder" if fault_tag == "none" else f"{fault_tag}+reorder"

        if self.record_frames:
            self.frames.append(RecordedFrame(self.clock.now_ms, src, dst, "TX", data.hex(), fault_tag))

        def _deliver(frame_bytes: bytes = data) -> None:
            if self.is_link_up(src, dst) and dst in self._endpoints:
                self._endpoints[dst](src, frame_bytes)

        self.clock.schedule_in(delay, _deliver, label=f"aacp:{src}->{dst}")

        if not bypass_faults and f.duplicate_prob > 0.0 and self.rng.random() < f.duplicate_prob:
            self.clock.schedule_in(delay + f.duplicate_delay_ms, _deliver, label=f"aacp-dup:{src}->{dst}")
            if self.record_frames:
                self.frames.append(RecordedFrame(self.clock.now_ms, src, dst, "TX_DUP", data.hex(), "duplicate"))

        return True
