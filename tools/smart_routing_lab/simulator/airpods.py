"""Virtual AirPods Pro 3 firmware state machine for offline protocol simulation.

IMPORTANT: This model encodes documented behavior from public reverse engineering,
open-source implementations, and LinkPods real-device logs. Its responses are
SIMULATED and must never be cited as proof of real Apple firmware compatibility.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from ..protocol import aacp
from ..transport.channel import VirtualTransport
from ..transport.clock import TimerHandle, VirtualClock
from .models import AIRPODS_MAC, APPLE_VENDOR_ID, AirPodsFirmwareConfig


@dataclass
class HostLinkState:
    host_id: str
    mac: str
    vendor_id: int
    acl_connected: bool = False
    a2dp_state: int = 0  # 0=DISCONNECTED, 1=CONNECTING, 2=CONNECTED
    hfp_state: int = 0   # 0=DISCONNECTED, 1=CONNECTING, 2=CONNECTED
    aacp_connected: bool = False
    handshake_done: bool = False
    feature_flags_mask: int = 0
    notifications_subscribed: bool = False
    owns_connection: bool = False
    streaming_media: bool = False
    in_call: bool = False
    passive_reconnect_timer: TimerHandle | None = None
    hfp_attach_timer: TimerHandle | None = None

    @property
    def is_apple_vid(self) -> bool:
        return self.vendor_id == APPLE_VENDOR_ID

    @property
    def routing_initialized(self) -> bool:
        return self.aacp_connected and self.handshake_done and self.notifications_subscribed


class VirtualAirPods:
    """Simulates AirPods Pro 3 dual-ACL, A2DP/HFP, and AACP PSM 0x1001 firmware."""

    def __init__(
        self,
        clock: VirtualClock,
        transport: VirtualTransport,
        config: AirPodsFirmwareConfig | None = None,
        mac: str = AIRPODS_MAC,
        on_profile_event: Callable[[str, str, int], None] | None = None,
        on_event: Callable[[int, str, str], None] | None = None,
    ) -> None:
        self.clock = clock
        self.transport = transport
        self.config = config or AirPodsFirmwareConfig()
        self.mac = mac
        self.on_profile_event = on_profile_event
        self.on_event = on_event

        self.hosts: dict[str, HostLinkState] = {}
        self.mac_to_host: dict[str, str] = {}
        self.audio_source_mac: str = "00:00:00:00:00:00"
        self.audio_source_type: int = aacp.AudioSourceType.NONE
        self.ear_primary: int = aacp.EarState.IN_EAR
        self.ear_secondary: int = aacp.EarState.IN_EAR
        self.priority_list: list[str] = []
        self.listening_mode: int = 2  # ANC

        self.transport.register("airpods", self._on_aacp_frame)

    def _log(self, kind: str, detail: str) -> None:
        if self.on_event:
            self.on_event(self.clock.now_ms, f"airpods.{kind}", detail)

    def register_host(self, host_id: str, mac: str, vendor_id: int) -> HostLinkState:
        st = HostLinkState(host_id=host_id, mac=mac, vendor_id=vendor_id)
        self.hosts[host_id] = st
        self.mac_to_host[mac.upper()] = host_id
        return st

    def connected_acl_hosts(self) -> list[HostLinkState]:
        return [h for h in self.hosts.values() if h.acl_connected]

    def can_coexist(self, incoming: HostLinkState) -> bool:
        others = [h for h in self.hosts.values() if h.acl_connected and h.host_id != incoming.host_id]
        if not others:
            return True
        if len(others) >= self.config.max_concurrent_hosts:
            return False
        if not self.config.require_apple_vid_for_multipoint:
            return True
        # Under strict Apple VID gating, multipoint requires all concurrent hosts to advertise 0x004C
        return incoming.is_apple_vid and all(h.is_apple_vid for h in others)

    def connect_acl(self, host_id: str, *, with_a2dp: bool = True, with_hfp: bool = False) -> bool:
        st = self.hosts[host_id]
        if not st.acl_connected:
            # Enforce multipoint gating: if coexistence disallowed, evict lowest-priority non-call host
            if not self.can_coexist(st):
                for other in list(self.connected_acl_hosts()):
                    if other.host_id == host_id:
                        continue
                    # Do not evict an active call if incoming is not a call
                    if other.in_call and not st.in_call:
                        self._log("acl_rejected", f"host={host_id} blocked by active call on {other.host_id}")
                        return False
                    self._log("acl_evict", f"evicted={other.host_id} reason=multipoint_vid_gate incoming={host_id}")
                    self.disconnect_acl(other.host_id)
            st.acl_connected = True
            self._log("acl_connected", f"host={host_id} vid=0x{st.vendor_id:04X}")

        if with_a2dp:
            self.connect_a2dp(host_id)
        if with_hfp:
            self.connect_hfp(host_id)
        self._broadcast_connected_devices()
        return True

    def disconnect_acl(self, host_id: str) -> None:
        st = self.hosts[host_id]
        if not st.acl_connected:
            return
        self.disconnect_aacp(host_id)
        self.disconnect_a2dp(host_id, schedule_passive=False)
        self.disconnect_hfp(host_id)
        st.acl_connected = False
        st.owns_connection = False
        st.streaming_media = False
        st.in_call = False
        self._log("acl_disconnected", f"host={host_id}")
        self._recompute_audio_source()
        self._broadcast_connected_devices()

    def connect_a2dp(self, host_id: str, *, delay_ms: int | None = None) -> bool:
        st = self.hosts[host_id]
        if st.a2dp_state == 2:
            return True
        if not st.acl_connected:
            if not self.connect_acl(host_id, with_a2dp=False, with_hfp=False):
                return False
            actual_delay = self.config.cold_acl_latency_ms + self.config.a2dp_connect_latency_ms if delay_ms is None else delay_ms
        else:
            actual_delay = self.config.a2dp_connect_latency_ms if delay_ms is None else delay_ms

        self.clock.cancel(st.passive_reconnect_timer)
        st.passive_reconnect_timer = None
        st.a2dp_state = 1
        self._notify_profile(host_id, "a2dp", 1)

        def _finish() -> None:
            if not st.acl_connected or st.a2dp_state != 1:
                return
            st.a2dp_state = 2
            self._log("a2dp_connected", f"host={host_id}")
            self._notify_profile(host_id, "a2dp", 2)
            # Model One UI / Android system auto-attaching HFP after A2DP connect
            if host_id == "android" and self.config.hfp_auto_attach_ms > 0 and st.hfp_state == 0:
                self.clock.cancel(st.hfp_attach_timer)
                st.hfp_attach_timer = self.clock.schedule_in(
                    self.config.hfp_auto_attach_ms,
                    lambda: self.connect_hfp(host_id),
                    label=f"hfp-auto-attach:{host_id}",
                )
            self._recompute_audio_source()

        if actual_delay <= 0:
            _finish()
        else:
            self.clock.schedule_in(actual_delay, _finish, label=f"a2dp-connect:{host_id}")
        return True

    def disconnect_a2dp(self, host_id: str, *, schedule_passive: bool = True) -> None:
        st = self.hosts[host_id]
        self.clock.cancel(st.hfp_attach_timer)
        st.hfp_attach_timer = None
        if st.a2dp_state == 0:
            return
        st.a2dp_state = 0
        st.streaming_media = False
        self._log("a2dp_disconnected", f"host={host_id}")
        self._notify_profile(host_id, "a2dp", 0)
        # If no profiles and no AACP remain, drop ACL cleanly so another device can claim
        if st.hfp_state == 0 and not st.aacp_connected and st.acl_connected:
            st.acl_connected = False
            st.owns_connection = False
            self._log("acl_idle_drop", f"host={host_id}")
        elif schedule_passive and st.aacp_connected and self.config.passive_a2dp_reconnect_ms:
            # Model Issue #921 / ADR-0002 40s earbud-initiated passive A2DP reconnect
            self.clock.cancel(st.passive_reconnect_timer)
            st.passive_reconnect_timer = self.clock.schedule_in(
                self.config.passive_a2dp_reconnect_ms,
                lambda: self._trigger_passive_a2dp_reconnect(host_id),
                label=f"passive-a2dp:{host_id}",
            )
        self._recompute_audio_source()

    def _trigger_passive_a2dp_reconnect(self, host_id: str) -> None:
        st = self.hosts[host_id]
        st.passive_reconnect_timer = None
        if st.acl_connected and st.aacp_connected and st.a2dp_state == 0:
            self._log("passive_a2dp_reconnect", f"host={host_id}")
            self.connect_a2dp(host_id, delay_ms=120)

    def connect_hfp(self, host_id: str) -> None:
        st = self.hosts[host_id]
        if not st.acl_connected or st.hfp_state == 2:
            return
        st.hfp_state = 2
        self._log("hfp_connected", f"host={host_id}")
        self._notify_profile(host_id, "hfp", 2)

    def disconnect_hfp(self, host_id: str) -> None:
        st = self.hosts[host_id]
        self.clock.cancel(st.hfp_attach_timer)
        st.hfp_attach_timer = None
        if st.hfp_state == 0:
            return
        st.hfp_state = 0
        st.in_call = False
        self._log("hfp_disconnected", f"host={host_id}")
        self._notify_profile(host_id, "hfp", 0)
        if st.a2dp_state == 0 and not st.aacp_connected and st.acl_connected:
            st.acl_connected = False
            st.owns_connection = False
            self._log("acl_idle_drop_after_hfp", f"host={host_id}")
        self._recompute_audio_source()

    def connect_aacp(self, host_id: str, *, stack_patched: bool = True) -> bool:
        st = self.hosts[host_id]
        if not stack_patched:
            self._log("aacp_l2cap_blocked", f"host={host_id} reason=EPROTONOSUPPORT_FCR")
            return False
        if not st.acl_connected:
            if not self.connect_acl(host_id, with_a2dp=False, with_hfp=False):
                return False
        st.aacp_connected = True
        st.handshake_done = False
        st.notifications_subscribed = False
        self.transport.set_link(host_id, "airpods", True)
        self._log("aacp_connected", f"host={host_id}")
        return True

    def disconnect_aacp(self, host_id: str) -> None:
        st = self.hosts[host_id]
        self.clock.cancel(st.passive_reconnect_timer)
        st.passive_reconnect_timer = None
        if not st.aacp_connected:
            return
        st.aacp_connected = False
        st.handshake_done = False
        st.notifications_subscribed = False
        self.transport.set_link(host_id, "airpods", False)
        self._log("aacp_disconnected", f"host={host_id}")

    def set_host_stream(self, host_id: str, *, streaming_media: bool | None = None, in_call: bool | None = None) -> None:
        st = self.hosts[host_id]
        if streaming_media is not None:
            st.streaming_media = streaming_media
        if in_call is not None:
            st.in_call = in_call
            if in_call and st.acl_connected and st.hfp_state != 2:
                self.connect_hfp(host_id)
        # H5 model: autonomous earbud-side switch when dual A2DP is already connected without AACP
        if (
            self.config.allow_autonomous_dual_a2dp_switch
            and streaming_media is True
            and st.a2dp_state == 2
            and not st.aacp_connected
        ):
            for other in self.hosts.values():
                if other.host_id != host_id and not other.in_call:
                    other.owns_connection = False
            st.owns_connection = True
        self._recompute_audio_source()

    def set_ear_state(self, primary: int, secondary: int) -> None:
        self.ear_primary = primary
        self.ear_secondary = secondary
        pkt = aacp.build_ear_detection(primary, secondary)
        for st in self.hosts.values():
            if st.routing_initialized:
                self.transport.send("airpods", st.host_id, pkt)
        self._log("ear_state", f"primary={primary} secondary={secondary}")

    def _notify_profile(self, host_id: str, profile: str, state: int) -> None:
        if self.on_profile_event:
            self.on_profile_event(host_id, profile, state)

    def _can_relay_between(self, sender: HostLinkState, target: HostLinkState) -> bool:
        if not sender.aacp_connected or not target.aacp_connected:
            return False
        if self.config.require_full_init_for_routing and not (sender.routing_initialized and target.routing_initialized):
            return False
        if self.config.require_apple_vid_for_aacp_relay and not (sender.is_apple_vid and target.is_apple_vid):
            return False
        return True

    def _on_aacp_frame(self, sender_id: str, raw: bytes) -> None:
        st = self.hosts.get(sender_id)
        if st is None or not st.aacp_connected:
            return
        pkt = aacp.decode_packet(raw)
        if not pkt.valid:
            self._log("aacp_malformed", f"from={sender_id} err={pkt.error}")
            return

        if pkt.packet_type == 0:  # HANDSHAKE_REQUEST
            first = not st.handshake_done
            st.handshake_done = True
            self.transport.send("airpods", sender_id, aacp.build_handshake_response(), bypass_faults=True)
            if first:
                self._log("handshake_ack", f"host={sender_id}")
                self.transport.send("airpods", sender_id, aacp.build_information("AirPods Pro", self.config.model_number))
            return

        op = pkt.opcode
        if op == aacp.Opcode.SET_FEATURE_FLAGS:
            st.feature_flags_mask = int(pkt.parsed.get("mask", 0))
            return

        if op == aacp.Opcode.REQUEST_NOTIFICATIONS:
            st.notifications_subscribed = True
            # Report current snapshots immediately on subscription
            self.transport.send("airpods", sender_id, aacp.build_control_command(aacp.ControlId.LISTENING_MODE, self.listening_mode))
            self.transport.send("airpods", sender_id, aacp.build_ear_detection(self.ear_primary, self.ear_secondary))
            self._send_connected_devices_to(st)
            self._send_audio_source_to(st)
            if self.config.send_0x4f_query_on_apple_vid and st.is_apple_vid:
                self.transport.send("airpods", sender_id, aacp.build_data_packet(aacp.Opcode.ATTRIBUTE_QUERY, b"\x00\x01"))
            return

        if op == aacp.Opcode.CONTROL_COMMAND:
            cid = pkt.parsed["control_id"]
            val = pkt.parsed["value"]
            if cid == aacp.ControlId.OWNS_CONNECTION:
                want_own = val == 1
                self._handle_ownership_write(st, want_own)
            elif cid == aacp.ControlId.LISTENING_MODE:
                self.listening_mode = val
                self.transport.send("airpods", sender_id, aacp.build_control_command(cid, val))
            return

        if op == aacp.Opcode.SMART_ROUTING_SEND:
            target_mac = pkt.parsed["peer_mac"]
            target_id = self.mac_to_host.get(target_mac.upper())
            if target_id is None:
                self._log("relay_drop_unknown", f"from={sender_id} target={target_mac}")
                return
            target = self.hosts[target_id]
            if not self._can_relay_between(st, target):
                self._log("relay_blocked", f"from={sender_id} to={target_id} vid_gate={self.config.require_apple_vid_for_aacp_relay}")
                return
            relayed = aacp.relay_smart_routing(pkt.raw, st.mac)
            self.transport.send("airpods", target_id, relayed)
            self._log("relay_ok", f"from={sender_id} to={target_id} keys={sorted(pkt.parsed['fields'].keys())}")
            return

        if op == aacp.Opcode.CONNECT_PRIORITY_LIST:
            self.priority_list = list(pkt.parsed["macs"])
            self._log("priority_list", f"from={sender_id} order={self.priority_list}")

    def _handle_ownership_write(self, writer: HostLinkState, want_own: bool) -> None:
        if want_own:
            # Call protection: cannot steal ownership from another host with active HFP call
            for other in self.hosts.values():
                if other.host_id != writer.host_id and other.in_call and other.acl_connected:
                    self._log("ownership_denied_call", f"writer={writer.host_id} call_on={other.host_id}")
                    if writer.routing_initialized:
                        self.transport.send("airpods", writer.host_id, aacp.build_ownership(False))
                    return
            for other in self.hosts.values():
                if other.host_id != writer.host_id and other.owns_connection:
                    other.owns_connection = False
                    if other.routing_initialized:
                        self.transport.send("airpods", other.host_id, aacp.build_ownership(False))
            writer.owns_connection = True
            if writer.routing_initialized:
                self.transport.send("airpods", writer.host_id, aacp.build_ownership(True))
            self._log("ownership_granted", f"owner={writer.host_id}")
        else:
            writer.owns_connection = False
            if writer.routing_initialized:
                self.transport.send("airpods", writer.host_id, aacp.build_ownership(False))
            self._log("ownership_released", f"host={writer.host_id}")
        self._recompute_audio_source()

    def _broadcast_connected_devices(self) -> None:
        for st in self.hosts.values():
            if st.routing_initialized:
                self._send_connected_devices_to(st)

    def _send_connected_devices_to(self, recipient: HostLinkState) -> None:
        entries = [
            aacp.ConnectedDeviceEntry(
                mac=h.mac,
                flag_a=0x01 if h.owns_connection else 0x00,
                flag_b=0x01 if h.a2dp_state == 2 else 0x00,
            )
            for h in self.hosts.values()
            if h.acl_connected
        ]
        if self.config.require_apple_vid_for_aacp_relay and not recipient.is_apple_vid:
            return
        self.transport.send("airpods", recipient.host_id, aacp.build_connected_devices(entries))

    def _recompute_audio_source(self) -> None:
        # Priority 1: Active call (HFP connected + in_call)
        chosen_mac = "00:00:00:00:00:00"
        chosen_type = int(aacp.AudioSourceType.NONE)

        call_hosts = [h for h in self.hosts.values() if h.acl_connected and h.in_call and h.hfp_state == 2]
        if call_hosts:
            chosen_mac = call_hosts[0].mac
            chosen_type = int(aacp.AudioSourceType.CALL)
        else:
            # Priority 2: Owner with connected A2DP and active media
            owned_streaming = [
                h for h in self.hosts.values()
                if h.acl_connected and h.a2dp_state == 2 and h.owns_connection and h.streaming_media
            ]
            if owned_streaming:
                chosen_mac = owned_streaming[0].mac
                chosen_type = int(aacp.AudioSourceType.MEDIA)
            else:
                # Priority 3: Any single connected A2DP streaming host (handles rootless fallback or H5)
                streaming = [
                    h for h in self.hosts.values()
                    if h.acl_connected and h.a2dp_state == 2 and h.streaming_media
                ]
                if len(streaming) == 1:
                    chosen_mac = streaming[0].mac
                    chosen_type = int(aacp.AudioSourceType.MEDIA)
                elif len(streaming) > 1:
                    # Prefer explicit owner, else highest priority_list entry, else first
                    ordered = sorted(
                        streaming,
                        key=lambda h: (
                            0 if h.owns_connection else 1,
                            self.priority_list.index(h.mac) if h.mac in self.priority_list else 99,
                        ),
                    )
                    chosen_mac = ordered[0].mac
                    chosen_type = int(aacp.AudioSourceType.MEDIA)

        if chosen_mac != self.audio_source_mac or chosen_type != self.audio_source_type:
            self.audio_source_mac = chosen_mac
            self.audio_source_type = chosen_type
            self._log("audio_source", f"mac={chosen_mac} type={chosen_type}")
            for st in self.hosts.values():
                if st.routing_initialized:
                    self._send_audio_source_to(st)

    def _send_audio_source_to(self, recipient: HostLinkState) -> None:
        if self.config.require_apple_vid_for_aacp_relay and not recipient.is_apple_vid:
            return
        self.transport.send("airpods", recipient.host_id, aacp.build_audio_source(self.audio_source_mac, self.audio_source_type))

    def active_audible_host(self) -> str | None:
        """Ground-truth simulated audible host (None if silent or earbuds in case)."""
        if self.ear_primary == aacp.EarState.IN_CASE and self.ear_secondary == aacp.EarState.IN_CASE:
            return None
        if self.audio_source_type == aacp.AudioSourceType.NONE:
            return None
        return self.mac_to_host.get(self.audio_source_mac.upper())
