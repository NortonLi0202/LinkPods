"""L2 state machine tests: all 18 deterministic scenarios (Java bridge + fast parity) & Monte Carlo smoke."""
from __future__ import annotations

import unittest

from tools.smart_routing_lab.protocol import aacp
from tools.smart_routing_lab.protocol.java_bridge import LinkPodsJavaBridge
from tools.smart_routing_lab.scenarios.suite import run_deterministic_suite, run_monte_carlo
from tools.smart_routing_lab.simulator.models import AndroidHostConfig, RoutingStrategy
from tools.smart_routing_lab.simulator.world import SimulationWorld


class SimulatorStateMachineTests(unittest.TestCase):
    def test_keep_local_does_not_preempt_remote_call(self) -> None:
        with LinkPodsJavaBridge() as bridge:
            w = SimulationWorld(
                seed=777,
                android_cfg=AndroidHostConfig(
                    keep_local=True,
                    protect_remote_call_in_keep_local=True,
                    use_java_bridge=True,
                ),
                java_bridge=bridge,
                session_id="keep_local_call",
            )
            w.bootstrap_dual_aacp()
            w.android.on_player_state("yt", 3)
            w.clock.advance_by(600)
            takes_before = w.android.take_count
            w.iphone.start_call()
            w.clock.advance_by(800)
            self.assertEqual(w.airpods.active_audible_host(), "iphone")
            self.assertEqual(w.airpods.audio_source_type, aacp.AudioSourceType.CALL)
            self.assertEqual(w.android.take_count, takes_before)

    def test_all_18_deterministic_scenarios_with_real_java_bridge(self) -> None:
        with LinkPodsJavaBridge() as bridge:
            java_outcomes = run_deterministic_suite(java_bridge=bridge, use_java_bridge=True)
        fast_outcomes = run_deterministic_suite(use_java_bridge=False)

        self.assertEqual(len(java_outcomes), 18)
        self.assertEqual(len(fast_outcomes), 18)
        for j, f in zip(java_outcomes, fast_outcomes):
            self.assertTrue(j.passed, f"Java-backed scenario failed: {j.name} ({j.notes}) trace={j.failure_trace}")
            self.assertTrue(f.passed, f"Fast mirror scenario failed: {f.name} ({f.notes}) trace={f.failure_trace}")
            self.assertEqual(j.handoffs_succeeded, f.handoffs_succeeded, f"Parity mismatch on {j.name}")

    def test_seeded_monte_carlo_reproducibility_and_invariants(self) -> None:
        run1 = run_monte_carlo(rounds=150, base_seed=42, strategy=RoutingStrategy.NATIVE)
        run2 = run_monte_carlo(rounds=150, base_seed=42, strategy=RoutingStrategy.NATIVE)
        self.assertEqual(run1, run2)
        self.assertEqual(run1["wrong_yields"], 0)
        self.assertEqual(run1["invalid_connects"], 0)
        self.assertEqual(run1["abnormal_states"], 0)

        for strat in (RoutingStrategy.HYBRID, RoutingStrategy.FALLBACK):
            res = run_monte_carlo(rounds=100, base_seed=99, strategy=strat)
            self.assertEqual(res["wrong_yields"], 0, f"Wrong yield in {strat}")
            self.assertEqual(res["invalid_connects"], 0, f"Invalid connect in {strat}")
            self.assertEqual(res["abnormal_states"], 0, f"Abnormal state in {strat}")


if __name__ == "__main__":
    unittest.main()
