"""L3 replay tests: PacketLogger (.pklg), btsnoop, fragmentation, redaction, log sync, public samples."""
from __future__ import annotations

import struct
import unittest

from tools.smart_routing_lab.cli import run_replay_verification
from tools.smart_routing_lab.protocol import aacp
from tools.smart_routing_lab.protocol.java_bridge import LinkPodsJavaBridge
from tools.smart_routing_lab.replay import capture, logs, redact, samples


class ReplayAndCaptureTests(unittest.TestCase):
    def test_public_samples_and_captures_with_java_bridge(self) -> None:
        with LinkPodsJavaBridge() as bridge:
            summary = run_replay_verification(java_bridge=bridge)
        self.assertEqual(summary["wire_samples_passed"], summary["wire_samples_total"])
        self.assertGreaterEqual(summary["pklg_frames_extracted"], 14)
        self.assertEqual(summary["pklg_frames_valid"], summary["pklg_frames_extracted"])
        self.assertEqual(summary["btsnoop_frames_extracted"], summary["pklg_frames_extracted"])

    def test_fragmented_acl_l2cap_reassembly(self) -> None:
        handle = 0x0012
        scid, dcid = 0x0045, 0x0046
        sdu = aacp.build_announce("AA:BB:CC:DD:EE:01", "AA:BB:CC:DD:EE:03")
        l2cap = struct.pack("<HH", len(sdu), dcid) + sdu
        part1, part2 = l2cap[:24], l2cap[24:]
        recs = [
            capture.HciRecord(1000, "TX", 2, capture.wrap_l2cap_acl(handle, 0x0001, capture.build_l2cap_conn_req(1, 0x1001, scid))),
            capture.HciRecord(2000, "RX", 2, capture.wrap_l2cap_acl(handle, 0x0001, capture.build_l2cap_conn_rsp(1, dcid, scid, 0, 0))),
            capture.HciRecord(3000, "TX", 2, struct.pack("<HH", handle | (0x02 << 12), len(part1)) + part1),
            capture.HciRecord(4000, "TX", 2, struct.pack("<HH", handle | (0x01 << 12), len(part2)) + part2),
        ]
        frames = capture.extract_aacp_frames(recs, heuristic_fallback=False)
        self.assertEqual(len(frames), 1)
        self.assertTrue(frames[0].packet.valid)
        self.assertEqual(frames[0].psm, 0x1001)
        self.assertEqual(frames[0].packet.parsed["fields"]["newTipi"], True)

    def test_redaction_removes_real_identifiers_deterministically(self) -> None:
        red = redact.Redactor()
        raw = "device=F4:D4:88:12:34:56 serialNumber=GX9ABC123456 linkKey=0123456789ABCDEF0123456789ABCDEF"
        out1 = red.redact_text(raw)
        out2 = red.redact_text(raw)
        self.assertEqual(out1, out2)
        self.assertNotIn("F4:D4:88:12:34:56", out1)
        self.assertNotIn("GX9ABC123456", out1)
        self.assertNotIn("0123456789ABCDEF", out1)

    def test_macos_and_android_timeline_alignment(self) -> None:
        mac_log = (
            "2026-12-19 02:00:00.100000+0800 localhost audioaccessoryd[400]: SmartRouting TipiElection localscore=301\n"
            "2026-12-19 02:00:00.250000+0800 localhost coreaudiod[200]: CoreAudio default output switched to AirPods\n"
        )
        and_log = (
            "12-19 02:00:00.200 9980 9980 I AirPodsAutoHandoff: TAKE reason=player-play owns=false\n"
            "12-19 02:00:00.380 9980 9980 I AirPodsAutoHandoff: OWNERSHIP true\n"
        )
        m_ev = logs.parse_macos_unified_log(mac_log)
        a_ev = logs.parse_android_log(and_log, year=2026)
        merged = logs.merge_and_align_timelines({"mac": m_ev, "android": a_ev}, clock_offsets_ms={"android": -50})
        self.assertEqual(len(merged), 4)
        self.assertEqual([e.device for e in merged], ["mac", "android", "mac", "android"])
        self.assertEqual(merged[0].timestamp_ms, 0)
        self.assertEqual(merged[1].timestamp_ms, 50)


if __name__ == "__main__":
    unittest.main()
