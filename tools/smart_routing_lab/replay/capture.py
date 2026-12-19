"""Zero-dependency Apple PacketLogger (.pklg) and Android btsnoop_hci.log parsers with L2CAP PSM 0x1001 reassembly.

Supports:
  - Apple PacketLogger (.pklg): Big- or little-endian records (len excludes itself) [u32 len][u32 tv_sec][u32 tv_usec][u8 type][payload]
    where type 0x00=HCI_CMD, 0x01=HCI_EVT, 0x02=ACL_TX, 0x03=ACL_RX, 0x08=SCO_TX, 0x09=SCO_RX, 0xFC=NOTE.
  - Android btsnoop_hci.log (RFC 1761): 16B header ("btsnoop\\0", ver=1, datalink=1002 H4)
    followed by 24B big-endian record headers + H4 frames.
  - HCI ACL fragmentation reassembly + L2CAP signaling (CID 0x0001) PSM 0x1001 CID tracking
    + mid-session AACP header heuristic fallback.
"""
from __future__ import annotations

from dataclasses import dataclass
import struct
from typing import Iterable

from ..protocol import aacp

BTSNOOP_MAGIC = b"btsnoop\x00"
BTSNOOP_EPOCH_DELTA_US = 0x00DCDBB30F8AC000  # Microseconds from 0000-01-01 to 1970-01-01


@dataclass(frozen=True)
class HciRecord:
    timestamp_us: int
    direction: str  # "TX" | "RX" | "NOTE"
    hci_type: int   # 1=CMD, 2=ACL, 3=SCO, 4=EVT, 0xFC=NOTE
    payload: bytes


@dataclass(frozen=True)
class ExtractedAacpFrame:
    timestamp_us: int
    direction: str
    conn_handle: int
    cid: int
    psm: int | None
    raw: bytes
    packet: aacp.AacpPacket


def parse_pklg(data: bytes) -> list[HciRecord]:
    """Parse Apple PacketLogger (.pklg) binary bytes into HCI records."""
    records: list[HciRecord] = []
    pos = 0
    total = len(data)
    # PacketLogger length includes both time words, not the length word itself.
    # Like Wireshark wiretap/packetlogger.c, detect swapped headers on record 1.
    order = "<" if data[:2] != b"\x00\x00" and data[2:4] == b"\x00\x00" else ">"
    while pos < total:
        if total - pos < 12:
            raise ValueError(f"Truncated PacketLogger header at offset {pos}")
        rec_len, tv_sec, tv_usec = struct.unpack_from(order + "III", data, pos)
        end = pos + 4 + rec_len
        if rec_len < 8 or end > total or tv_usec >= 1_000_000:
            raise ValueError(f"Invalid or incomplete PacketLogger record at offset {pos}")
        if rec_len == 8:
            pos = end
            continue
        pkt_type = data[pos + 12]
        payload = data[pos + 13 : end]
        ts_us = tv_sec * 1_000_000 + tv_usec
        if pkt_type == 0x00:
            records.append(HciRecord(ts_us, "TX", 1, payload))
        elif pkt_type == 0x01:
            records.append(HciRecord(ts_us, "RX", 4, payload))
        elif pkt_type == 0x02:
            records.append(HciRecord(ts_us, "TX", 2, payload))
        elif pkt_type == 0x03:
            records.append(HciRecord(ts_us, "RX", 2, payload))
        elif pkt_type == 0x08:
            records.append(HciRecord(ts_us, "TX", 3, payload))
        elif pkt_type == 0x09:
            records.append(HciRecord(ts_us, "RX", 3, payload))
        elif pkt_type == 0xFC:
            records.append(HciRecord(ts_us, "NOTE", 0xFC, payload))
        pos = end
    return records


def build_pklg(records: Iterable[HciRecord]) -> bytes:
    """Serialize HciRecords into Apple PacketLogger (.pklg) binary format (for offline fixtures & tests)."""
    out = bytearray()
    for rec in records:
        if rec.hci_type == 1:
            ptype = 0x00
        elif rec.hci_type == 4:
            ptype = 0x01
        elif rec.hci_type == 2:
            ptype = 0x02 if rec.direction == "TX" else 0x03
        elif rec.hci_type == 3:
            ptype = 0x08 if rec.direction == "TX" else 0x09
        else:
            ptype = 0xFC
        tv_sec = rec.timestamp_us // 1_000_000
        tv_usec = rec.timestamp_us % 1_000_000
        rec_len = 9 + len(rec.payload)
        out.extend(struct.pack(">IIIB", rec_len, tv_sec, tv_usec, ptype))
        out.extend(rec.payload)
    return bytes(out)


def parse_btsnoop(data: bytes) -> list[HciRecord]:
    """Parse Android btsnoop_hci.log (RFC 1761, datalink 1002 H4) into HCI records."""
    if len(data) < 16 or data[:8] != BTSNOOP_MAGIC:
        raise ValueError("Invalid btsnoop header magic")
    version, datalink = struct.unpack_from(">II", data, 8)
    if version != 1 or datalink != 1002:
        raise ValueError(f"Unsupported btsnoop version={version} datalink={datalink} (expected 1/1002 H4)")
    records: list[HciRecord] = []
    pos = 16
    total = len(data)
    while pos + 24 <= total:
        orig_len, incl_len, flags, _drops, ts_raw = struct.unpack_from(">IIIIQ", data, pos)
        pos += 24
        if pos + incl_len > total or incl_len < 1:
            break
        raw = data[pos : pos + incl_len]
        pos += incl_len
        hci_type = raw[0]
        direction = "RX" if (flags & 0x01) else "TX"
        ts_us = max(0, ts_raw - BTSNOOP_EPOCH_DELTA_US)
        records.append(HciRecord(ts_us, direction, hci_type, raw[1:]))
    return records


def build_btsnoop(records: Iterable[HciRecord]) -> bytes:
    """Serialize HciRecords into RFC 1761 btsnoop H4 binary format."""
    out = bytearray(BTSNOOP_MAGIC + struct.pack(">II", 1, 1002))
    for rec in records:
        h4 = bytes([rec.hci_type & 0xFF]) + rec.payload
        flags = (0x01 if rec.direction == "RX" else 0x00) | (0x02 if rec.hci_type in (1, 4) else 0x00)
        ts_raw = rec.timestamp_us + BTSNOOP_EPOCH_DELTA_US
        out.extend(struct.pack(">IIIIQ", len(h4), len(h4), flags, 0, ts_raw))
        out.extend(h4)
    return bytes(out)


def wrap_l2cap_acl(conn_handle: int, cid: int, sdu: bytes, *, pb_flag: int = 0x02) -> bytes:
    """Wrap an L2CAP SDU into a single HCI ACL payload (for building test fixtures)."""
    l2cap = struct.pack("<HH", len(sdu), cid) + sdu
    handle_flags = (conn_handle & 0x0FFF) | ((pb_flag & 0x03) << 12)
    return struct.pack("<HH", handle_flags, len(l2cap)) + l2cap


def build_l2cap_conn_req(ident: int, psm: int, scid: int) -> bytes:
    return struct.pack("<BBHHH", 0x02, ident, 4, psm, scid)


def build_l2cap_conn_rsp(ident: int, dcid: int, scid: int, result: int = 0, status: int = 0) -> bytes:
    return struct.pack("<BBHHHHH", 0x03, ident, 8, dcid, scid, result, status)


def extract_aacp_frames(records: Iterable[HciRecord], *, heuristic_fallback: bool = True) -> list[ExtractedAacpFrame]:
    """Reassemble HCI ACL -> L2CAP PDUs and extract all AACP (PSM 0x1001) frames."""
    # Per (conn_handle, direction) reassembly buffer: (expected_len, cid, buf)
    partial: dict[tuple[int, str], tuple[int, int, bytearray]] = {}
    # Opposite initiators may use the same command ID simultaneously.
    pending_sig: dict[tuple[int, str, int], tuple[int, int]] = {}
    # Known dynamic CID -> PSM per (conn_handle, direction)
    cid_to_psm: dict[tuple[int, str, int], int] = {}

    extracted: list[ExtractedAacpFrame] = []

    def _process_l2cap(ts_us: int, direction: str, handle: int, cid: int, payload: bytes) -> None:
        if cid == 0x0001:
            other = "RX" if direction == "TX" else "TX"
            pos = 0
            while pos + 4 <= len(payload):
                code, ident, size = struct.unpack_from("<BBH", payload, pos)
                pos += 4
                if pos + size > len(payload):
                    return
                body = payload[pos:pos + size]
                pos += size
                if code == 0x02 and size == 4:
                    pending_sig[handle, direction, ident] = struct.unpack("<HH", body)
                elif code == 0x03 and size == 8:
                    dcid, scid, result, _ = struct.unpack("<HHHH", body)
                    key = (handle, other, ident)
                    info = pending_sig.get(key)
                    if info and info[1] == scid and result != 1:  # Pending may precede success.
                        del pending_sig[key]
                        if result == 0 and min(scid, dcid) >= 0x40:
                            cid_to_psm[handle, other, dcid] = info[0]
                            cid_to_psm[handle, direction, scid] = info[0]
                elif code == 0x06 and size == 4:
                    dcid, scid = struct.unpack("<HH", body)
                    cid_to_psm.pop((handle, direction, dcid), None)
                    cid_to_psm.pop((handle, other, scid), None)
            return

        psm = cid_to_psm.get((handle, direction, cid))
        is_aacp = psm == aacp.AAP_PSM
        if psm is None and heuristic_fallback and cid >= 0x0040 and len(payload) >= 6:
            norm = aacp.normalize_header(payload)
            if norm.startswith(aacp.DATA_HEADER) or norm[:4] in (b"\x00\x00\x04\x00", b"\x01\x00\x04\x00"):
                is_aacp = True
        if is_aacp:
            pkt = aacp.decode_packet(payload)
            extracted.append(ExtractedAacpFrame(ts_us, direction, handle, cid, psm, payload, pkt))

    for rec in records:
        if rec.hci_type == 4 and rec.payload.startswith(b"\x05\x04\x00") and len(rec.payload) >= 6:
            # Successful HCI Disconnection Complete. Handles can be reused after reconnect.
            handle = struct.unpack_from("<H", rec.payload, 3)[0] & 0x0FFF
            for table in (partial, pending_sig, cid_to_psm):
                for key in list(table):
                    if key[0] == handle:
                        del table[key]
        if rec.hci_type != 2 or len(rec.payload) < 4:
            continue
        handle_flags, acl_len = struct.unpack_from("<HH", rec.payload, 0)
        handle = handle_flags & 0x0FFF
        pb = (handle_flags >> 12) & 0x03
        acl_data = rec.payload[4 : 4 + acl_len]
        key = (handle, rec.direction)

        if len(acl_data) != acl_len:
            partial.pop(key, None)
            continue
        if pb in (0x00, 0x02):  # Start of L2CAP PDU
            partial.pop(key, None)
            if len(acl_data) < 4:
                continue
            l2cap_len, cid = struct.unpack_from("<HH", acl_data, 0)
            body = bytearray(acl_data[4:])
            if len(body) == l2cap_len:
                _process_l2cap(rec.timestamp_us, rec.direction, handle, cid, bytes(body))
            elif len(body) < l2cap_len:
                partial[key] = (l2cap_len, cid, body)
        elif pb == 0x01 and key in partial:  # Continuation fragment
            l2cap_len, cid, body = partial[key]
            body.extend(acl_data)
            if len(body) >= l2cap_len:
                partial.pop(key, None)
                if len(body) == l2cap_len:
                    _process_l2cap(rec.timestamp_us, rec.direction, handle, cid, bytes(body))

    return extracted
