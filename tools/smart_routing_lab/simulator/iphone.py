"""Virtual iPhone (iOS audioaccessoryd / BTSmartRoutingDaemon) simulator.

Models documented iOS Smart Routing behaviors:
  - Normal media playback (category 301) -> pauses on Hijackv2 / ManualRoute; does NOT auto-resume
  - Sticky livestream (e.g. tv.danmaku.bilianime, category 301) -> stays playing and runs Tipi re-election
  - Incoming phone call (category 501, HFP) -> preempts media unconditionally
  - Notification / route chatter (category 100) -> must not steal media
  - Explicit ReverseBannerTapped / ManualRoute -> reclaims immediately
  - Rootless fallback reality: if Android holds A2DP or HFP exclusively without AACP, iPhone
    tapping play stays on speaker until Android disconnects both A2DP and HFP.
"""
from __future__ import annotations

from typing import Callable

from ..protocol import aacp
from ..transport.channel import VirtualTransport
from ..transport.clock import TimerHandle, VirtualClock
from .airpods import VirtualAirPods
from .models import IPhoneHostConfig


class VirtualIPhone:
    def __init__(
        self,
        clock: VirtualClock,
        transport: VirtualTransport,
        airpods: VirtualAirPods,
        config: IPhoneHostConfig | None = None,
        host_id: str = "iphone",
        on_event: Callable[[int, str, str], None] | None = None,
    ) -> None:
        self.clock = clock
        self.transport = transport
        self.airpods = airpods
        self.config = config or IPhoneHostConfig()
        self.host_id = host_id
        self.mac = self.config.mac
        self.on_event = on_event

        self.playing: bool = False
        self.is_livestream: bool = False
        self.playing_app: str = "NA"
        self.in_call: bool = False
        self.owns: bool = False
        self.peer_macs: set[str] = set()
        self.banner_visible: bool = False
        self.reclaim_count: int = 0
        self.paused_by_handoff: bool = False
        self._reclaim_timer: TimerHandle | None = None

        self.airpods.register_host(self.host_id, self.mac, self.config.vendor_id)
        self.transport.register(self.host_id, self._on_aacp_frame)

    def _log(self, kind: str, detail: str) -> None:
        if self.on_event:
            self.on_event(self.clock.now_ms, f"{self.host_id}.{kind}", detail)

    def connect(self, *, with_a2dp: bool = True, with_aacp: bool = True) -> bool:
        ok = self.airpods.connect_acl(self.host_id, with_a2dp=with_a2dp)
        if not ok:
            return False
        if with_aacp and self.airpods.connect_aacp(self.host_id, stack_patched=True):
            self.transport.send(self.host_id, "airpods", aacp.build_handshake())
            self.clock.schedule_in(20, lambda: self.transport.send(self.host_id, "airpods", aacp.build_feature_flags(0xFF)))
            self.clock.schedule_in(40, lambda: self.transport.send(self.host_id, "airpods", aacp.build_request_notifications()))
        return True

    def start_media(self, app: str = "com.apple.Music", *, livestream: bool = False) -> None:
        self.playing = True
        self.is_livestream = livestream
        self.playing_app = app
        self.paused_by_handoff = False
        self.reclaim_count = 0
        self._log("media_start", f"app={app} livestream={livestream}")
        self._attempt_claim(reason="Hijackv2", category=aacp.AudioCategory.MEDIA)

    def stop_media(self) -> None:
        self.playing = False
        self.is_livestream = False
        self.playing_app = "NA"
        self.clock.cancel(self._reclaim_timer)
        self._reclaim_timer = None
        self.airpods.set_host_stream(self.host_id, streaming_media=False)
        self._log("media_stop", "")
        self._broadcast_media_info(False, aacp.AudioCategory.MEDIA)

    def send_notification_chatter(self) -> None:
        """Short notification / route-only report (category 100) that must NOT preempt peer."""
        self._log("notification_chatter", "category=100")
        for peer in sorted(self.peer_macs):
            self.transport.send(
                self.host_id,
                "airpods",
                aacp.build_media_information(
                    self.mac, peer, streaming=True, playing_app="Unknown", bt_name="iPhone", category=100
                ),
            )

    def start_call(self) -> None:
        self.in_call = True
        self._log("call_start", "")
        self._attempt_claim(reason="Hijackv2", category=aacp.AudioCategory.CALL_OR_HIGH, is_call=True)

    def end_call(self) -> None:
        self.in_call = False
        self.airpods.set_host_stream(self.host_id, in_call=False)
        self.airpods.disconnect_hfp(self.host_id)
        self._log("call_end", "")
        self._broadcast_media_info(self.playing, aacp.AudioCategory.MEDIA)

    def tap_reverse_banner(self) -> None:
        """User explicitly taps 'Move to iPhone' banner."""
        self.banner_visible = False
        self.playing = True
        self.paused_by_handoff = False
        self._log("reverse_banner_tapped", "")
        for peer in sorted(self.peer_macs):
            self.transport.send(self.host_id, "airpods", aacp.build_reverse_banner_tapped(peer))
        self._claim_airpods_audio(is_call=False)

    def manual_route_to_iphone(self) -> None:
        self.playing = True
        self.paused_by_handoff = False
        self._log("manual_route", "")
        for peer in sorted(self.peer_macs):
            self.transport.send(
                self.host_id,
                "airpods",
                aacp.build_hijack_request(peer, reason="ManualRoute", local_score=301, audio_routing_score=301, remote_score=301),
            )
        self._claim_airpods_audio(is_call=False)

    def _can_auto_grab_without_aacp(self) -> bool:
        """Reality observed in ROOTLESS_RESEARCH.md (23:13 & 23:42):
        If another non-Apple host holds A2DP or HFP without AACP, iPhone tapping Play stays
        on speaker rather than force-preempting Classic BT — UNLESS the other host released both
        A2DP and HFP, OR iPhone itself already holds A2DP (coexisting dual link).
        """
        st = self.airpods.hosts[self.host_id]
        if st.a2dp_state == 2:
            return True
        # Check if any other host is holding A2DP or HFP exclusively without AACP relay
        for other in self.airpods.hosts.values():
            if other.host_id == self.host_id:
                continue
            if (other.a2dp_state == 2 or other.hfp_state == 2) and not (st.aacp_connected and other.aacp_connected):
                return False
        return True

    def _attempt_claim(self, *, reason: str, category: int, is_call: bool = False) -> None:
        st = self.airpods.hosts[self.host_id]
        if not st.aacp_connected and not self._can_auto_grab_without_aacp():
            self._log("claim_blocked_speaker", "peer holds A2DP/HFP exclusively without AACP")
            return
        self._broadcast_media_info(True, category)
        if st.aacp_connected:
            for peer in sorted(self.peer_macs):
                self.transport.send(
                    self.host_id,
                    "airpods",
                    aacp.build_hijack_request(
                        peer,
                        reason=reason,
                        local_score=int(category),
                        audio_routing_score=int(category),
                        remote_score=301,
                        show_nearby_ui=True,
                    ),
                )
        self._claim_airpods_audio(is_call=is_call)

    def _claim_airpods_audio(self, *, is_call: bool) -> None:
        st = self.airpods.hosts[self.host_id]
        if not st.acl_connected:
            if not self.airpods.connect_acl(self.host_id, with_a2dp=not is_call, with_hfp=is_call):
                return
        elif is_call:
            self.airpods.connect_hfp(self.host_id)
        elif st.a2dp_state == 0:
            self.airpods.connect_a2dp(self.host_id, delay_ms=150)

        if st.aacp_connected:
            self.transport.send(self.host_id, "airpods", aacp.build_ownership(True))
        else:
            st.owns_connection = True
        self.airpods.set_host_stream(self.host_id, streaming_media=self.playing, in_call=is_call)

    def _broadcast_media_info(self, streaming: bool, category: int) -> None:
        st = self.airpods.hosts[self.host_id]
        if not st.aacp_connected:
            return
        for peer in sorted(self.peer_macs):
            self.transport.send(
                self.host_id,
                "airpods",
                aacp.build_media_information(
                    self.mac,
                    peer,
                    streaming=streaming,
                    playing_app=self.playing_app if streaming else "NA",
                    bt_name="iPhone",
                    category=category,
                ),
            )

    def _on_aacp_frame(self, _src: str, raw: bytes) -> None:
        pkt = aacp.decode_packet(raw)
        if not pkt.valid:
            return
        op = pkt.opcode

        if op == aacp.Opcode.CONNECTED_DEVICES:
            self.peer_macs = {d["mac"] for d in pkt.parsed["devices"] if d["mac"].upper() != self.mac.upper()}
            return

        if op == aacp.Opcode.CONTROL_COMMAND and pkt.parsed.get("control_id") == aacp.ControlId.OWNS_CONNECTION:
            self.owns = bool(pkt.parsed.get("owns", False))
            if not self.owns and self.playing and not self.in_call and not self.is_livestream:
                self.playing = False
                self.paused_by_handoff = True
                self.airpods.set_host_stream(self.host_id, streaming_media=False)
                self._log("auto_paused_on_ownership_loss", "")
            return

        if op == aacp.Opcode.SMART_ROUTING_RECV:
            fields = pkt.parsed["fields"]
            sender_mac = pkt.parsed["peer_mac"]
            self.peer_macs.add(sender_mac)

            if fields.get("SmartRoutingKeyShowNearbyUI") is True:
                self.banner_visible = True

            if fields.get("audioRoutingSetOwnershipToFalse") is True:
                if self.in_call:
                    self._log("ignore_hijack_in_call", f"from={sender_mac}")
                    return
                reason = str(fields.get("reason", ""))
                local_score = int(fields.get("localscore", 0))
                if self.is_livestream and self.playing:
                    # Model observed Bilibili livestream reclaim (~1.5-2s later) unless ManualRoute & not fighting
                    self._log("livestream_hit", f"reason={reason} localscore={local_score} reclaims={self.reclaim_count}")
                    if self.reclaim_count < self.config.max_livestream_reclaims:
                        self.reclaim_count += 1
                        self.clock.cancel(self._reclaim_timer)
                        self._reclaim_timer = self.clock.schedule_in(
                            self.config.livestream_reclaim_delay_ms,
                            lambda peer=sender_mac: self._livestream_reelect(peer),
                            label="iphone-livestream-reelect",
                        )
                    return

                # Normal media yields cleanly and pauses (does NOT auto-resume later)
                if self.playing:
                    self.playing = False
                    self.paused_by_handoff = True
                    self.airpods.set_host_stream(self.host_id, streaming_media=False)
                    self._broadcast_media_info(False, aacp.AudioCategory.MEDIA)
                self.owns = False
                self.transport.send(self.host_id, "airpods", aacp.build_ownership(False))
                self._log("yielded_to_peer", f"from={sender_mac} reason={reason}")
                return

            # Observe peer idle media info (for H8: real iOS does NOT auto-resume by default)
            if fields.get("hostStreamingState") == "NO" and self.paused_by_handoff and self.config.auto_resume_after_peer_idle:
                self.start_media(self.playing_app or "com.apple.Music", livestream=False)

    def _livestream_reelect(self, peer_mac: str) -> None:
        self._reclaim_timer = None
        if not self.playing or not self.is_livestream:
            return
        self._log("livestream_reelect_reclaim", f"peer={peer_mac} attempt={self.reclaim_count}")
        self.transport.send(self.host_id, "airpods", aacp.build_ownership(True))
        self.transport.send(
            self.host_id,
            "airpods",
            aacp.build_hijack_request(peer_mac, reason="Hijackv2", local_score=301, audio_routing_score=301, remote_score=301),
        )
        self.airpods.set_host_stream(self.host_id, streaming_media=True)
