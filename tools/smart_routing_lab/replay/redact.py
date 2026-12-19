"""Deterministic redaction / pseudonymization for Bluetooth captures and protocol logs.

Ensures real MAC addresses, AirPods serial numbers, personal device names, and
sensitive keys are never persisted to Git or experiment reports.
"""
from __future__ import annotations

import re
from typing import Any

MAC_REGEX = re.compile(r"\b(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}\b")
SERIAL_REGEX = re.compile(r"\b(?:serial(?:Number)?\s*[=:]\s*)([A-Za-z0-9_-]{6,24})", re.IGNORECASE)
KEY_HEX_REGEX = re.compile(r"\b(?:linkKey|irk|ltk|encKey)\s*[=:]\s*[0-9A-Fa-f]{16,64}\b", re.IGNORECASE)


class Redactor:
    """Maps real identifiers consistently to synthetic locally-administered pseudonyms."""

    def __init__(self) -> None:
        self._mac_map: dict[str, str] = {}
        self._name_map: dict[str, str] = {}

    def pseudonym_mac(self, mac: str) -> str:
        norm = mac.strip().upper()
        if norm in ("00:00:00:00:00:00", "FF:FF:FF:FF:FF:FF"):
            return norm
        if norm not in self._mac_map:
            idx = len(self._mac_map) + 1
            self._mac_map[norm] = f"02:AA:00:00:{(idx >> 8) & 0xFF:02X}:{idx & 0xFF:02X}"
        return self._mac_map[norm]

    def pseudonym_name(self, name: str) -> str:
        if name in ("Android", "iPhone", "Mac", "iPad", "AirPods Pro", "NA", "Unknown", ""):
            return name
        if name not in self._name_map:
            self._name_map[name] = f"Device-{len(self._name_map) + 1}"
        return self._name_map[name]

    def redact_text(self, text: str) -> str:
        out = MAC_REGEX.sub(lambda m: self.pseudonym_mac(m.group(0)), text)
        out = SERIAL_REGEX.sub(lambda m: m.group(0).replace(m.group(1), "REDACTED-SERIAL"), out)
        out = KEY_HEX_REGEX.sub("REDACTED-KEY", out)
        return out

    def redact_object(self, obj: Any) -> Any:
        if isinstance(obj, dict):
            res: dict[Any, Any] = {}
            for k, v in obj.items():
                key_lower = str(k).lower()
                if key_lower in ("serial", "serialnumber", "linkkey", "irk", "ltk"):
                    res[k] = "REDACTED"
                elif key_lower in ("btname", "devicename", "name") and isinstance(v, str):
                    res[k] = self.pseudonym_name(v)
                elif key_lower in ("btaddress", "mac", "peer_mac", "sender", "target") and isinstance(v, str):
                    res[k] = self.pseudonym_mac(v)
                else:
                    res[k] = self.redact_object(v)
            return res
        if isinstance(obj, list):
            return [self.redact_object(item) for item in obj]
        if isinstance(obj, str):
            return self.redact_text(obj)
        if isinstance(obj, (bytes, bytearray)):
            return f"bytes({len(obj)})"
        return obj
