"""Automated Markdown and JSON report formatter for Smart Routing Lab experiments."""
from __future__ import annotations

import json
from typing import Any


def format_markdown_report(
    *,
    deterministic_summary: dict[str, Any],
    monte_carlo_by_strategy: dict[str, dict[str, Any]],
    score_profile_comparison: dict[str, dict[str, Any]],
    replay_summary: dict[str, Any],
) -> str:
    lines = [
        "# Smart Routing Lab Automated Offline Experiment Report",
        "",
        "> **SCOPE WARNING**: Every number below is a **SIMULATED OFFLINE METRIC** produced by `tools/smart_routing_lab`.",
        "> Simulator outcomes validate protocol codecs, state machines, and regression bounds (L1–L3) and **never** prove real Apple firmware compatibility (L4–L8).",
        "",
        "## 1. Deterministic Scenario Suite (18 Scenarios)",
        "",
        f"- Rounds Passed: **{deterministic_summary['rounds_passed']} / {deterministic_summary['rounds_total']}** ({deterministic_summary['round_pass_rate']}%)",
        f"- Simulated Handoff Success: **{deterministic_summary['handoffs_succeeded']} / {deterministic_summary['handoffs_attempted']}** ({deterministic_summary['handoff_success_rate']}%)",
        f"- Repeat Preemptions (Ping-Pong): **{deterministic_summary['repeat_preemptions']}**",
        f"- Invalid Connects: **{deterministic_summary['invalid_connects']}** | Wrong Yields: **{deterministic_summary['wrong_yields']}** | Abnormal States: **{deterministic_summary['abnormal_states']}**",
        f"- Auto-Recovery Success: **{deterministic_summary['recoveries_succeeded']} / {deterministic_summary['recoveries_attempted']}** ({deterministic_summary['auto_recovery_rate']}%)",
        "",
        "## 2. Large-Scale Seeded Monte Carlo Comparison (Native vs Hybrid vs Fallback)",
        "",
        "| Strategy | Rounds | Pass Rate | Handoff Rate | Decision p50/p95 (ms) | Switch p50/p95 (ms) | Ping-Pong | Invalid Conn | Wrong Yield | Abnormal | Auto-Recovery |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for strat, stats in monte_carlo_by_strategy.items():
        lines.append(
            f"| `{strat}` | {stats['rounds_total']} | {stats['round_pass_rate']}% | {stats['handoff_success_rate']}% | "
            f"{stats['decision_latency_ms']['p50']:.0f}/{stats['decision_latency_ms']['p95']:.0f} | "
            f"{stats['simulated_switch_latency_ms']['p50']:.0f}/{stats['simulated_switch_latency_ms']['p95']:.0f} | "
            f"{stats['repeat_preemptions']} | {stats['invalid_connects']} | {stats['wrong_yields']} | "
            f"{stats['abnormal_states']} | {stats['auto_recovery_rate']}% |"
        )
    lines.extend([
        "",
        "## 3. Score Profile Comparison (AACP Native Mode)",
        "",
        "| Profile | Rounds | Handoff Rate | Ping-Pong | Abnormal States |",
        "| --- | ---: | ---: | ---: | ---: |",
    ])
    for prof, stats in score_profile_comparison.items():
        lines.append(
            f"| `{prof}` | {stats['rounds_total']} | {stats['handoff_success_rate']}% | "
            f"{stats['repeat_preemptions']} | {stats['abnormal_states']} |"
        )
    lines.extend([
        "",
        "## 4. Offline Capture & Public Sample Replay (L3)",
        "",
        f"- Public Wire Samples Verified: **{replay_summary['wire_samples_passed']} / {replay_summary['wire_samples_total']}**",
        f"- Synthetic `.pklg` L2CAP PSM 0x1001 Extracted Frames: **{replay_summary['pklg_frames_extracted']}** (valid: {replay_summary['pklg_frames_valid']})",
        f"- Synthetic `btsnoop` Extracted Frames: **{replay_summary['btsnoop_frames_extracted']}**",
        "",
    ])
    return "\n".join(lines)


def dump_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2)
