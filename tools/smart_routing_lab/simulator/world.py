"""Multi-device simulation world wiring VirtualClock, Transport, AirPods, iPhone, Android, and optional Mac."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..protocol.java_bridge import LinkPodsJavaBridge
from ..transport.channel import FaultProfile, VirtualTransport
from ..transport.clock import VirtualClock
from .airpods import VirtualAirPods
from .android import VirtualAndroid
from .iphone import VirtualIPhone
from .models import (
    AirPodsFirmwareConfig,
    AndroidHostConfig,
    IPhoneHostConfig,
    MACBOOK_MAC,
    APPLE_VENDOR_ID,
)


@dataclass
class TimelineEvent:
    timestamp_ms: int
    source: str
    detail: str


class SimulationWorld:
    def __init__(
        self,
        *,
        seed: int = 0,
        firmware: AirPodsFirmwareConfig | None = None,
        android_cfg: AndroidHostConfig | None = None,
        iphone_cfg: IPhoneHostConfig | None = None,
        faults: FaultProfile | None = None,
        java_bridge: LinkPodsJavaBridge | None = None,
        session_id: str = "s1",
        record_events: bool = True,
        with_mac: bool = False,
    ) -> None:
        self.seed = seed
        self.clock = VirtualClock(start_ms=0)
        self.record_events = record_events
        self.events: list[TimelineEvent] = []
        self.transport = VirtualTransport(self.clock, seed=seed, faults=faults, record_frames=record_events)

        def _on_profile(host_id: str, profile: str, state: int) -> None:
            if host_id == "android":
                self.android.on_profile_event(profile, state)

        self.airpods = VirtualAirPods(
            self.clock,
            self.transport,
            config=firmware,
            on_profile_event=_on_profile,
            on_event=self._record if record_events else None,
        )
        self.iphone = VirtualIPhone(
            self.clock,
            self.transport,
            self.airpods,
            config=iphone_cfg,
            on_event=self._record if record_events else None,
        )
        self.android = VirtualAndroid(
            self.clock,
            self.transport,
            self.airpods,
            config=android_cfg,
            java_bridge=java_bridge,
            session_id=session_id,
            on_event=self._record if record_events else None,
        )
        self.mac: VirtualIPhone | None = None
        if with_mac:
            self.mac = VirtualIPhone(
                self.clock,
                self.transport,
                self.airpods,
                config=IPhoneHostConfig(mac=MACBOOK_MAC, vendor_id=APPLE_VENDOR_ID),
                host_id="mac",
                on_event=self._record if record_events else None,
            )

    def _record(self, ts: int, source: str, detail: str) -> None:
        if self.record_events:
            self.events.append(TimelineEvent(ts, source, detail))

    def bootstrap_dual_aacp(self) -> None:
        """Connect both iPhone and Android ACL+A2DP+AACP and complete initialization handshakes."""
        self.iphone.connect(with_a2dp=True, with_aacp=True)
        self.clock.advance_by(200)
        self.airpods.connect_acl("android", with_a2dp=True, with_hfp=False)
        self.android.start_aacp_session()
        self.clock.advance_by(1200)

    def bootstrap_rootless_disconnected(self) -> None:
        """Connect iPhone only; Android starts A2DP-disconnected (matches SM-X810 before=0)."""
        self.iphone.connect(with_a2dp=True, with_aacp=True)
        self.clock.advance_by(800)

    def bootstrap_hybrid_coexisting(self) -> None:
        """Both iPhone and Android have A2DP connected without AACP (matches SM-X810 23:01 observation)."""
        self.iphone.connect(with_a2dp=True, with_aacp=True)
        self.clock.advance_by(300)
        self.airpods.connect_acl("android", with_a2dp=True, with_hfp=False)
        self.clock.advance_by(800)

    def count_ping_pongs(self) -> int:
        """Count unintended automatic back-and-forth audio_source oscillations (< 3s without new user start)."""
        switches: list[tuple[int, str]] = []
        user_starts: list[int] = []
        for ev in self.events:
            if ev.source in ("iphone.media_start", "iphone.call_start", "iphone.reverse_banner_tapped", "iphone.manual_route", "mac.media_start"):
                user_starts.append(ev.timestamp_ms)
            elif ev.source == "airpods.audio_source":
                parts = dict(item.split("=", 1) for item in ev.detail.split() if "=" in item)
                if parts.get("type") != "0":
                    switches.append((ev.timestamp_ms, parts.get("mac", "")))
        ping_pongs = 0
        for i in range(2, len(switches)):
            if (
                switches[i][1] == switches[i - 2][1]
                and switches[i][1] != switches[i - 1][1]
                and switches[i][0] - switches[i - 2][0] < 3000
            ):
                # Exclude if a user explicitly initiated playback between switches[i-1] and switches[i]
                if not any(switches[i - 1][0] <= u <= switches[i][0] for u in user_starts):
                    ping_pongs += 1
        return ping_pongs
