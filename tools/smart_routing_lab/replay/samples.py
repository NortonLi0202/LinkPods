"""Built-in sanitized public protocol samples for L3 offline replay & interoperability verification.

Every sample explicitly documents its provenance and distinguishes:
  - PUBLIC_UPSTREAM_WIRE: Exact hex bytes from public open-source repos / LinkPods tests / public firmware dumps.
  - SYNTHETIC_TRACE: Constructed strictly from documented protocol formats for parser & replay testing.
Never claim a synthetic trace is a live capture from personal hardware.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..protocol import aacp
from . import capture


@dataclass(frozen=True)
class ProtocolSample:
    sample_id: str
    provenance: str
    category: str  # "PUBLIC_UPSTREAM_WIRE" | "SYNTHETIC_TRACE"
    description: str
    raw_hex: str
    expected_valid: bool
    expected_opcode: int | None
    expected_fields: dict[str, Any]


def public_wire_samples() -> list[ProtocolSample]:
    """Curated set of verified public AACP / OPACK wire samples."""
    return [
        ProtocolSample(
            sample_id="linkpods_peer_routing_test_show_nearby_ui",
            provenance="LinkPods apps/android/tests/PeerRoutingTest.java:26 (sanitized iOS 0x11 relay fixture)",
            category="PUBLIC_UPSTREAM_WIRE",
            description="iOS 0x0011 ShowNearbyUI + Hijackv2 with OPACK 0xA2 back-reference to score 301",
            raw_hex=(
                "04000400110003eeddccbbaa7e0001e65b536d617274526f7574696e674b657953686f774e65617262795549"
                "014a6c6f63616c73636f7265312d0146726561736f6e4848696a61636b763251617564696f526f7574696e67"
                "53636f7265a25f617564696f526f7574696e675365744f776e657273686970546f46616c7365014b72656d6f"
                "746573636f7265a2"
            ),
            expected_valid=True,
            expected_opcode=0x0011,
            expected_fields={
                "SmartRoutingKeyShowNearbyUI": True,
                "localscore": 301,
                "reason": "Hijackv2",
                "audioRoutingScore": 301,
                "audioRoutingSetOwnershipToFalse": True,
                "remotescore": 301,
            },
        ),
        ProtocolSample(
            sample_id="coloros16_op5e8el1_handshake",
            provenance="OPPO ColorOS 16 op5e8el1 AirPodsManager.handleAirPodsSocket (docs/research/xiaomi-oppo-airpods.md)",
            category="PUBLIC_UPSTREAM_WIRE",
            description="AACP Handshake frame sent by OPPO ColorOS 16 system AirPodsManager",
            raw_hex="00000400010002000000000000000000",
            expected_valid=True,
            expected_opcode=None,
            expected_fields={"kind": "HANDSHAKE_REQUEST"},
        ),
        ProtocolSample(
            sample_id="coloros16_op5e8el1_feature_flags_0xff",
            provenance="OPPO ColorOS 16 op5e8el1 AirPodsManager.handleAirPodsSocket",
            category="PUBLIC_UPSTREAM_WIRE",
            description="SET_FEATURE_FLAGS (0x4D) with 0xFF mask from ColorOS 16",
            raw_hex="040004004d00ff00000000000000",
            expected_valid=True,
            expected_opcode=0x004D,
            expected_fields={"mask": 0xFF},
        ),
        ProtocolSample(
            sample_id="coloros16_op5e8el1_allow_off_disabled",
            provenance="OPPO ColorOS 16 op5e8el1 & Chloeyayo/airpods-off-fix",
            category="PUBLIC_UPSTREAM_WIRE",
            description="CONTROL_COMMAND 0x34=2 disabling Off listening mode",
            raw_hex="0400040009003402000000",
            expected_valid=True,
            expected_opcode=0x0009,
            expected_fields={"control_id": 0x34, "value": 2},
        ),
        ProtocolSample(
            sample_id="podsd_fixed_show_nearby_ui_lowercase_reason",
            provenance="madeitdisfar/podsd@acf5fcea src/bluetooth/relay.rs:75-106 & LinkPods RoutingPackets.showNearbyUi",
            category="PUBLIC_UPSTREAM_WIRE",
            description="Strict OPACK ShowNearbyUI with lowercase reason='hijackv2' and 0xA2 back-reference to 301",
            raw_hex=(
                "04000400100003eeddccbbaa7e0001e65b536d617274526f7574696e674b657953686f774e65617262795549"
                "014a6c6f63616c73636f7265312d0146726561736f6e4868696a61636b763251617564696f526f7574696e67"
                "53636f7265a25f617564696f526f7574696e675365744f776e657273686970546f46616c7365014b72656d6f"
                "746573636f7265a2"
            ),
            expected_valid=True,
            expected_opcode=0x0010,
            expected_fields={
                "SmartRoutingKeyShowNearbyUI": True,
                "localscore": 301,
                "reason": "hijackv2",
                "audioRoutingScore": 301,
                "audioRoutingSetOwnershipToFalse": True,
                "remotescore": 301,
            },
        ),
        ProtocolSample(
            sample_id="librepods_89356c08_buggy_media_info_truncated_yes",
            provenance="librepods-org/librepods@89356c08 AACPManager.kt (reported by madeitdisfar/podsd relay.rs:9-13)",
            category="PUBLIC_UPSTREAM_WIRE",
            description="Buggy YES tag 0x42 (len 2 instead of 0x43) causing OPACK desync ('S' = 0x53 parsed as 19-byte string)",
            raw_hex=(
                "04000400100003eeddccbbaa240001e2"
                "4a706c6179696e67417070424e41"
                "52686f737453747265616d696e67537461746542594553"
            ),
            expected_valid=False,
            expected_opcode=0x0010,
            expected_fields={},
        ),
        ProtocolSample(
            sample_id="synthetic_ios_extended_opack_endless_dict",
            provenance="Synthetic iOS 18/26 style 0xEF endless dictionary + float64 idleTime + array",
            category="SYNTHETIC_TRACE",
            description="Verifies lab OPACK decoder handles Apple 0xEF endless dicts, 0x36 float64, 0xD1 arrays, and 0x76 raw bytes",
            raw_hex=aacp.build_smart_routing(
                "AA:BB:CC:DD:EE:03",
                {
                    "hostStreamingState": "YES",
                    "otherDeviceAudioCategory": 301,
                    "playingApp": "com.apple.Music",
                    "idleTime": 0.25,
                    "capabilities": [1, 2, 3],
                    "rawId": b"\x01\x02\x03\x04\x05\x06",
                    "k07": 7, "k08": 8, "k09": 9, "k10": 10,
                    "k11": 11, "k12": 12, "k13": 13, "k14": 14, "k15": 15,
                },
                opcode=aacp.Opcode.SMART_ROUTING_RECV,
            ).hex(),
            expected_valid=True,
            expected_opcode=0x0011,
            expected_fields={"hostStreamingState": "YES", "otherDeviceAudioCategory": 301, "idleTime": 0.25},
        ),
    ]


def build_synthetic_pklg_handoff_capture() -> bytes:
    """Build a synthetic PacketLogger (.pklg) file containing L2CAP PSM 0x1001 setup + bidirectional Smart Routing."""
    handle = 0x000B
    scid = 0x0040
    dcid = 0x0041
    t0 = 1_766_100_000_000_000  # synthetic epoch us

    frames = [
        # L2CAP Signaling: Connect PSM 0x1001
        capture.HciRecord(t0 + 0, "TX", 2, capture.wrap_l2cap_acl(handle, 0x0001, capture.build_l2cap_conn_req(1, 0x1001, scid))),
        capture.HciRecord(t0 + 15_000, "RX", 2, capture.wrap_l2cap_acl(handle, 0x0001, capture.build_l2cap_conn_rsp(1, dcid, scid, 0, 0))),
        # AACP Init Handshake
        capture.HciRecord(t0 + 30_000, "TX", 2, capture.wrap_l2cap_acl(handle, dcid, aacp.build_handshake())),
        capture.HciRecord(t0 + 45_000, "RX", 2, capture.wrap_l2cap_acl(handle, scid, aacp.build_handshake_response())),
        capture.HciRecord(t0 + 50_000, "TX", 2, capture.wrap_l2cap_acl(handle, dcid, aacp.build_feature_flags(0xD7))),
        capture.HciRecord(t0 + 60_000, "TX", 2, capture.wrap_l2cap_acl(handle, dcid, aacp.build_request_notifications())),
        # Connected Devices (iPhone + Android/Mac)
        capture.HciRecord(
            t0 + 90_000, "RX", 2,
            capture.wrap_l2cap_acl(handle, scid, aacp.build_connected_devices(["AA:BB:CC:DD:EE:01", "AA:BB:CC:DD:EE:03"])),
        ),
        # Audio source initially on iPhone
        capture.HciRecord(
            t0 + 110_000, "RX", 2,
            capture.wrap_l2cap_acl(handle, scid, aacp.build_audio_source("AA:BB:CC:DD:EE:03", aacp.AudioSourceType.MEDIA)),
        ),
        # Local host sends Ownership=True + ShowNearbyUI + Hijackv2
        capture.HciRecord(t0 + 500_000, "TX", 2, capture.wrap_l2cap_acl(handle, dcid, aacp.build_ownership(True))),
        capture.HciRecord(
            t0 + 505_000, "TX", 2,
            capture.wrap_l2cap_acl(handle, dcid, aacp.build_hijack_request("AA:BB:CC:DD:EE:03", reason="hijackv2", show_nearby_ui=True)),
        ),
        capture.HciRecord(
            t0 + 510_000, "TX", 2,
            capture.wrap_l2cap_acl(handle, dcid, aacp.build_hijack_request("AA:BB:CC:DD:EE:03", reason="Hijackv2", show_nearby_ui=False)),
        ),
        # AirPods confirm Ownership=True and AudioSource -> local
        capture.HciRecord(t0 + 560_000, "RX", 2, capture.wrap_l2cap_acl(handle, scid, aacp.build_ownership(True))),
        capture.HciRecord(
            t0 + 580_000, "RX", 2,
            capture.wrap_l2cap_acl(handle, scid, aacp.build_audio_source("AA:BB:CC:DD:EE:01", aacp.AudioSourceType.MEDIA)),
        ),
        # Later iPhone plays -> relays mediaInformation + ReverseBannerTapped
        capture.HciRecord(
            t0 + 3_000_000, "RX", 2,
            capture.wrap_l2cap_acl(handle, scid, aacp.relay_smart_routing(aacp.build_reverse_banner_tapped("AA:BB:CC:DD:EE:01"), "AA:BB:CC:DD:EE:03")),
        ),
        capture.HciRecord(t0 + 3_020_000, "TX", 2, capture.wrap_l2cap_acl(handle, dcid, aacp.build_ownership(False))),
        capture.HciRecord(
            t0 + 3_050_000, "RX", 2,
            capture.wrap_l2cap_acl(handle, scid, aacp.build_audio_source("AA:BB:CC:DD:EE:03", aacp.AudioSourceType.MEDIA)),
        ),
    ]
    return capture.build_pklg(frames)
