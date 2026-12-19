"""Offline Group A comparison. Never export opaque payloads or unified log text."""
from __future__ import annotations

from typing import Any

from ..protocol import aacp
from ..protocol.java_bridge import LinkPodsJavaBridge
from . import capture, logs, redact

SCORES = {"localscore", "remotescore", "audioRoutingScore", "otherDeviceAudioCategory",
          "idleTime", "nearbyAudioScore"}
SWITCHES = {"SmartRoutingKeyShowNearbyUI", "audioRoutingSetOwnershipToFalse", "newTipi"}
KNOWN = SCORES | SWITCHES | {"btAddress", "btName", "playingApp", "reason", "hostStreamingState"}
REASONS = ("ManualRoute", "ReverseBannerTapped", "Hijackv2", "hijackv2")


def public_fields(parsed: dict[str, Any], red: redact.Redactor) -> dict[str, Any]:
    """Allow only known protocol fields. Unknown OPACK keys can themselves contain identifiers."""
    out = red.redact_object({k: v for k, v in parsed.items()
                             if k not in ("fields", "payload_hex", "trailing")})
    if "payload_hex" in parsed:
        out["payload_length"] = len(parsed["payload_hex"]) // 2
    if "fields" in parsed:
        fields = parsed["fields"]
        safe = {}
        for k, v in fields.items():
            if k in SCORES and type(v) is int and 0 <= v <= 65535:
                safe[k] = v
            elif k in SWITCHES and isinstance(v, bool):
                safe[k] = v
            elif (k == "reason" and v in REASONS) or (k == "hostStreamingState" and v in ("YES", "NO")):
                safe[k] = v
            elif k in KNOWN:
                safe[k] = "<omitted>"
        out.update(fields=safe, unknown_key_count=len(fields.keys() - KNOWN))
    return out


def _reference_fields(java: LinkPodsJavaBridge) -> dict[str, dict[str, Any]]:
    local, peer = "02:AA:00:00:00:01", "02:AA:00:00:00:02"
    packets = {
        "announce": java.encode_announce(local, peer),
        "playing": java.encode_media(local, peer, True),
        "idle": java.encode_media(local, peer, False),
        "manual": java.encode_hijack(peer, "ManualRoute"),
        "auto": java.encode_hijack(peer),
        "manual_ui": java.encode_hijack(peer, "ManualRoute", True),
        "auto_ui": java.encode_hijack(peer, "hijackv2", True),
    }
    return {name: aacp.decode_packet(wire).parsed["fields"] for name, wire in packets.items()}


def _template(fields: dict[str, Any]) -> str | None:
    reason = fields.get("reason")
    if reason in ("ManualRoute", "Hijackv2", "hijackv2"):
        mode = "manual" if reason == "ManualRoute" else "auto"
        return mode + ("_ui" if fields.get("SmartRoutingKeyShowNearbyUI") is True else "")
    if fields.get("newTipi") is True:
        return "announce"
    return {"YES": "playing", "NO": "idle"}.get(str(fields.get("hostStreamingState")))


def report(frames: list[capture.ExtractedAacpFrame], events: list[logs.SyncedLogEvent],
           java: LinkPodsJavaBridge) -> dict[str, Any]:
    refs = _reference_fields(java)
    flags = next(raw for _, raw in java.init_steps() if raw[4:6] == b"\x4d\x00")
    red = redact.Redactor()
    rows = []
    previous = {}
    timeline = []
    handles = {}
    for f in frames:
        pkt = f.packet
        op = pkt.opcode
        item = public_fields(pkt.parsed, red)
        item.update(direction=f.direction, opcode=f"0x{op:04X}" if op is not None else None,
                    valid=pkt.valid, length=len(f.raw), psm_confirmed=f.psm == aacp.AAP_PSM,
                    link=handles.setdefault(f.conn_handle, len(handles) + 1))
        if op == 0x4D and pkt.valid and f.direction == "TX":
            item["different_offsets_vs_java"] = [i for i, (a, b) in enumerate(zip(flags, pkt.raw)) if a != b]
        elif op == 0x14 and pkt.valid:
            item["priority_count"] = len(item["macs"])
        elif op == 0x4F:
            # Unknown semantics. Compare only within the same link and direction.
            key = (f.conn_handle, f.direction, f.cid)
            old = previous.get(key)
            if old is not None:
                item["changed_payload_offsets"] = [i for i, (a, b) in enumerate(zip(old, pkt.raw[6:])) if a != b]
                item["length_delta"] = len(pkt.raw) - 6 - len(old)
            previous[key] = pkt.raw[6:]
        elif op == 0x10 and pkt.valid and f.direction == "TX":
            fields = pkt.parsed["fields"]
            name = _template(fields)
            if name:
                ref = refs[name]
                item.update(java_template=name, missing=sorted(ref.keys() - fields.keys()),
                            extra=sorted((fields.keys() - ref.keys()) & KNOWN),
                            changed=sorted(k for k in ref.keys() & fields.keys()
                                           if k not in ("btAddress", "btName", "playingApp")
                                           and (type(ref[k]) != type(fields[k]) or ref[k] != fields[k])))
        timeline.append(logs.SyncedLogEvent(f.timestamp_us // 1000, "aacp", "FRAME", str(len(rows))))
        rows.append(item)
    merged = logs.merge_and_align_timelines({"aacp": timeline, "mac": events})
    return {
        "java_feature_mask": int.from_bytes(flags[6:], "little"),
        "frames": len(rows), "mac_events": len(events),
        "confirmed_valid_frames": sum(r["valid"] and r["psm_confirmed"] for r in rows),
        "log_overlap": (min(e.timestamp_ms for e in events) <= max(e.timestamp_ms for e in timeline)
                        and max(e.timestamp_ms for e in events) >= min(e.timestamp_ms for e in timeline))
                       if events and timeline else None,
        "timeline": [{"ms": e.timestamp_ms, **(rows[int(e.message)] if e.device == "aacp"
                                               else {"mac": e.category})} for e in merged],
    }
