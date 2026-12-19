"""Apple Accessory Communication Protocol (AACP / AAP) wire codec over L2CAP PSM 0x1001.

Encodes and decodes all documented AACP frames used in AirPods control and Smart Routing:
  - Handshake (type 0x0000) & Handshake ACK (type 0x0001)
  - 0x0004 BATTERY_INFO
  - 0x0006 EAR_DETECTION
  - 0x0009 CONTROL_COMMAND (including id=0x06 OWNS_CONNECTION, 0x0D LISTENING_MODE, 0x34 OFF_MODE)
  - 0x000E AUDIO_SOURCE (reversed 6B MAC + sourceType: 0=none, 1=call, 2=media)
  - 0x000F REQUEST_NOTIFICATIONS
  - 0x0010 SMART_ROUTING_SEND (target reversed 6B MAC + u16 len + 0x01 + OPACK dict)
  - 0x0011 SMART_ROUTING_RECV (sender reversed 6B MAC + u16 len + 0x01 + OPACK dict)
  - 0x0014 CONNECT_PRIORITY_LIST (experimental, reference: madeitdisfar/podsd)
  - 0x0017 EXTENDED_FEATURE / PROTOBUF
  - 0x001D INFORMATION (device identity & firmware versions)
  - 0x002E CONNECTED_DEVICES (count + count*8B: forward 6B MAC + 2B flags)
  - 0x004D SET_FEATURE_FLAGS
  - 0x004F ATTRIBUTE_QUERY (observed on fw 9442752+)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum
import struct
from typing import Any

from . import opack

AAP_PSM = 0x1001
AAP_UUID = "74ec2172-0bad-4d01-8f77-997b2be0722a"
ALT_AAP_UUID = "4715650b-5e9d-4ac2-b898-a4fc0aa5df78"

DATA_HEADER = b"\x04\x00\x04\x00"
HANDSHAKE_REQUEST = bytes([0x00, 0x00, 0x04, 0x00, 0x01, 0x00, 0x02, 0x00, 0, 0, 0, 0, 0, 0, 0, 0])
HANDSHAKE_RESPONSE = bytes([0x01, 0x00, 0x04, 0x00, 0x00, 0x00, 0x01, 0x00, 0, 0, 0, 0, 0, 0, 0, 0])


class Opcode(IntEnum):
    BATTERY_INFO = 0x0004
    EAR_DETECTION = 0x0006
    CONTROL_COMMAND = 0x0009
    AUDIO_SOURCE = 0x000E
    REQUEST_NOTIFICATIONS = 0x000F
    SMART_ROUTING_SEND = 0x0010
    SMART_ROUTING_RECV = 0x0011
    CONNECT_PRIORITY_LIST = 0x0014
    EXTENDED_FEATURE = 0x0017
    INFORMATION = 0x001D
    CONNECTED_DEVICES = 0x002E
    SET_FEATURE_FLAGS = 0x004D
    ATTRIBUTE_QUERY = 0x004F


class ControlId(IntEnum):
    MICROPHONE = 0x01
    OWNS_CONNECTION = 0x06
    EAR_DETECTION = 0x0A
    LISTENING_MODE = 0x0D
    ONE_BUD_ANC = 0x1B
    CHIME_VOLUME = 0x1F
    SWIPE_LENGTH = 0x23
    VOLUME_SWIPE = 0x25
    PERSONALIZED_VOLUME = 0x26
    CONVERSATION_AWARENESS = 0x28
    ALLOW_OFF_LISTENING_MODE = 0x34


class AudioSourceType(IntEnum):
    NONE = 0
    CALL = 1
    MEDIA = 2


class EarState(IntEnum):
    IN_EAR = 0
    OUT_OF_EAR = 1
    IN_CASE = 2
    DISCONNECTED = 3


class AudioCategory(IntEnum):
    NONE = 0
    IDLE_OR_ROUTE = 100
    MEDIA = 301
    CALL_OR_HIGH = 501


@dataclass(frozen=True)
class ConnectedDeviceEntry:
    mac: str
    flag_a: int = 0x01
    flag_b: int = 0x00


@dataclass(frozen=True)
class AacpPacket:
    packet_type: int
    opcode: int | None
    raw: bytes
    parsed: dict[str, Any] = field(default_factory=dict)
    valid: bool = True
    error: str | None = None


def parse_mac_bytes(mac: str, *, reversed_order: bool = False) -> bytes:
    parts = mac.strip().split(":")
    if len(parts) != 6:
        raise ValueError(f"Invalid MAC address: {mac!r}")
    octets = [int(p, 16) for p in parts]
    if any(b < 0 or b > 0xFF for b in octets):
        raise ValueError(f"MAC octet out of range: {mac!r}")
    if reversed_order:
        octets.reverse()
    return bytes(octets)


def format_mac(raw: bytes, *, reversed_order: bool = False) -> str:
    if len(raw) != 6:
        raise ValueError(f"MAC must be 6 bytes, got {len(raw)}")
    seq = reversed(raw) if reversed_order else raw
    return ":".join(f"{b:02X}" for b in seq)


def normalize_header(raw: bytes) -> bytes:
    """Strip duplicate leading 04 00 04 00 headers (matching AapPackets.normalize)."""
    if not raw.startswith(DATA_HEADER):
        return raw
    offset = 0
    while raw[offset + 4 : offset + 8] == DATA_HEADER:
        offset += 4
    return raw[offset:] if offset else raw


def build_data_packet(opcode: int, payload: bytes) -> bytes:
    return DATA_HEADER + struct.pack("<H", opcode) + payload


def build_handshake() -> bytes:
    return HANDSHAKE_REQUEST


def build_handshake_response() -> bytes:
    return HANDSHAKE_RESPONSE


def build_feature_flags(mask: int = 0xD7) -> bytes:
    return build_data_packet(Opcode.SET_FEATURE_FLAGS, struct.pack("<Q", mask))


def build_request_notifications(mask: int = 0xFFFFFFFF) -> bytes:
    return build_data_packet(Opcode.REQUEST_NOTIFICATIONS, struct.pack("<I", mask))


def build_control_command(control_id: int, value: int, v2: int = 0, v3: int = 0, v4: int = 0) -> bytes:
    return build_data_packet(Opcode.CONTROL_COMMAND, bytes([control_id & 0xFF, value & 0xFF, v2 & 0xFF, v3 & 0xFF, v4 & 0xFF]))


def build_ownership(own: bool) -> bytes:
    return build_control_command(ControlId.OWNS_CONNECTION, 1 if own else 0)


def build_ear_detection(primary: int, secondary: int) -> bytes:
    return build_data_packet(Opcode.EAR_DETECTION, bytes([primary & 0xFF, secondary & 0xFF]))


def build_audio_source(mac: str, source_type: int) -> bytes:
    return build_data_packet(
        Opcode.AUDIO_SOURCE,
        parse_mac_bytes(mac, reversed_order=True) + bytes([source_type & 0xFF]),
    )


def build_connected_devices(entries: list[ConnectedDeviceEntry | str]) -> bytes:
    body = bytearray([0x00, 0x00, len(entries) & 0xFF])
    for item in entries:
        if isinstance(item, str):
            entry = ConnectedDeviceEntry(item)
        else:
            entry = item
        body.extend(parse_mac_bytes(entry.mac, reversed_order=False))
        body.append(entry.flag_a & 0xFF)
        body.append(entry.flag_b & 0xFF)
    return build_data_packet(Opcode.CONNECTED_DEVICES, bytes(body))


def build_smart_routing(
    mac: str,
    fields: dict[str, Any],
    *,
    opcode: int = Opcode.SMART_ROUTING_SEND,
    dedup: bool = True,
    inline_small_ints: bool = True,
    force_int_tags: bool = False,
) -> bytes:
    body = b"\x01" + opack.encode(
        fields,
        dedup=dedup,
        inline_small_ints=inline_small_ints,
        force_int_tags=force_int_tags,
    )
    payload = parse_mac_bytes(mac, reversed_order=True) + struct.pack("<H", len(body)) + body
    return build_data_packet(opcode, payload)


def build_announce(
    self_mac: str,
    target_mac: str,
    *,
    bt_name: str = "Android",
    idle_time: int = 0,
    nearby_audio_score: int = 6,
) -> bytes:
    return build_smart_routing(
        target_mac,
        {
            "idleTime": idle_time,
            "newTipi": True,
            "btAddress": self_mac,
            "btName": bt_name,
            "nearbyAudioScore": nearby_audio_score,
        },
        dedup=False,
    )


def build_media_information(
    self_mac: str,
    target_mac: str,
    *,
    streaming: bool,
    playing_app: str | None = None,
    bt_name: str = "Android",
    category: int | None = None,
) -> bytes:
    app = playing_app if playing_app is not None else ("com.google.ios.youtube" if streaming else "NA")
    cat = category if category is not None else (AudioCategory.MEDIA if streaming else AudioCategory.IDLE_OR_ROUTE)
    return build_smart_routing(
        target_mac,
        {
            "playingApp": app,
            "hostStreamingState": "YES" if streaming else "NO",
            "btAddress": self_mac,
            "btName": bt_name,
            "otherDeviceAudioCategory": int(cat),
        },
        dedup=False,
    )


def build_hijack_request(
    target_mac: str,
    *,
    reason: str = "Hijackv2",
    local_score: int = 301,
    audio_routing_score: int = 301,
    remote_score: int = 301,
    show_nearby_ui: bool = False,
    set_ownership_to_false: bool = True,
    dedup: bool = True,
) -> bytes:
    fields: dict[str, Any] = {}
    if show_nearby_ui:
        fields["SmartRoutingKeyShowNearbyUI"] = True
    fields["localscore"] = int(local_score)
    fields["reason"] = reason
    fields["audioRoutingScore"] = int(audio_routing_score)
    fields["audioRoutingSetOwnershipToFalse"] = bool(set_ownership_to_false)
    fields["remotescore"] = int(remote_score)
    return build_smart_routing(target_mac, fields, dedup=dedup)


def build_reverse_banner_tapped(target_mac: str) -> bytes:
    return build_smart_routing(
        target_mac,
        {
            "audioRoutingSetOwnershipToFalse": True,
            "audioRoutingShowReverseUI": True,
            "reason": "ReverseBannerTapped",
        },
        dedup=False,
    )


def build_connect_priority_list(ordered_macs: list[str]) -> bytes:
    """Experimental 0x0014 Connect Priority List (reference: madeitdisfar/podsd)."""
    body = bytearray([len(ordered_macs) & 0xFF])
    for mac in ordered_macs:
        body.extend(parse_mac_bytes(mac, reversed_order=True))
    return build_data_packet(Opcode.CONNECT_PRIORITY_LIST, bytes(body))


def build_information(
    name: str,
    model_number: str,
    manufacturer: str = "Apple Inc.",
    serial: str = "SYNTH-SERIAL-0001",
    version1: str = "8B123",
    version2: str = "8B124",
) -> bytes:
    """Build a synthetic 0x001D INFORMATION packet matching AirPodsInformation.parse()."""
    parts = [b"\x01\x02", b"meta", name.encode(), model_number.encode(), manufacturer.encode(),
             serial.encode(), version1.encode(), version2.encode()]
    return build_data_packet(Opcode.INFORMATION, b"\x00".join(parts) + b"\x00")


def relay_smart_routing(send_packet: bytes, sender_mac: str) -> bytes:
    """Simulate AirPods firmware rewriting 0x0010 (target MAC) -> 0x0011 (sender MAC)."""
    norm = normalize_header(send_packet)
    if len(norm) < 15 or not norm.startswith(DATA_HEADER):
        raise ValueError("Invalid 0x0010 packet for relay")
    opcode = struct.unpack_from("<H", norm, 4)[0]
    if opcode != Opcode.SMART_ROUTING_SEND:
        raise ValueError(f"Expected opcode 0x0010, got 0x{opcode:04X}")
    return DATA_HEADER + struct.pack("<H", Opcode.SMART_ROUTING_RECV) + parse_mac_bytes(sender_mac, reversed_order=True) + norm[12:]


def decode_packet(raw: bytes) -> AacpPacket:
    """Decode any AACP L2CAP SDU into a structured AacpPacket."""
    norm = normalize_header(raw)
    if len(norm) < 4:
        return AacpPacket(packet_type=-1, opcode=None, raw=norm, valid=False, error="Packet shorter than 4 bytes")
    pkt_type = struct.unpack_from("<H", norm, 0)[0]
    if pkt_type == 0x0000:
        return AacpPacket(packet_type=0, opcode=None, raw=norm, parsed={"kind": "HANDSHAKE_REQUEST"})
    if pkt_type == 0x0001:
        return AacpPacket(packet_type=1, opcode=None, raw=norm, parsed={"kind": "HANDSHAKE_RESPONSE"})
    if not norm.startswith(DATA_HEADER) or len(norm) < 6:
        return AacpPacket(packet_type=pkt_type, opcode=None, raw=norm, valid=False, error="Unrecognized AACP header")

    opcode = struct.unpack_from("<H", norm, 4)[0]
    payload = norm[6:]

    if opcode == Opcode.CONTROL_COMMAND:
        if len(payload) < 5:
            return AacpPacket(4, opcode, norm, valid=False, error="Truncated CONTROL_COMMAND")
        cid = payload[0]
        val = payload[1]
        parsed: dict[str, Any] = {
            "kind": "CONTROL_COMMAND",
            "control_id": cid,
            "value": val,
            "trailing": payload[2:].hex(),
            "scalar": payload[2:] == b"\x00\x00\x00",
        }
        if cid == ControlId.OWNS_CONNECTION:
            parsed["owns"] = val == 1
        return AacpPacket(4, opcode, norm, parsed=parsed)

    if opcode == Opcode.EAR_DETECTION:
        if len(payload) < 2:
            return AacpPacket(4, opcode, norm, valid=False, error="Truncated EAR_DETECTION")
        return AacpPacket(4, opcode, norm, parsed={
            "kind": "EAR_DETECTION",
            "primary": payload[0],
            "secondary": payload[1],
        })

    if opcode == Opcode.AUDIO_SOURCE:
        if len(payload) < 7:
            return AacpPacket(4, opcode, norm, valid=False, error="Truncated AUDIO_SOURCE")
        return AacpPacket(4, opcode, norm, parsed={
            "kind": "AUDIO_SOURCE",
            "mac": format_mac(payload[0:6], reversed_order=True),
            "source_type": payload[6],
        })

    if opcode == Opcode.CONNECTED_DEVICES:
        if len(payload) < 3:
            return AacpPacket(4, opcode, norm, valid=False, error="Truncated CONNECTED_DEVICES")
        count = payload[2]
        if len(payload) < 3 + count * 8:
            return AacpPacket(4, opcode, norm, valid=False, error="Truncated CONNECTED_DEVICES entries")
        devices = []
        at = 3
        for _ in range(count):
            devices.append({
                "mac": format_mac(payload[at : at + 6], reversed_order=False),
                "flag_a": payload[at + 6],
                "flag_b": payload[at + 7],
            })
            at += 8
        return AacpPacket(4, opcode, norm, parsed={
            "kind": "CONNECTED_DEVICES",
            "header_meta": payload[0:2].hex(),
            "count": count,
            "devices": devices,
        })

    if opcode in (Opcode.SMART_ROUTING_SEND, Opcode.SMART_ROUTING_RECV):
        if len(payload) < 10:
            return AacpPacket(4, opcode, norm, valid=False, error="Truncated SMART_ROUTING envelope")
        peer_mac = format_mac(payload[0:6], reversed_order=True)
        declared_len = struct.unpack_from("<H", payload, 6)[0]
        body = payload[8:]
        if declared_len != len(body):
            return AacpPacket(4, opcode, norm, valid=False,
                              error=f"SMART_ROUTING length mismatch: declared {declared_len}, actual {len(body)}")
        if body[0] != 0x01:
            return AacpPacket(4, opcode, norm, valid=False,
                              error=f"Unexpected SMART_ROUTING version byte 0x{body[0]:02X}")
        try:
            fields = opack.decode_root(body[1:])
        except opack.OpackError as exc:
            return AacpPacket(4, opcode, norm, valid=False, error=f"OPACK decode error: {exc}")
        if not isinstance(fields, dict):
            return AacpPacket(4, opcode, norm, valid=False, error="OPACK root is not a dictionary")
        return AacpPacket(4, opcode, norm, parsed={
            "kind": "SMART_ROUTING_SEND" if opcode == Opcode.SMART_ROUTING_SEND else "SMART_ROUTING_RECV",
            "peer_mac": peer_mac,
            "fields": fields,
        })

    if opcode == Opcode.SET_FEATURE_FLAGS:
        if len(payload) != 8:
            return AacpPacket(4, opcode, norm, valid=False, error="Unexpected SET_FEATURE_FLAGS length")
        mask = int.from_bytes(payload, "little")
        return AacpPacket(4, opcode, norm, parsed={"kind": "SET_FEATURE_FLAGS", "mask": mask})

    if opcode == Opcode.REQUEST_NOTIFICATIONS:
        mask = int.from_bytes(payload[:4].ljust(4, b"\x00"), "little")
        return AacpPacket(4, opcode, norm, parsed={"kind": "REQUEST_NOTIFICATIONS", "mask": mask})

    if opcode == Opcode.ATTRIBUTE_QUERY:
        return AacpPacket(4, opcode, norm, parsed={"kind": "ATTRIBUTE_QUERY", "payload_length": len(payload)})

    if opcode == Opcode.CONNECT_PRIORITY_LIST:
        if len(payload) < 1:
            return AacpPacket(4, opcode, norm, valid=False, error="Truncated CONNECT_PRIORITY_LIST")
        count = payload[0]
        if len(payload) != 1 + count * 6:
            return AacpPacket(4, opcode, norm, valid=False, error="Unexpected CONNECT_PRIORITY_LIST length")
        macs = [format_mac(payload[1 + i * 6 : 1 + (i + 1) * 6], reversed_order=True) for i in range(count)]
        return AacpPacket(4, opcode, norm, parsed={"kind": "CONNECT_PRIORITY_LIST", "macs": macs})

    if opcode == Opcode.BATTERY_INFO:
        if len(payload) < 1:
            return AacpPacket(4, opcode, norm, valid=False, error="Truncated BATTERY_INFO")
        count = payload[0]
        if len(payload) != 1 + count * 5:
            return AacpPacket(4, opcode, norm, valid=False, error="Invalid BATTERY_INFO length")
        entries = []
        for i in range(count):
            off = 1 + i * 5
            entries.append({
                "component": payload[off],
                "percent": payload[off + 2],
                "charging": payload[off + 3],
            })
        return AacpPacket(4, opcode, norm, parsed={"kind": "BATTERY_INFO", "entries": entries})

    return AacpPacket(4, opcode, norm, parsed={"kind": f"OPCODE_0x{opcode:04X}", "payload_hex": payload.hex()})
