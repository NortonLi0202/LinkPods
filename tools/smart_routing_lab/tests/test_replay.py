"""L3 replay tests: PacketLogger (.pklg), btsnoop, fragmentation, redaction, log sync, public samples."""
from __future__ import annotations

from contextlib import redirect_stdout, redirect_stderr
from datetime import datetime, timezone
from io import StringIO
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest

from tools.smart_routing_lab.cli import main, run_replay_verification
from tools.smart_routing_lab.protocol import aacp
from tools.smart_routing_lab.protocol.java_bridge import LinkPodsJavaBridge
from tools.smart_routing_lab.replay import baseline, capture, logs, redact, samples


class ReplayAndCaptureTests(unittest.TestCase):
    def test_packetlogger_independent_record_layout(self):
        # The length after the first word is 8 bytes time + 1 type + 2 payload.
        big = bytes.fromhex("0000000b 00000001 00000002 02 aabb")
        little = bytes.fromhex("0b000000 01000000 02000000 02 aabb")
        record = capture.HciRecord(1_000_002, "TX", 2, bytes.fromhex("aabb"))
        for raw in (big, little):
            self.assertEqual(capture.parse_pklg(raw * 2), [record, record])
            for bad in (raw[:-1], raw + raw[:5], raw + raw[:-1]):
                with self.assertRaises(ValueError):
                    capture.parse_pklg(bad)
        self.assertEqual(capture.build_pklg([record]), big)

    def test_channel_identity_and_disconnect(self):
        def acl(direction, cid, body):
            return capture.HciRecord(0, direction, 2, capture.wrap_l2cap_acl(9, cid, body))

        data = acl("TX", 65, aacp.build_feature_flags())
        records = [
            acl("TX", 1, capture.build_l2cap_conn_req(1, 0x1001, 64)),
            acl("RX", 1, capture.build_l2cap_conn_req(1, 0x19, 66)),
            acl("RX", 1, capture.build_l2cap_conn_rsp(1, 65, 64, 1)),
            acl("RX", 1, capture.build_l2cap_conn_rsp(1, 65, 64)),
            acl("TX", 1, capture.build_l2cap_conn_rsp(1, 67, 66)),
            acl("RX", 67, aacp.build_feature_flags()), data,
            capture.HciRecord(0, "RX", 4, bytes.fromhex("050400090013")), data,
        ]
        self.assertEqual([f.psm for f in capture.extract_aacp_frames(records)], [0x1001, None])

    def test_group_a_comparison_and_redaction(self):
        mac = "AA:BB:CC:DD:EE:FF"
        secret = "private-device"
        packets = [
            aacp.build_feature_flags(0xFF), aacp.build_connect_priority_list([mac]),
            aacp.build_data_packet(0x4F, b"abc"), aacp.build_data_packet(0x4F, b"axcd"),
            aacp.build_smart_routing(mac, {"reason": "Hijackv2", "localscore": 100,
                                           "playingApp": secret, secret: secret}),
            aacp.build_information(secret, "A123", serial=secret),
        ]
        frames = [capture.ExtractedAacpFrame(1_000_000 + i * 1000, "RX" if i in (2, 3) else "TX",
                                             1, 65, 0x1001, raw, aacp.decode_packet(raw))
                  for i, raw in enumerate(packets)]
        events = logs.parse_macos_unified_log(
            "1970-01-01 08:00:01.003000+0800 localhost audioaccessoryd(Audio)[21:ab]: ManualRoute " + secret)
        self.assertEqual(events[0].timestamp_ms, 1003)
        with LinkPodsJavaBridge() as java:
            result = baseline.report(frames, events, java)
        self.assertTrue(result["log_overlap"])
        rows = result["timeline"]
        self.assertEqual(rows[0]["different_offsets_vs_java"], [6])
        self.assertEqual(rows[1]["priority_count"], 1)
        self.assertEqual(rows[3]["changed_payload_offsets"], [1])
        self.assertEqual(rows[3]["length_delta"], 1)
        self.assertEqual(rows[4], {"ms": 3, "mac": "MANUAL_ROUTE"})
        self.assertEqual(rows[5]["changed"], ["localscore"])
        self.assertEqual(rows[5]["unknown_key_count"], 1)
        for leak in (mac, secret, secret.encode().hex(), "616263"):
            self.assertNotIn(leak, str(result))
        for malformed in (packets[0][:-1], packets[1] + b"x"):
            self.assertFalse(aacp.decode_packet(malformed).valid)

    def test_group_a_cli_coverage(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "fixture.pklg"
            log = Path(tmp) / "mac.log"
            path.write_bytes(samples.build_synthetic_pklg_handoff_capture())
            args = ["parse-capture", str(path), "--mac-log", str(log)]
            ts = datetime.fromtimestamp(1766100001, timezone.utc).isoformat(" ", timespec="microseconds")
            log.write_text(f"{ts} localhost audioaccessoryd[12]: Hijackv2 private-message")
            out = StringIO()
            with redirect_stdout(out):
                self.assertEqual(main(args), 0)
            self.assertNotIn("private-message", out.getvalue())
            result = json.loads(out.getvalue())
            self.assertEqual(result["confirmed_valid_frames"], 14)
            self.assertEqual(result["mac_events"], 1)
            log.write_text("unrecognized format")
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                self.assertEqual(main(args), 2)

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
        # Android threadtime uses the host timezone. Convert the known fixture time to UTC+8.
        a_ev = logs.parse_android_log(and_log, year=2026)
        local = datetime(2026, 12, 19, 2).astimezone().utcoffset()
        delta = int(local.total_seconds() - 8 * 3600) * 1000
        merged = logs.merge_and_align_timelines({"mac": m_ev, "android": a_ev}, clock_offsets_ms={"android": delta - 50})
        self.assertEqual(len(merged), 4)
        self.assertEqual([e.device for e in merged], ["mac", "android", "mac", "android"])
        self.assertEqual(merged[0].timestamp_ms, 0)
        self.assertEqual(merged[1].timestamp_ms, 50)


if __name__ == "__main__":
    unittest.main()
