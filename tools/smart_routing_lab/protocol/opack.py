"""Complete Apple OPACK binary codec for AirPods Smart Routing research.

Implements the CoreUtils OPACK tag space (reference: pyatv, apple_opack, podsd,
and LinkPods SmartRouting.java):
  - 0x01: True
  - 0x02: False
  - 0x03: End marker for endless arrays (0xDF) and dicts (0xEF)
  - 0x04: Null / None
  - 0x05: UUID (16 bytes, big-endian)
  - 0x06: Absolute Mach time / Date (8-byte float64 or uint64 LE; decoded as OpackDate)
  - 0x08..0x2F: Inline unsigned small integer (tag - 0x08, range 0..39)
  - 0x30..0x33: Multi-byte little-endian integer (1, 2, 4, 8 bytes)
  - 0x35: IEEE-754 float32 (LE)
  - 0x36: IEEE-754 float64 (LE)
  - 0x40..0x60: Short UTF-8 string (len = tag - 0x40, 0..32 bytes)
  - 0x61..0x64: Long UTF-8 string (length prefix = 1, 2, 4, 8 bytes LE)
  - 0x70..0x90: Short raw bytes (len = tag - 0x70, 0..32 bytes)
  - 0x91..0x94: Long raw bytes (length prefix = 1, 2, 4, 8 bytes LE)
  - 0xA0..0xC0: Single-byte back-reference pointer (index = tag - 0xA0)
  - 0xC1..0xC4: Multi-byte back-reference pointer (1, 2, 4, 8 bytes LE)
  - 0xD0..0xDE: Fixed-size array (count = tag - 0xD0, 0..14 items)
  - 0xDF: Endless array (terminated by 0x03)
  - 0xE0..0xEE: Fixed-size dictionary (count = tag - 0xE0, 0..14 pairs)
  - 0xEF: Endless dictionary (terminated by 0x03)

Note on integer signedness:
  CoreUtils encodes non-negative routing scores (e.g. 100 as 0x30 0x64, 301 as 0x31 0x2d 0x01)
  as little-endian integers. By default we decode 0x30..0x33 unsigned to match LinkPods
  SmartRouting.java and podsd, with optional signed=True when inspecting negative counters.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import struct
import uuid
from typing import Any


class OpackError(ValueError):
    """Raised when an OPACK payload is malformed, truncated, or exceeds limits."""


@dataclass(frozen=True)
class OpackDate:
    """Wrapper distinguishing OPACK 0x06 Mach/CFAbsoluteTime values from plain ints."""

    raw_bytes: bytes

    @property
    def as_uint64(self) -> int:
        return int.from_bytes(self.raw_bytes, "little", signed=False)

    @property
    def as_float64(self) -> float:
        return struct.unpack("<d", self.raw_bytes)[0]


def _is_dedupable(value: Any) -> bool:
    """Objects eligible for Apple OPACK's back-reference object table."""
    if value is None or isinstance(value, bool):
        return False
    if isinstance(value, (list, dict)):
        return False
    if isinstance(value, int) and 0 <= value <= 39:
        return False
    return True


def _dedup_key(value: Any) -> tuple[type, Any]:
    return (type(value), value)


def encode(
    value: Any,
    *,
    dedup: bool = True,
    inline_small_ints: bool = True,
    force_int_tags: bool = False,
) -> bytes:
    """Encode a Python value into Apple OPACK binary wire format.

    Args:
        value: bool, None, int, float, str, bytes, uuid.UUID, OpackDate, list, or dict.
        dedup: Enable OPACK object-table back-references (0xA0..0xC4).
        inline_small_ints: Encode 0..39 as single-byte 0x08..0x2F (standard Apple OPACK).
        force_int_tags: If True, always emit 0x30..0x33 for integers (never inline 0x08..0x2F).
    """
    out = bytearray()
    table: dict[tuple[type, Any], int] = {}

    def _emit_ref(index: int) -> None:
        if index <= 0x20:
            out.append(0xA0 + index)
        elif index <= 0xFF:
            out.append(0xC1)
            out.append(index)
        elif index <= 0xFFFF:
            out.append(0xC2)
            out.extend(struct.pack("<H", index))
        elif index <= 0xFFFFFFFF:
            out.append(0xC3)
            out.extend(struct.pack("<I", index))
        else:
            out.append(0xC4)
            out.extend(struct.pack("<Q", index))

    def _write_len_prefixed(base_short: int, base_long: int, raw: bytes) -> None:
        n = len(raw)
        if n <= 32:
            out.append(base_short + n)
        elif n <= 0xFF:
            out.append(base_long)
            out.append(n)
        elif n <= 0xFFFF:
            out.append(base_long + 1)
            out.extend(struct.pack("<H", n))
        elif n <= 0xFFFFFFFF:
            out.append(base_long + 2)
            out.extend(struct.pack("<I", n))
        else:
            out.append(base_long + 3)
            out.extend(struct.pack("<Q", n))
        out.extend(raw)

    def _encode(obj: Any, depth: int) -> None:
        if depth > 16:
            raise OpackError("OPACK nesting depth exceeds limit (16)")

        if obj is True:
            out.append(0x01)
            return
        if obj is False:
            out.append(0x02)
            return
        if obj is None:
            out.append(0x04)
            return

        if isinstance(obj, int):
            if inline_small_ints and not force_int_tags and 0 <= obj <= 39:
                out.append(0x08 + obj)
                return
            key = _dedup_key(obj)
            if dedup and key in table:
                _emit_ref(table[key])
                return
            if obj < 0:
                if -128 <= obj <= 127:
                    out.append(0x30)
                    out.extend(struct.pack("<b", obj))
                elif -32768 <= obj <= 32767:
                    out.append(0x31)
                    out.extend(struct.pack("<h", obj))
                elif -2147483648 <= obj <= 2147483647:
                    out.append(0x32)
                    out.extend(struct.pack("<i", obj))
                elif -(1 << 63) <= obj < (1 << 63):
                    out.append(0x33)
                    out.extend(struct.pack("<q", obj))
                else:
                    raise OpackError(f"Integer out of 64-bit range: {obj}")
            else:
                if obj <= 0xFF:
                    out.append(0x30)
                    out.append(obj)
                elif obj <= 0xFFFF:
                    out.append(0x31)
                    out.extend(struct.pack("<H", obj))
                elif obj <= 0xFFFFFFFF:
                    out.append(0x32)
                    out.extend(struct.pack("<I", obj))
                elif obj <= 0xFFFFFFFFFFFFFFFF:
                    out.append(0x33)
                    out.extend(struct.pack("<Q", obj))
                else:
                    raise OpackError(f"Integer out of uint64 range: {obj}")
            if key not in table:
                table[key] = len(table)
            return

        if isinstance(obj, float):
            if math.isnan(obj):
                # Do not deduplicate NaN.
                out.append(0x36)
                out.extend(struct.pack("<d", obj))
                return
            key = _dedup_key(obj)
            if dedup and key in table:
                _emit_ref(table[key])
                return
            out.append(0x36)
            out.extend(struct.pack("<d", obj))
            if key not in table:
                table[key] = len(table)
            return

        if isinstance(obj, uuid.UUID):
            key = _dedup_key(obj)
            if dedup and key in table:
                _emit_ref(table[key])
                return
            out.append(0x05)
            out.extend(obj.bytes)
            if key not in table:
                table[key] = len(table)
            return

        if isinstance(obj, OpackDate):
            if len(obj.raw_bytes) != 8:
                raise OpackError("OpackDate requires 8 raw bytes")
            key = _dedup_key(obj)
            if dedup and key in table:
                _emit_ref(table[key])
                return
            out.append(0x06)
            out.extend(obj.raw_bytes)
            if key not in table:
                table[key] = len(table)
            return

        if isinstance(obj, str):
            key = _dedup_key(obj)
            if dedup and key in table:
                _emit_ref(table[key])
                return
            _write_len_prefixed(0x40, 0x61, obj.encode("utf-8"))
            if key not in table:
                table[key] = len(table)
            return

        if isinstance(obj, (bytes, bytearray)):
            raw = bytes(obj)
            key = _dedup_key(raw)
            if dedup and key in table:
                _emit_ref(table[key])
                return
            _write_len_prefixed(0x70, 0x91, raw)
            if key not in table:
                table[key] = len(table)
            return

        if isinstance(obj, (list, tuple)):
            n = len(obj)
            if n <= 14:
                out.append(0xD0 + n)
                for item in obj:
                    _encode(item, depth + 1)
            else:
                out.append(0xDF)
                for item in obj:
                    _encode(item, depth + 1)
                out.append(0x03)
            return

        if isinstance(obj, dict):
            n = len(obj)
            if n <= 14:
                out.append(0xE0 + n)
                for k, v in obj.items():
                    _encode(k, depth + 1)
                    _encode(v, depth + 1)
            else:
                out.append(0xEF)
                for k, v in obj.items():
                    _encode(k, depth + 1)
                    _encode(v, depth + 1)
                out.append(0x03)
            return

        raise OpackError(f"Unsupported OPACK type: {type(obj).__name__}")

    _encode(value, 0)
    return bytes(out)


def decode(
    data: bytes | bytearray | memoryview,
    *,
    offset: int = 0,
    strict_end: bool = True,
    signed_ints: bool = False,
    max_depth: int = 16,
) -> tuple[Any, int]:
    """Decode an OPACK binary stream starting at `offset`.

    Returns:
        (decoded_value, next_offset)
    """
    buf = bytes(data)
    pos = offset
    end = len(buf)
    objects: list[Any] = []
    seen_keys: set[tuple[type, Any]] = set()

    def _next_byte() -> int:
        nonlocal pos
        if pos >= end:
            raise OpackError(f"Unexpected end of OPACK stream at offset {pos}")
        b = buf[pos]
        pos += 1
        return b

    def _read_bytes(count: int) -> bytes:
        nonlocal pos
        if count < 0 or pos + count > end:
            raise OpackError(f"Truncated OPACK payload: need {count} bytes at offset {pos}, have {end - pos}")
        chunk = buf[pos : pos + count]
        pos += count
        return chunk

    def _read_uint(size: int) -> int:
        return int.from_bytes(_read_bytes(size), "little", signed=False)

    def _register(val: Any) -> Any:
        # Mirror encode(): explicit multi-byte tags (including 0x30..0x33 for 0..39)
        # enter the object table; NaN floats are never deduplicated.
        if isinstance(val, float) and math.isnan(val):
            return val
        key = _dedup_key(val)
        if key not in seen_keys:
            seen_keys.add(key)
            objects.append(val)
        return val

    def _decode(depth: int) -> Any:
        nonlocal pos
        if depth > max_depth:
            raise OpackError(f"OPACK nesting depth exceeded ({max_depth})")
        tag = _next_byte()

        if tag == 0x01:
            return True
        if tag == 0x02:
            return False
        if tag == 0x04:
            return None
        if tag == 0x05:
            return _register(uuid.UUID(bytes=_read_bytes(16)))
        if tag == 0x06:
            return _register(OpackDate(_read_bytes(8)))
        if 0x08 <= tag <= 0x2F:
            return tag - 0x08
        if 0x30 <= tag <= 0x33:
            size = 1 << (tag - 0x30)
            val = int.from_bytes(_read_bytes(size), "little", signed=signed_ints)
            return _register(val)
        if tag == 0x35:
            val = struct.unpack("<f", _read_bytes(4))[0]
            return _register(val)
        if tag == 0x36:
            val = struct.unpack("<d", _read_bytes(8))[0]
            return _register(val)
        if 0x40 <= tag <= 0x64:
            if tag <= 0x60:
                count = tag - 0x40
            else:
                count = _read_uint(1 << (tag - 0x61))
            raw = _read_bytes(count)
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise OpackError(f"Invalid UTF-8 string in OPACK at offset {pos - count}") from exc
            return _register(text)
        if 0x70 <= tag <= 0x94:
            if tag <= 0x90:
                count = tag - 0x70
            else:
                count = _read_uint(1 << (tag - 0x91))
            return _register(_read_bytes(count))
        if 0xA0 <= tag <= 0xC0:
            idx = tag - 0xA0
            if idx >= len(objects):
                raise OpackError(f"OPACK back-reference index {idx} out of range (table size {len(objects)})")
            return objects[idx]
        if 0xC1 <= tag <= 0xC4:
            idx = _read_uint(1 << (tag - 0xC1))
            if idx >= len(objects):
                raise OpackError(f"OPACK extended back-reference index {idx} out of range (table size {len(objects)})")
            return objects[idx]
        if 0xD0 <= tag <= 0xDE:
            count = tag - 0xD0
            return [_decode(depth + 1) for _ in range(count)]
        if tag == 0xDF:
            items: list[Any] = []
            while True:
                if pos >= end:
                    raise OpackError("Unterminated endless OPACK array (0xDF)")
                if buf[pos] == 0x03:
                    pos += 1
                    break
                items.append(_decode(depth + 1))
            return items
        if 0xE0 <= tag <= 0xEE:
            count = tag - 0xE0
            mapping: dict[Any, Any] = {}
            for _ in range(count):
                k = _decode(depth + 1)
                v = _decode(depth + 1)
                mapping[k] = v
            return mapping
        if tag == 0xEF:
            mapping = {}
            while True:
                if pos >= end:
                    raise OpackError("Unterminated endless OPACK dictionary (0xEF)")
                if buf[pos] == 0x03:
                    pos += 1
                    break
                k = _decode(depth + 1)
                v = _decode(depth + 1)
                mapping[k] = v
            return mapping

        raise OpackError(f"Unknown OPACK tag 0x{tag:02X} at offset {pos - 1}")

    result = _decode(0)
    if strict_end and pos != end:
        raise OpackError(f"Trailing bytes after OPACK root value: consumed {pos}/{end}")
    return result, pos


def decode_root(data: bytes | bytearray | memoryview, *, signed_ints: bool = False) -> Any:
    """Convenience helper returning only the decoded root object."""
    value, _ = decode(data, strict_end=True, signed_ints=signed_ints)
    return value
