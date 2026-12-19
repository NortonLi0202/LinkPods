"""macOS unified log + Android ADB logcat parsers and multi-device timeline synchronizer.

Supports offline comparison of:
  - Group A: Mac + iPhone + AirPods (macOS audioaccessoryd / CoreAudio logs + .pklg)
  - Group B: Android + iPhone + AirPods (Android AirPodsAutoHandoff logcat + btsnoop)
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import re
from typing import Iterable

from .redact import Redactor

# Example macOS syslog line:
# 2026-12-19 02:10:01.123456+0800  localhost audioaccessoryd[512]: [com.apple.bluetooth:SmartRouting] ...
MACOS_SYSLOG_RE = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}\.\d+(?:[+-]\d{2}:?\d{2})?)\s+\S+\s+(?P<proc>[\w.-]+)(?:\([^)]*\))?\[\d+(?::[^\]]+)?\]:\s*(?P<msg>.*)$"
)

# Example Android logcat -v threadtime OR HandoffService handoff.log:
# 12-19 02:10:01.123  9980  9980 I AirPodsAutoHandoff: TAKE reason=player-play ...
ANDROID_LOGCAT_RE = re.compile(
    r"^(?P<md>\d{2}-\d{2})\s+(?P<hms>\d{2}:\d{2}:\d{2}\.\d+)\s+\d+\s+\d+\s+[VDIWEF]\s+(?P<tag>[\w.-]+)\s*:\s*(?P<msg>.*)$"
)
HANDOFF_LOG_RE = re.compile(r"^(?P<epoch_ms>\d{13})\s+(?P<msg>.*)$")

MACOS_KEYWORDS = (
    "SmartRouting",
    "Smart Routing",
    "AudioStateSnapshot",
    "Hijackv2",
    "ManualRoute",
    "TipiElection",
    "SetOwnershipToFalse",
    "SendManualRouteInfoToWx",
    "CoreAudio",
    "AVAudioRoutingArbiter",
    "ownership",
    "audioSource",
)


@dataclass(frozen=True)
class SyncedLogEvent:
    timestamp_ms: int
    device: str
    category: str
    message: str


def _parse_iso_ms(ts_str: str) -> int:
    dt = datetime.fromisoformat(ts_str)
    return int(dt.replace(microsecond=0).timestamp()) * 1000 + dt.microsecond // 1000


def parse_macos_unified_log(text: str, *, device: str = "mac", redactor: Redactor | None = None) -> list[SyncedLogEvent]:
    red = redactor or Redactor()
    events: list[SyncedLogEvent] = []
    for raw_line in text.splitlines():
        m = MACOS_SYSLOG_RE.match(raw_line.strip())
        if not m:
            continue
        proc = m.group("proc")
        msg = m.group("msg")
        if proc not in ("audioaccessoryd", "coreaudiod", "bluetoothd", "CoreAudio") and not any(k in msg for k in MACOS_KEYWORDS):
            continue
        ts_ms = _parse_iso_ms(m.group("ts"))
        cat = _classify_macos_event(msg)
        events.append(SyncedLogEvent(ts_ms, device, cat, red.redact_text(msg)))
    return events


def _classify_macos_event(msg: str) -> str:
    if "ManualRoute" in msg:
        return "MANUAL_ROUTE"
    if "Hijackv2" in msg or "SetOwnershipToFalse" in msg:
        return "HIJACK"
    if "TipiElection" in msg or "AudioStateSnapshot" in msg:
        return "ARBITRATION"
    if "ownership" in msg.lower():
        return "OWNERSHIP"
    if "CoreAudio" in msg or "default output" in msg.lower():
        return "AUDIO_ROUTE"
    return "DAEMON"


def parse_android_log(
    text: str,
    *,
    year: int = 2026,
    device: str = "android",
    redactor: Redactor | None = None,
) -> list[SyncedLogEvent]:
    red = redactor or Redactor()
    events: list[SyncedLogEvent] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        m_ep = HANDOFF_LOG_RE.match(line)
        if m_ep:
            ts_ms = int(m_ep.group("epoch_ms"))
            msg = m_ep.group("msg")
            events.append(SyncedLogEvent(ts_ms, device, _classify_android_event(msg), red.redact_text(msg)))
            continue
        m_lc = ANDROID_LOGCAT_RE.match(line)
        if m_lc:
            tag = m_lc.group("tag")
            msg = m_lc.group("msg")
            if tag not in ("AirPodsAutoHandoff", "A2dpService", "HeadsetService", "BluetoothAdapter"):
                continue
            dt = datetime.strptime(f"{year}-{m_lc.group('md')} {m_lc.group('hms')}", "%Y-%m-%d %H:%M:%S.%f")
            ts_ms = int(dt.timestamp() * 1000)
            events.append(SyncedLogEvent(ts_ms, device, _classify_android_event(msg), red.redact_text(msg)))
    return events


def _classify_android_event(msg: str) -> str:
    for prefix in ("TAKE", "RELEASE", "OWNERSHIP", "AUDIO_SOURCE", "PEER_ROUTING", "A2DP_STATE", "ROOTLESS", "PLAYER", "AAP_"):
        if msg.startswith(prefix):
            return prefix.rstrip("_")
    return "SERVICE"


def merge_and_align_timelines(
    streams: dict[str, Iterable[SyncedLogEvent]],
    *,
    clock_offsets_ms: dict[str, int] | None = None,
) -> list[SyncedLogEvent]:
    """Shift each device stream by clock_offsets_ms[device] and return a unified relative timeline."""
    offsets = clock_offsets_ms or {}
    merged: list[SyncedLogEvent] = []
    for dev, items in streams.items():
        shift = int(offsets.get(dev, 0))
        for item in items:
            merged.append(SyncedLogEvent(item.timestamp_ms + shift, item.device, item.category, item.message))
    merged.sort(key=lambda e: (e.timestamp_ms, e.device))
    if not merged:
        return []
    t0 = merged[0].timestamp_ms
    return [SyncedLogEvent(e.timestamp_ms - t0, e.device, e.category, e.message) for e in merged]
