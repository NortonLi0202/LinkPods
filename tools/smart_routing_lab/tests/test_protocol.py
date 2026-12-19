"""L1 protocol tests: OPACK codec, AACP codec, and 1:1 LinkPods Java bridge parity."""
from __future__ import annotations

import struct
import unittest
import uuid

from tools.smart_routing_lab.protocol import aacp, opack
from tools.smart_routing_lab.protocol.java_bridge import LinkPodsJavaBridge
from tools.smart_routing_lab.simulator.models import ANDROID_MAC, IPHONE_MAC


class OpackCodecTests(unittest.TestCase):
    def test_all_types_roundtrip(self) -> None:
        uid = uuid.UUID("74ec2172-0bad-4d01-8f77-997b2be0722a")
        date = opack.OpackDate(struct.pack("<d", 12345.625))
        long_str = "x" * 64
        long_bytes = bytes(range(48))
        big_dict = {f"key_{i:02d}": i * 10 for i in range(18)}  # forces 0xEF endless dict
        big_arr = list(range(20))  # forces 0xDF endless array
        payload = {
            "bool_t": True,
            "bool_f": False,
            "none_v": None,
            "small_int": 14,
            "u8": 100,
            "u16": 301,
            "u32": 70000,
            "f64": 3.5,
            "uuid": uid,
            "date": date,
            "short_str": "Hijackv2",
            "dup_str": "Hijackv2",
            "long_str": long_str,
            "short_bytes": b"\xde\xad\xbe\xef",
            "long_bytes": long_bytes,
            "short_arr": [1, "a", True],
            "endless_arr": big_arr,
            "endless_dict": big_dict,
        }
        wire = opack.encode(payload, dedup=True)
        decoded = opack.decode_root(wire)
        self.assertEqual(decoded, payload)

    def test_backref_matches_real_ios_fixture(self) -> None:
        # Exact OPACK slice from PeerRoutingTest.java:26
        opack_hex = (
            "e65b536d617274526f7574696e674b657953686f774e65617262795549"
            "014a6c6f63616c73636f7265312d0146726561736f6e4848696a61636b7632"
            "51617564696f526f7574696e6753636f7265a25f617564696f526f7574696e67"
            "5365744f776e657273686970546f46616c7365014b72656d6f746573636f7265a2"
        )
        decoded = opack.decode_root(bytes.fromhex(opack_hex))
        self.assertEqual(
            decoded,
            {
                "SmartRoutingKeyShowNearbyUI": True,
                "localscore": 301,
                "reason": "Hijackv2",
                "audioRoutingScore": 301,
                "audioRoutingSetOwnershipToFalse": True,
                "remotescore": 301,
            },
        )
        # Re-encoding with dedup=True must produce identical wire bytes!
        reencoded = opack.encode(decoded, dedup=True)
        self.assertEqual(reencoded.hex(), opack_hex)

    def test_rejects_malformed_and_truncated(self) -> None:
        for bad in (b"", b"\x31\x2d", b"\x45abc", b"\xa9", b"\xef\x41a\x01", b"\xff"):
            with self.assertRaises(opack.OpackError):
                opack.decode_root(bad)

    def test_force_int_tags_registers_small_ints_consistently(self) -> None:
        payload = {"first": 5, "dup_int": 5, "tag": "alpha", "dup_tag": "alpha"}
        wire = opack.encode(payload, dedup=True, force_int_tags=True)
        self.assertEqual(opack.decode_root(wire), payload)


class AacpJavaParityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.bridge = LinkPodsJavaBridge().start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.bridge.close()

    def test_wire_bytes_exact_parity_with_linkpods_java(self) -> None:
        # Ownership packets
        for own in (True, False):
            self.assertEqual(aacp.build_ownership(own), self.bridge.encode_ownership(own))
            self.assertEqual(self.bridge.parse_ownership(aacp.build_ownership(own)), own)

        # Announce packet
        self.assertEqual(aacp.build_announce(ANDROID_MAC, IPHONE_MAC), self.bridge.encode_announce(ANDROID_MAC, IPHONE_MAC))

        # MediaInformation packets
        for streaming in (True, False):
            py_wire = aacp.build_media_information(ANDROID_MAC, IPHONE_MAC, streaming=streaming)
            java_wire = self.bridge.encode_media(ANDROID_MAC, IPHONE_MAC, streaming)
            self.assertEqual(py_wire, java_wire)
            decoded = self.bridge.decode_smart_routing(py_wire)
            self.assertIsNotNone(decoded)
            self.assertEqual(decoded["sender"], IPHONE_MAC)
            self.assertEqual(decoded["fields"]["otherDeviceAudioCategory"], 301 if streaming else 100)

        # Hijack & ShowNearbyUI packets
        for reason, nearby in (("Hijackv2", False), ("ManualRoute", False), ("hijackv2", True), ("ManualRoute", True)):
            py_wire = aacp.build_hijack_request(IPHONE_MAC, reason=reason, show_nearby_ui=nearby, local_score=301, dedup=False)
            java_wire = self.bridge.encode_hijack(IPHONE_MAC, reason, nearby)
            self.assertEqual(py_wire, java_wire)

        # Connected devices & Audio source
        conn = aacp.build_connected_devices([ANDROID_MAC, IPHONE_MAC])
        self.assertEqual(self.bridge.parse_connected(conn), [ANDROID_MAC, IPHONE_MAC])
        src = aacp.build_audio_source(IPHONE_MAC, aacp.AudioSourceType.MEDIA)
        self.assertEqual(self.bridge.parse_audio_source(src), (IPHONE_MAC, 2))

        # Relay 0x0010 -> 0x0011 decoded by Java SmartRouting
        send_wire = self.bridge.encode_hijack(ANDROID_MAC, "ManualRoute", False)
        relayed = aacp.relay_smart_routing(send_wire, IPHONE_MAC)
        decoded_relay = self.bridge.decode_smart_routing(relayed)
        self.assertIsNotNone(decoded_relay)
        self.assertEqual(decoded_relay["sender"], IPHONE_MAC)
        self.assertEqual(decoded_relay["fields"]["reason"], "ManualRoute")

        # Repeated header normalization
        stacked = b"\x04\x00\x04\x00\x04\x00\x04\x00" + aacp.build_ownership(True)
        self.assertEqual(aacp.normalize_header(stacked), self.bridge.normalize(stacked))


if __name__ == "__main__":
    unittest.main()
