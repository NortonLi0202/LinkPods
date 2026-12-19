"""CLI entrypoint for LinkPods Smart Routing Lab."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from .analysis.metrics import aggregate_outcomes
from .analysis.report import dump_json, format_markdown_report
from .protocol import aacp
from .protocol.java_bridge import LinkPodsJavaBridge
from .replay import baseline, capture, logs, redact, samples
from .scenarios.suite import run_deterministic_suite, run_monte_carlo
from .simulator.models import HijackScoreProfile, RoutingStrategy


def run_replay_verification(java_bridge: LinkPodsJavaBridge | None = None) -> dict[str, Any]:
    wire_samples = samples.public_wire_samples()
    passed = 0
    details = []
    for s in wire_samples:
        raw = bytes.fromhex(s.raw_hex)
        pkt = aacp.decode_packet(raw)
        ok = pkt.valid == s.expected_valid and (not s.expected_valid or pkt.opcode == s.expected_opcode)
        if ok and s.expected_valid and s.expected_fields:
            target = pkt.parsed.get("fields", pkt.parsed)
            for k, v in s.expected_fields.items():
                if target.get(k) != v:
                    ok = False
        java_match: bool | None = None
        if java_bridge is not None and pkt.opcode in (aacp.Opcode.SMART_ROUTING_SEND, aacp.Opcode.SMART_ROUTING_RECV):
            jres = java_bridge.decode_smart_routing(raw)
            if s.sample_id == "linkpods_peer_routing_test_show_nearby_ui":
                java_match = jres is not None and jres["fields"].get("audioRoutingScore") == 301
                ok = ok and java_match
            elif s.sample_id == "synthetic_ios_extended_opack_endless_dict":
                java_match = (
                    jres is not None
                    and jres["fields"].get("hostStreamingState") == "YES"
                    and jres["fields"].get("otherDeviceAudioCategory") == 301
                    and jres["fields"].get("idleTime") == 0.25
                )
                ok = ok and java_match
            elif not s.expected_valid:
                java_match = jres is None
                ok = ok and java_match
        if ok:
            passed += 1
        details.append({"id": s.sample_id, "category": s.category, "ok": ok, "java_match": java_match})

    pklg_bytes = samples.build_synthetic_pklg_handoff_capture()
    pklg_recs = capture.parse_pklg(pklg_bytes)
    pklg_frames = capture.extract_aacp_frames(pklg_recs)
    btsnoop_bytes = capture.build_btsnoop(pklg_recs)
    btsnoop_recs = capture.parse_btsnoop(btsnoop_bytes)
    btsnoop_frames = capture.extract_aacp_frames(btsnoop_recs)

    return {
        "wire_samples_total": len(wire_samples),
        "wire_samples_passed": passed,
        "wire_details": details,
        "pklg_frames_extracted": len(pklg_frames),
        "pklg_frames_valid": sum(1 for f in pklg_frames if f.packet.valid),
        "btsnoop_frames_extracted": len(btsnoop_frames),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LinkPods Smart Routing Lab (offline research & verification)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_det = sub.add_parser("scenarios", help="Run all 18 deterministic scenarios (optionally with real JavaBridge)")
    p_det.add_argument("--java", action="store_true", help="Delegate protocol & policy calls to LinkPods Java classes")

    p_mc = sub.add_parser("monte-carlo", help="Run seeded Monte Carlo simulation across strategies")
    p_mc.add_argument("--rounds", type=int, default=10000, help="Rounds per strategy (default 10000)")
    p_mc.add_argument("--seed", type=int, default=20261219)
    p_mc.add_argument("--strategy", choices=["all", "native", "hybrid", "fallback"], default="all")

    p_full = sub.add_parser("full-report", help="Run deterministic + 10k Monte Carlo + score profiles + replay")
    p_full.add_argument("--rounds", type=int, default=10000)
    p_full.add_argument("--out-json", type=Path, default=None)
    p_full.add_argument("--out-md", type=Path, default=None)

    p_cap = sub.add_parser("parse-capture", help="Parse and redact a .pklg or btsnoop capture file")
    p_cap.add_argument("path", type=Path)

    p_cap.add_argument("--group-a", action="store_true", help="Compare with LinkPods Java and emit a relative timeline")
    p_cap.add_argument("--mac-log", type=Path, help="Align macOS syslog categories (implies --group-a)")
    args = parser.parse_args(argv)

    if args.cmd == "scenarios":
        if args.java:
            with LinkPodsJavaBridge() as bridge:
                outcomes = run_deterministic_suite(java_bridge=bridge, use_java_bridge=True)
        else:
            outcomes = run_deterministic_suite(use_java_bridge=False)
        summary = aggregate_outcomes(outcomes)
        print(dump_json({"summary": summary, "scenarios": [{"name": o.name, "passed": o.passed, "notes": o.notes} for o in outcomes]}))
        return 0 if summary["rounds_passed"] == summary["rounds_total"] else 1

    if args.cmd == "monte-carlo":
        strategies = [RoutingStrategy.NATIVE, RoutingStrategy.HYBRID, RoutingStrategy.FALLBACK] if args.strategy == "all" else [RoutingStrategy(args.strategy)]
        results = {s.value: run_monte_carlo(rounds=args.rounds, base_seed=args.seed, strategy=s) for s in strategies}
        print(dump_json(results))
        return 0

    if args.cmd == "full-report":
        with LinkPodsJavaBridge() as bridge:
            det_outcomes = run_deterministic_suite(java_bridge=bridge, use_java_bridge=True)
            replay_summary = run_replay_verification(java_bridge=bridge)
        det_summary = aggregate_outcomes(det_outcomes)
        mc_by_strat = {
            s.value: run_monte_carlo(rounds=args.rounds, strategy=s)
            for s in (RoutingStrategy.NATIVE, RoutingStrategy.HYBRID, RoutingStrategy.FALLBACK)
        }
        prof_rounds = min(2000, args.rounds)
        score_comp = {
            p.value: run_monte_carlo(rounds=prof_rounds, strategy=RoutingStrategy.NATIVE, score_profile=p)
            for p in HijackScoreProfile
        }
        md = format_markdown_report(
            deterministic_summary=det_summary,
            monte_carlo_by_strategy=mc_by_strat,
            score_profile_comparison=score_comp,
            replay_summary=replay_summary,
        )
        payload = {
            "deterministic": det_summary,
            "monte_carlo": mc_by_strat,
            "score_profiles": score_comp,
            "replay": replay_summary,
        }
        if args.out_json:
            args.out_json.write_text(dump_json(payload) + "\n", encoding="utf-8")
        if args.out_md:
            args.out_md.write_text(md, encoding="utf-8")
        print(md)
        return 0 if det_summary["rounds_passed"] == det_summary["rounds_total"] else 1

    if args.cmd == "parse-capture":
        raw = args.path.read_bytes()
        try:
            recs = capture.parse_btsnoop(raw) if raw.startswith(capture.BTSNOOP_MAGIC) else capture.parse_pklg(raw)
        except ValueError as exc:
            parser.error(str(exc))
        frames = capture.extract_aacp_frames(recs)
        if args.group_a or args.mac_log:
            events = logs.parse_macos_unified_log(args.mac_log.read_text(errors="replace")) if args.mac_log else []
            with LinkPodsJavaBridge() as java:
                result = baseline.report(frames, events, java)
            print(dump_json(result))
            if not result["confirmed_valid_frames"] or (args.mac_log and not result["log_overlap"]):
                print("Check capture coverage: missing confirmed AACP frames or overlapping log events", file=sys.stderr)
                return 2
            return 0
        red = redact.Redactor()
        out = [
            {
                "ts_us": f.timestamp_us,
                "dir": f.direction,
                "cid": f"0x{f.cid:04X}",
                "psm": f"0x{f.psm:04X}" if f.psm is not None else None,
                "valid": f.packet.valid,
                "opcode": f"0x{f.packet.opcode:04X}" if f.packet.opcode is not None else None,
                "parsed": baseline.public_fields(f.packet.parsed, red),
            }
            for f in frames
        ]
        print(dump_json(out))
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
