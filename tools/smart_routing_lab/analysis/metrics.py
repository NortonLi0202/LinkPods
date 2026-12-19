"""Simulation metrics aggregation (strictly separated from real-device metrics)."""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any


@dataclass
class ScenarioOutcome:
    name: str
    passed: bool
    seed: int
    strategy: str
    handoffs_attempted: int = 0
    handoffs_succeeded: int = 0
    decision_latencies_ms: list[int] = field(default_factory=list)
    switch_latencies_ms: list[int] = field(default_factory=list)
    repeat_preemptions: int = 0
    invalid_connects: int = 0
    wrong_yields: int = 0
    abnormal_states: int = 0
    recoveries_attempted: int = 0
    recoveries_succeeded: int = 0
    notes: str = ""
    failure_trace: list[str] = field(default_factory=list)


def _percentile(values: list[int], pct: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(math.ceil((pct / 100.0) * len(s))) - 1))
    return float(s[idx])


def aggregate_outcomes(outcomes: list[ScenarioOutcome]) -> dict[str, Any]:
    total = len(outcomes)
    passed = sum(1 for o in outcomes if o.passed)
    h_att = sum(o.handoffs_attempted for o in outcomes)
    h_ok = sum(o.handoffs_succeeded for o in outcomes)
    rec_att = sum(o.recoveries_attempted for o in outcomes)
    rec_ok = sum(o.recoveries_succeeded for o in outcomes)
    dec_lat = [v for o in outcomes for v in o.decision_latencies_ms]
    sw_lat = [v for o in outcomes for v in o.switch_latencies_ms]

    failures = [
        {
            "name": o.name,
            "seed": o.seed,
            "strategy": o.strategy,
            "notes": o.notes,
            "minimal_trace": o.failure_trace[:20],
        }
        for o in outcomes
        if not o.passed
    ]

    return {
        "metric_scope": "SIMULATED_OFFLINE_ONLY",
        "rounds_total": total,
        "rounds_passed": passed,
        "round_pass_rate": round((passed / total) * 100.0, 3) if total else 0.0,
        "handoffs_attempted": h_att,
        "handoffs_succeeded": h_ok,
        "handoff_success_rate": round((h_ok / h_att) * 100.0, 3) if h_att else 100.0,
        "decision_latency_ms": {
            "p50": _percentile(dec_lat, 50),
            "p95": _percentile(dec_lat, 95),
            "max": float(max(dec_lat)) if dec_lat else 0.0,
        },
        "simulated_switch_latency_ms": {
            "p50": _percentile(sw_lat, 50),
            "p95": _percentile(sw_lat, 95),
            "max": float(max(sw_lat)) if sw_lat else 0.0,
        },
        "repeat_preemptions": sum(o.repeat_preemptions for o in outcomes),
        "invalid_connects": sum(o.invalid_connects for o in outcomes),
        "wrong_yields": sum(o.wrong_yields for o in outcomes),
        "abnormal_states": sum(o.abnormal_states for o in outcomes),
        "recoveries_attempted": rec_att,
        "recoveries_succeeded": rec_ok,
        "auto_recovery_rate": round((rec_ok / rec_att) * 100.0, 3) if rec_att else 100.0,
        "sample_failures": failures[:10],
    }
