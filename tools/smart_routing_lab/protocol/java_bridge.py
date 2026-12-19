"""Persistent JVM bridge reusing LinkPods' real production Java protocol & policy classes."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
JAVA_PACKAGE_DIR = REPO_ROOT / "apps/android/src/local/airpods/handoffprobe"
BRIDGE_JAVA = Path(__file__).resolve().parent / "SmartRoutingBridge.java"

PRODUCTION_JAVA_FILES = [
    "AapPackets.java",
    "RoutingPackets.java",
    "SmartRouting.java",
    "RoutingPolicy.java",
    "PeerRoutingPolicy.java",
    "AudioLinkPolicy.java",
    "RootlessPolicy.java",
    "EarDetectionPolicy.java",
    "DeviceConfig.java",
]


def _find_jdk_tool(name: str) -> str:
    candidates: list[Path] = []
    if os.environ.get("JAVA_HOME"):
        candidates.append(Path(os.environ["JAVA_HOME"]) / "bin" / name)
    for brew_root in (
        Path("/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home/bin"),
        Path("/opt/homebrew/opt/openjdk/libexec/openjdk.jdk/Contents/Home/bin"),
        Path("/usr/local/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home/bin"),
    ):
        candidates.append(brew_root / name)
    for path in candidates:
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)
    found = shutil.which(name)
    if found:
        return found
    raise RuntimeError(f"Unable to locate {name}. Set JAVA_HOME to a JDK 17 installation.")


class LinkPodsJavaBridge:
    """Compiles and runs LinkPods' actual Java protocol & policy classes in a persistent JVM."""

    def __init__(self) -> None:
        self._tmpdir: tempfile.TemporaryDirectory[str] | None = None
        self._proc: subprocess.Popen[str] | None = None

    def start(self) -> "LinkPodsJavaBridge":
        if self._proc is not None and self._proc.poll() is None:
            return self
        javac = _find_jdk_tool("javac")
        java = _find_jdk_tool("java")
        self._tmpdir = tempfile.TemporaryDirectory(prefix="linkpods-sr-bridge-")
        out_dir = Path(self._tmpdir.name)
        sources = [str(JAVA_PACKAGE_DIR / f) for f in PRODUCTION_JAVA_FILES] + [str(BRIDGE_JAVA)]
        subprocess.run(
            [javac, "-encoding", "UTF-8", "-d", str(out_dir), *sources],
            check=True,
            capture_output=True,
            text=True,
        )
        self._proc = subprocess.Popen(
            [java, "-cp", str(out_dir), "local.airpods.handoffprobe.SmartRoutingBridge"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        pong = self.call("PING")
        if pong.get("result") != "PONG":
            raise RuntimeError(f"Unexpected JVM bridge PING response: {pong}")
        return self

    def close(self) -> None:
        if self._proc is not None:
            proc = self._proc
            self._proc = None
            try:
                if proc.stdin:
                    proc.stdin.close()
                proc.wait(timeout=3)
            except Exception:
                proc.kill()
                proc.wait(timeout=2)
            finally:
                if proc.stdout:
                    proc.stdout.close()
                if proc.stderr:
                    proc.stderr.close()
        if self._tmpdir is not None:
            self._tmpdir.cleanup()
            self._tmpdir = None

    def __enter__(self) -> "LinkPodsJavaBridge":
        return self.start()

    def __exit__(self, *_: Any) -> None:
        self.close()

    def call(self, *parts: Any) -> dict[str, Any]:
        if self._proc is None or self._proc.poll() is not None:
            self.start()
        assert self._proc is not None and self._proc.stdin is not None and self._proc.stdout is not None
        line = "\t".join(str(p).replace("\t", " ").replace("\n", " ") for p in parts)
        self._proc.stdin.write(line + "\n")
        self._proc.stdin.flush()
        reply = self._proc.stdout.readline()
        if not reply:
            stderr = self._proc.stderr.read() if self._proc.stderr else ""
            raise RuntimeError(f"Java bridge terminated unexpectedly: {stderr}")
        parsed = json.loads(reply)
        if not parsed.get("ok"):
            raise RuntimeError(f"Java bridge error for {parts[0]}: {parsed.get('error')}")
        return parsed

    # --- Protocol helpers ---
    def init_steps(self) -> list[tuple[int, bytes]]:
        res = self.call("INIT_STEPS")
        return [(int(s["delay_ms"]), bytes.fromhex(s["hex"])) for s in res["steps"]]

    def normalize(self, data: bytes) -> bytes:
        return bytes.fromhex(self.call("NORMALIZE", data.hex())["hex"])

    def encode_ownership(self, own: bool) -> bytes:
        return bytes.fromhex(self.call("ENCODE_OWNERSHIP", str(own).lower())["hex"])

    def encode_announce(self, self_mac: str, target_mac: str) -> bytes:
        return bytes.fromhex(self.call("ENCODE_ANNOUNCE", self_mac, target_mac)["hex"])

    def encode_media(self, self_mac: str, target_mac: str, streaming: bool) -> bytes:
        return bytes.fromhex(self.call("ENCODE_MEDIA", self_mac, target_mac, str(streaming).lower())["hex"])

    def encode_hijack(self, target_mac: str, reason: str = "Hijackv2", show_nearby: bool = False) -> bytes:
        return bytes.fromhex(self.call("ENCODE_HIJACK", target_mac, reason, str(show_nearby).lower())["hex"])

    def decode_smart_routing(self, wire: bytes) -> dict[str, Any] | None:
        return self.call("DECODE_SMART_ROUTING", wire.hex())["decoded"]

    def parse_ownership(self, wire: bytes) -> bool | None:
        return self.call("PARSE_OWNERSHIP", wire.hex())["owns"]

    def parse_connected(self, wire: bytes) -> list[str]:
        return list(self.call("PARSE_CONNECTED", wire.hex())["devices"])

    def parse_audio_source(self, wire: bytes) -> tuple[str | None, int]:
        res = self.call("PARSE_AUDIO_SOURCE", wire.hex())
        return res["mac"], int(res["source_type"])

    def parse_ear(self, wire: bytes) -> tuple[int, int] | None:
        ear = self.call("PARSE_EAR", wire.hex())["ear"]
        return (int(ear[0]), int(ear[1])) if ear is not None else None

    def choose_peer(self, target: str, local: str, peer: str, candidates: list[str], complete: bool = True) -> str:
        return str(self.call("CHOOSE_PEER", target, local, peer, str(complete).lower(), ",".join(candidates))["peer"])

    # --- Stateful session policy helpers ---
    def reset_session(self, session_id: str) -> None:
        self.call("RESET_SESSION", session_id)

    def routing_on_playback(self, sid: str, player: str, state: int, allow_take: bool = True) -> dict[str, Any]:
        return self.call("ROUTING_ON_PLAYBACK", sid, player, state, str(allow_take).lower())

    def routing_eval_take(self, sid: str, ready: bool, has_peer: bool, target_confirmed: bool) -> dict[str, Any]:
        return self.call("ROUTING_EVAL_TAKE", sid, str(ready).lower(), str(has_peer).lower(), str(target_confirmed).lower())

    def routing_on_remote(self, sid: str) -> str:
        return str(self.call("ROUTING_ON_REMOTE", sid)["action"])

    def routing_needs_claim(self, sid: str, owned: bool, local_media: bool) -> bool:
        return bool(self.call("ROUTING_NEEDS_CLAIM", sid, str(owned).lower(), str(local_media).lower())["needs_claim"])

    def routing_clear_pending(self, sid: str) -> None:
        self.call("ROUTING_CLEAR_PENDING", sid)

    def routing_reset(self, sid: str) -> None:
        self.call("ROUTING_RESET", sid)

    def peer_receive_wire(self, sid: str, wire: bytes, local_active: bool) -> dict[str, Any]:
        return self.call("PEER_RECEIVE_WIRE", sid, wire.hex(), str(local_active).lower())

    def peer_reset(self, sid: str) -> None:
        self.call("PEER_RESET", sid)

    def audio_want(self, sid: str, active: bool, state: int) -> dict[str, Any]:
        return self.call("AUDIO_WANT", sid, str(active).lower(), state)

    def audio_update(self, sid: str, state: int) -> dict[str, Any]:
        return self.call("AUDIO_UPDATE", sid, state)

    def audio_reset(self, sid: str) -> None:
        self.call("AUDIO_RESET", sid)

    def rootless_request(self, sid: str, now_ms: int, disconnected: bool, safe: bool) -> bool:
        return bool(self.call("ROOTLESS_REQUEST", sid, now_ms, str(disconnected).lower(), str(safe).lower())["allowed"])

    def rootless_profile(self, sid: str, now_ms: int, connected: bool) -> None:
        self.call("ROOTLESS_PROFILE", sid, now_ms, str(connected).lower())

    def rootless_release(self, sid: str, now_ms: int, idle: bool, safe: bool) -> bool:
        return bool(self.call("ROOTLESS_RELEASE", sid, now_ms, str(idle).lower(), str(safe).lower())["allowed"])

    def rootless_rejected(self, sid: str) -> None:
        self.call("ROOTLESS_REJECTED", sid)

    def rootless_reset(self, sid: str) -> None:
        self.call("ROOTLESS_RESET", sid)

    def ear_report(
        self, sid: str, primary: int, secondary: int, enabled: bool, playing: bool, allow_media: bool, now_ms: int
    ) -> str:
        return str(
            self.call(
                "EAR_REPORT",
                sid,
                primary,
                secondary,
                str(enabled).lower(),
                str(playing).lower(),
                str(allow_media).lower(),
                now_ms,
            )["action"]
        )

    def ear_external_play(self, sid: str) -> None:
        self.call("EAR_EXTERNAL_PLAY", sid)

    def ear_reset(self, sid: str) -> None:
        self.call("EAR_RESET", sid)
