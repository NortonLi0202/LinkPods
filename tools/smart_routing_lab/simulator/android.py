"""Virtual Android LinkPods host (reuses real LinkPods Java policies or verified fast mirror).

Mirrors HandoffService + RoutingPolicy + PeerRoutingPolicy + AudioLinkPolicy +
RootlessPolicy + EarDetectionPolicy faithfully, supporting Native, Hybrid, and
Fallback handoff strategies plus CONTROL_ONLY isolation and keep_local.
"""
from __future__ import annotations

from typing import Callable

from ..protocol import aacp
from ..protocol.java_bridge import LinkPodsJavaBridge
from ..transport.channel import VirtualTransport
from ..transport.clock import TimerHandle, VirtualClock
from .airpods import VirtualAirPods
from .models import AndroidHostConfig, HijackScoreProfile, RoutingStrategy, SessionMode


class _FastPolicies:
    """Pure-Python 1:1 mirror of LinkPods Java policy classes for 10,000-round Monte Carlo speed."""

    def __init__(self) -> None:
        self.reset_all()

    def reset_all(self) -> None:
        # RoutingPolicy
        self.playing: dict[str, bool] = {}
        self.pending: set[str] = set()
        # PeerRoutingPolicy
        self.peer_playing: bool | None = None
        self.peer_call_active: bool = False
        # AudioLinkPolicy
        self.audio_intent: str = "OBSERVING"  # OBSERVING | LOCAL | YIELDED
        # RootlessPolicy
        self.rl_until: int = 0
        self.rl_blocked_until: int = 0
        self.rl_acquired: bool = False
        # EarDetectionPolicy
        self.ear_initialized: bool = False
        self.ear_wearing: bool = False
        self.ear_paused_by_self: bool = False
        self.ear_paused_at: int = 0

    def routing_on_playback(self, player: str, state: int, allow_take: bool = True) -> str:
        if state in (0, 4, 5, 6, 8):
            return "NONE"
        active = state == 3
        prev = bool(self.playing.get(player, False))
        self.playing[player] = active
        if not active:
            self.pending.discard(player)
        if active and not prev and allow_take:
            self.pending.add(player)
        if not active or prev:
            return "NONE"
        return "TAKE" if allow_take else "PAUSE"

    def routing_has_playback(self) -> bool:
        return any(self.playing.values())

    def routing_is_pending(self) -> bool:
        return bool(self.pending)

    def routing_clear_pending(self) -> None:
        self.pending.clear()

    def routing_eval_take(self, ready: bool, has_peer: bool, target_confirmed: bool) -> str:
        if not self.pending or not ready or not has_peer:
            return "WAIT"
        self.pending.clear()
        return "TAKE" if target_confirmed else "SKIP"

    def routing_on_remote(self) -> str:
        self.pending.clear()
        return "RELEASE"

    def routing_needs_claim(self, owned: bool, local_media: bool) -> bool:
        return (not owned) or (not local_media)

    def peer_reset(self) -> None:
        self.peer_playing = None
        self.peer_call_active = False

    def peer_receive(self, fields: dict, local_active: bool) -> bool:
        state = fields.get("hostStreamingState")
        score = fields.get("otherDeviceAudioCategory")
        if isinstance(state, str) and isinstance(score, (int, float)) and not isinstance(score, bool):
            cat = int(score)
            if cat <= 100:
                return False
            if state == "NO":
                self.peer_playing = False
                self.peer_call_active = False
                return False
            if state != "YES":
                return False
            is_call = cat >= 501
            rising = self.peer_playing is False
            call_rising = self.peer_playing is True and is_call and not self.peer_call_active
            self.peer_playing = True
            self.peer_call_active = is_call
            return local_active and (rising or call_rising)
        if fields.get("audioRoutingSetOwnershipToFalse") is True:
            reason = fields.get("reason")
            return local_active and reason in ("ReverseBannerTapped", "ManualRoute")
        return False

    def audio_is_wanted(self) -> bool:
        return self.audio_intent == "LOCAL"

    def audio_is_yielded(self) -> bool:
        return self.audio_intent == "YIELDED"

    def audio_want(self, active: bool, state: int) -> str:
        self.audio_intent = "LOCAL" if active else "YIELDED"
        return self.audio_update(state)

    def audio_update(self, state: int) -> str:
        if self.audio_intent == "LOCAL" and state == 0:
            return "CONNECT"
        if self.audio_intent == "YIELDED" and state in (1, 2):
            return "DISCONNECT"
        return "NONE"

    def audio_reset(self) -> None:
        self.audio_intent = "OBSERVING"

    def rootless_request(self, now: int, disconnected: bool, safe: bool) -> bool:
        if (not safe) or (not disconnected) or self.rl_acquired or now < self.rl_blocked_until or now < self.rl_until:
            return False
        self.rl_until = now + 6000
        self.rl_blocked_until = now + 2000
        return True

    def rootless_rejected(self) -> None:
        self.rl_until = 0

    def rootless_profile(self, now: int, connected: bool) -> None:
        if not connected:
            self.rl_until = 0
            self.rl_acquired = False
            self.rl_blocked_until = now + 2000
        elif self.rl_until != 0:
            self.rl_acquired = now < self.rl_until
            self.rl_until = 0

    def rootless_release(self, now: int, idle: bool, safe: bool) -> bool:
        if (not self.rl_acquired) or (not idle) or (not safe):
            return False
        self.rl_acquired = False
        self.rl_blocked_until = now + 2000
        return True

    def rootless_reset(self) -> None:
        self.rl_until = 0
        self.rl_acquired = False

    def ear_report(self, primary: int, secondary: int, enabled: bool, playing: bool, allow_media: bool, now: int) -> str:
        if primary == 2 or secondary == 2:
            wearing = (primary == 0 or secondary == 0)
        else:
            wearing = (primary == 0 and secondary == 0)
        if not self.ear_initialized:
            self.ear_initialized = True
            self.ear_wearing = wearing
            return "NONE"
        if self.ear_wearing == wearing:
            return "NONE"
        self.ear_wearing = wearing
        if not wearing:
            self.ear_paused_at = now
            if enabled and allow_media and playing:
                self.ear_paused_by_self = True
                return "PAUSE"
            self.ear_paused_by_self = False
            return "NONE"
        should_resume = (
            enabled and allow_media and self.ear_paused_by_self
            and (not playing) and now >= self.ear_paused_at and (now - self.ear_paused_at) <= 60000
        )
        self.ear_paused_by_self = False
        return "RESUME" if should_resume else "NONE"


class VirtualAndroid:
    """Simulates Android running LinkPods HandoffService."""

    def __init__(
        self,
        clock: VirtualClock,
        transport: VirtualTransport,
        airpods: VirtualAirPods,
        config: AndroidHostConfig | None = None,
        java_bridge: LinkPodsJavaBridge | None = None,
        session_id: str = "s1",
        on_event: Callable[[int, str, str], None] | None = None,
    ) -> None:
        self.clock = clock
        self.transport = transport
        self.airpods = airpods
        self.config = config or AndroidHostConfig()
        self.bridge = java_bridge if self.config.use_java_bridge else None
        self.sid = session_id
        self.on_event = on_event

        self.host_id = "android"
        self.mac = self.config.mac
        self.self_mac = self.mac if self.config.local_mac_known else ""
        self.mode = self.config.session_mode
        self.keep_local = self.config.keep_local

        self._fast = _FastPolicies()
        if self.bridge is not None:
            self.bridge.reset_session(self.sid)

        # Runtime state mirroring HandoffService
        self.aacp_ready: bool = False
        self.a2dp_state: int = 0
        self.hfp_state: int = 0
        self.in_call: bool = False
        self.is_music_active: bool = False  # Real PCM audio check (filters silent ghost sessions)
        self.target_output_confirmed: bool = True
        self.owns: bool | None = None
        self.peer_mac: str = self.config.explicit_peer_mac
        self.peers: set[str] = set([self.peer_mac] if self.peer_mac else [])
        self.connected_hosts: list[str] | None = None
        self.source_mac: str | None = None
        self.source_type: int = 0
        self.last_active_source_mac: str | None = None
        self.last_media_state: bool | None = None

        self.ownership_lost_during_grace: bool = False
        self.takeover_retry_used: bool = False
        self.local_retry_used: bool = False
        self.yield_cooldown_until: int = 0
        self.yielded_players: set[str] = set()
        self.active_players: dict[str, bool] = {}  # player -> playing
        self.player_real_audio: dict[str, bool] = {}  # player -> emitting non-silent PCM
        self.ear_paused_players: set[str] = set()

        # Timers
        self._grace_timer: TimerHandle | None = None
        self._remote_release_timer: TimerHandle | None = None
        self._fallback_debounce_timer: TimerHandle | None = None
        self._idle_release_timer: TimerHandle | None = None
        self._reconnect_timer: TimerHandle | None = None
        self._init_timers: list[TimerHandle] = []

        # Counters for analysis
        self.take_count: int = 0
        self.release_count: int = 0
        self.a2dp_connect_calls: int = 0
        self.a2dp_disconnect_calls: int = 0
        self.hfp_disconnect_calls: int = 0
        self.passive_reconnect_blocked: int = 0
        self.malformed_packets_ignored: int = 0
        self.silent_sessions_skipped: int = 0

        self.airpods.register_host(self.host_id, self.mac, self.config.vendor_id)
        self.transport.register(self.host_id, self._on_aacp_frame)

    def _log(self, kind: str, detail: str) -> None:
        if self.on_event:
            self.on_event(self.clock.now_ms, f"android.{kind}", detail)

    # --- Policy wrappers (route to real JavaBridge or verified fast mirror) ---
    def _routing_on_playback(self, player: str, state: int, allow_take: bool) -> str:
        if self.bridge is not None:
            res = self.bridge.routing_on_playback(self.sid, player, state, allow_take)
            self._fast.routing_on_playback(player, state, allow_take)  # keep mirror for quick queries
            return str(res["action"])
        return self._fast.routing_on_playback(player, state, allow_take)

    def _routing_eval_take(self, ready: bool, has_peer: bool, target_confirmed: bool) -> str:
        if self.bridge is not None:
            res = self.bridge.routing_eval_take(self.sid, ready, has_peer, target_confirmed)
            self._fast.routing_eval_take(ready, has_peer, target_confirmed)
            return str(res["decision"])
        return self._fast.routing_eval_take(ready, has_peer, target_confirmed)

    def _routing_on_remote(self) -> str:
        if self.bridge is not None:
            self._fast.routing_on_remote()
            return self.bridge.routing_on_remote(self.sid)
        return self._fast.routing_on_remote()

    def _routing_needs_claim(self, owned: bool, local_media: bool) -> bool:
        if self.bridge is not None:
            return self.bridge.routing_needs_claim(self.sid, owned, local_media)
        return self._fast.routing_needs_claim(owned, local_media)

    def _audio_want(self, active: bool, state: int) -> str:
        if self.bridge is not None:
            res = self.bridge.audio_want(self.sid, active, state)
            self._fast.audio_want(active, state)
            return str(res["action"])
        return self._fast.audio_want(active, state)

    def _audio_update(self, state: int) -> str:
        if self.bridge is not None:
            res = self.bridge.audio_update(self.sid, state)
            self._fast.audio_update(state)
            return str(res["action"])
        return self._fast.audio_update(state)

    def _audio_reset(self) -> None:
        self._fast.audio_reset()
        if self.bridge is not None:
            self.bridge.audio_reset(self.sid)

    def _rootless_request(self, now: int, disconnected: bool, safe: bool) -> bool:
        if self.bridge is not None:
            return self.bridge.rootless_request(self.sid, now, disconnected, safe)
        return self._fast.rootless_request(now, disconnected, safe)

    def _rootless_profile(self, now: int, connected: bool) -> None:
        self._fast.rootless_profile(now, connected)
        if self.bridge is not None:
            self.bridge.rootless_profile(self.sid, now, connected)

    def _rootless_release(self, now: int, idle: bool, safe: bool) -> bool:
        if self.bridge is not None:
            return self.bridge.rootless_release(self.sid, now, idle, safe)
        return self._fast.rootless_release(now, idle, safe)

    def _rootless_reset(self) -> None:
        self._fast.rootless_reset()
        if self.bridge is not None:
            self.bridge.rootless_reset(self.sid)

    # --- Lifecycle & external actions ---
    def start_aacp_session(self) -> bool:
        if self.config.strategy == RoutingStrategy.FALLBACK:
            return False
        ok = self.airpods.connect_aacp(self.host_id, stack_patched=self.config.aacp_stack_patched)
        if not ok:
            self._log("aacp_connect_failed", "stack_unpatched")
            return False
        for t in self._init_timers:
            self.clock.cancel(t)
        self._init_timers.clear()
        steps = self.bridge.init_steps() if self.bridge is not None else [
            (0, aacp.build_handshake()),
            (0, aacp.build_feature_flags(0xD7)),
            (0, aacp.build_request_notifications()),
            (200, aacp.build_handshake()),
            (400, aacp.build_feature_flags(0xD7)),
            (600, aacp.build_request_notifications()),
        ]
        for delay_ms, raw in steps:
            if delay_ms == 0:
                self.transport.send(self.host_id, "airpods", raw)
            else:
                self._init_timers.append(
                    self.clock.schedule_in(delay_ms, lambda p=raw: self.transport.send(self.host_id, "airpods", p))
                )
        return True

    def drop_aacp_channel(self, *, auto_reconnect_ms: int | None = 1200) -> None:
        """Simulate sudden L2CAP PSM 0x1001 disconnect."""
        self.airpods.disconnect_aacp(self.host_id)
        self.aacp_ready = False
        self.owns = None
        self.source_mac = None
        self.source_type = 0
        self.last_active_source_mac = None
        self._cancel_grace()
        self._log("aacp_ended", "")
        if auto_reconnect_ms is not None and self.config.strategy != RoutingStrategy.FALLBACK:
            self.clock.cancel(self._reconnect_timer)
            self._reconnect_timer = self.clock.schedule_in(
                auto_reconnect_ms, self.start_aacp_session, label="android-aacp-reconnect"
            )

    def restart_service(self) -> None:
        """Simulate Android killing and restarting HandoffService."""
        self._log("service_restart", "")
        for t in [self._grace_timer, self._remote_release_timer, self._fallback_debounce_timer,
                  self._idle_release_timer, self._reconnect_timer, *self._init_timers]:
            self.clock.cancel(t)
        self._init_timers.clear()
        self.aacp_ready = False
        self.owns = None
        self.last_media_state = None
        self.connected_hosts = None
        self.peers = set([self.config.explicit_peer_mac] if self.config.explicit_peer_mac else [])
        self._fast.reset_all()
        if self.bridge is not None:
            self.bridge.reset_session(self.sid)
        # Re-seed currently playing players passively (like PlaybackWatch)
        for p, playing in self.active_players.items():
            if playing:
                self._fast.playing[p] = True
                if self.bridge is not None:
                    self.bridge.routing_on_playback(self.sid, p, 3, False)
        if self.config.strategy != RoutingStrategy.FALLBACK:
            self.start_aacp_session()

    def set_mode(self, next_mode: SessionMode) -> None:
        if next_mode == self.mode:
            return
        self._log("mode_change", f"{self.mode.value}->{next_mode.value}")
        self.mode = next_mode
        if next_mode == SessionMode.CONTROL_ONLY:
            # Must NEVER pause media or disconnect A2DP on downgrade!
            self._fast.playing.clear()
            self._fast.pending.clear()
            self._fast.peer_reset()
            self._audio_reset()
            self._cancel_grace()
            self.clock.cancel(self._idle_release_timer)
            self.clock.cancel(self._fallback_debounce_timer)
            self.owns = None

    def on_profile_event(self, profile: str, state: int) -> None:
        if profile == "hfp":
            self.hfp_state = state
            return
        if profile != "a2dp":
            return
        self.a2dp_state = state
        if state in (0, 2):
            self._rootless_profile(self.clock.now_ms, state == 2)
            if state == 2 and self._has_active_media():
                self.airpods.set_host_stream(self.host_id, streaming_media=True)
        if self.mode != SessionMode.AUTO_HANDOFF:
            return
        action = self._audio_update(state)
        if action == "DISCONNECT" and self._fast.audio_is_yielded():
            self.passive_reconnect_blocked += 1
            self._log("block_yielded_a2dp_reconnect", f"state={state}")
            self._disconnect_a2dp()
        elif action == "CONNECT":
            self._connect_a2dp()
        if state == 0 and self._fast.audio_is_yielded():
            self._finish_pending_take("yielded-a2dp-disconnected")

    def on_player_state(self, player: str, state: int, *, real_audio: bool = True) -> None:
        """Simulate PlaybackWatch receiving MediaController playback state change (3=PLAYING, 2=PAUSED, 6=BUFFERING)."""
        if state == 3:
            self.active_players[player] = True
            self.player_real_audio[player] = real_audio
        elif state in (1, 2):
            self.active_players[player] = False
            self.player_real_audio[player] = False
        self.is_music_active = any(
            playing and self.player_real_audio.get(p, False) for p, playing in self.active_players.items()
        )
        self.airpods.set_host_stream(self.host_id, streaming_media=self.is_music_active and self.a2dp_state == 2)

        if self.mode != SessionMode.AUTO_HANDOFF:
            return

        if state == 3:
            self.clock.cancel(self._remote_release_timer)
            self.clock.cancel(self._idle_release_timer)
            self.ear_paused_players.clear()

        bounce = self.clock.now_ms < self.yield_cooldown_until and player in self.yielded_players
        action = self._routing_on_playback(player, state, not bounce)
        if action == "PAUSE":
            self.active_players[player] = False
            self._log("ignore_yield_cooldown_bounce", f"player={player}")
        elif action == "TAKE":
            self._try_fallback()
            self._finish_pending_take("player-play")
        self._sync_inactive_media_state()

    def start_call(self) -> None:
        self.in_call = True
        self.clock.cancel(self._idle_release_timer)
        self._log("call_start", "")
        if self.mode == SessionMode.AUTO_HANDOFF:
            if self.aacp_ready:
                self._take("call")
            else:
                self.airpods.connect_acl(self.host_id, with_a2dp=False, with_hfp=True)
            self.airpods.set_host_stream(self.host_id, in_call=True)

    def end_call(self) -> None:
        self.in_call = False
        self.airpods.set_host_stream(self.host_id, in_call=False)
        self.airpods.disconnect_hfp(self.host_id)
        self._log("call_end", "")
        self._sync_inactive_media_state()

    def manual_handoff(self) -> bool:
        if self.mode != SessionMode.AUTO_HANDOFF:
            return False
        if not self.aacp_ready:
            if not self._fallback_allowed() or self.a2dp_state != 0:
                return False
            self.clock.cancel(self._idle_release_timer)
            self.clock.cancel(self._fallback_debounce_timer)
            self.yield_cooldown_until = 0
            self.yielded_players.clear()
            self._rootless_reset()
            self._fast.routing_clear_pending()
            self._connect_a2dp()
            return True
        self.yield_cooldown_until = 0
        self.yielded_players.clear()
        self._take("manual")
        return True

    def manual_yield(self) -> bool:
        if self.mode != SessionMode.AUTO_HANDOFF or self.aacp_ready:
            return False
        if not self._fallback_allowed() or self.a2dp_state != 2:
            return False
        self.clock.cancel(self._idle_release_timer)
        self.clock.cancel(self._fallback_debounce_timer)
        self.yield_cooldown_until = self.clock.now_ms + self.config.yield_cooldown_ms
        self._pause_active_players()
        self._disconnect_a2dp()
        if self.config.dual_profile_hfp_release and not self.in_call:
            self._disconnect_hfp()
        self._rootless_profile(self.clock.now_ms, False)
        self._fast.routing_clear_pending()
        self.release_count += 1
        return True

    # --- Internal AACP / Routing state machine ---
    def _on_aacp_frame(self, _src: str, raw: bytes) -> None:
        norm = aacp.normalize_header(raw)
        pkt = aacp.decode_packet(norm)
        if not pkt.valid:
            self.malformed_packets_ignored += 1
            self._log("malformed_ignored", str(pkt.error))
            return

        if pkt.packet_type == 1:  # HANDSHAKE_RESPONSE
            if not self.aacp_ready:
                self.aacp_ready = True
                self._rootless_reset()
                self.clock.cancel(self._idle_release_timer)
                self.clock.cancel(self._fallback_debounce_timer)
                self._log("session_ready", "")
                self._finish_pending_take("pending-player-play")
                self._announce_peers()
            return

        op = pkt.opcode
        if op == aacp.Opcode.EAR_DETECTION:
            p, s = pkt.parsed["primary"], pkt.parsed["secondary"]
            allow = (
                self.mode == SessionMode.AUTO_HANDOFF
                and not self.in_call
                and not self._fast.audio_is_yielded()
                and self.target_output_confirmed
            )
            act = (
                self.bridge.ear_report(self.sid, p, s, self.config.ear_auto_pause, self._has_active_media(), allow, self.clock.now_ms)
                if self.bridge is not None
                else self._fast.ear_report(p, s, self.config.ear_auto_pause, self._has_active_media(), allow, self.clock.now_ms)
            )
            if act == "PAUSE":
                self.ear_paused_players = {k for k, v in self.active_players.items() if v}
                for k in self.ear_paused_players:
                    self.active_players[k] = False
                    self.player_real_audio[k] = False
                    self._routing_on_playback(k, 2, False)
                self.is_music_active = False
                self.airpods.set_host_stream(self.host_id, streaming_media=False)
                self._log("ear_pause", f"count={len(self.ear_paused_players)}")
            elif act == "RESUME" and self.ear_paused_players:
                for k in self.ear_paused_players:
                    self.active_players[k] = True
                    self.player_real_audio[k] = True
                    self._routing_on_playback(k, 3, False)
                self.is_music_active = True
                self.airpods.set_host_stream(self.host_id, streaming_media=self.a2dp_state == 2)
                self._log("ear_resume", f"count={len(self.ear_paused_players)}")
                self.ear_paused_players.clear()
            return

        if op == aacp.Opcode.CONTROL_COMMAND and pkt.parsed.get("control_id") == aacp.ControlId.OWNS_CONNECTION:
            ownership = bool(pkt.parsed["owns"])
            if self.mode == SessionMode.AUTO_HANDOFF and not self._fast.audio_is_yielded():
                prev = self.owns
                self.owns = ownership
                self._log("ownership", str(ownership))
                if ownership:
                    if not self._has_active_peer_source():
                        self.ownership_lost_during_grace = False
                elif not self._defer_takeover_loss("ownership-loss") and (prev is not False or self._fast.audio_is_wanted()):
                    self._release("ownership-loss", False)
            return

        if op == aacp.Opcode.SMART_ROUTING_RECV:
            sender = pkt.parsed["peer_mac"]
            if self.mode == SessionMode.AUTO_HANDOFF and sender.upper() == self.peer_mac.upper() and (
                self.connected_hosts is None or sender in self.connected_hosts
            ):
                local_active = (
                    not self._fast.audio_is_yielded()
                    and not self.in_call
                    and (
                        self.owns is True
                        or self._fast.audio_is_wanted()
                        or (self.source_type != 0 and self.self_mac.upper() == (self.source_mac or "").upper())
                    )
                )
                if self.bridge is not None:
                    res = self.bridge.peer_receive_wire(self.sid, norm, local_active)
                    self._fast.peer_receive(pkt.parsed["fields"], local_active)
                    should_yield = bool(res.get("yield", False))
                else:
                    should_yield = self._fast.peer_receive(pkt.parsed["fields"], local_active)
                if should_yield:
                    self._release("peer-play-call-or-manual", True)
            return

        if op == aacp.Opcode.CONNECTED_DEVICES:
            self.connected_hosts = [d["mac"] for d in pkt.parsed["devices"]]
            if self.peer_mac not in self.connected_hosts:
                chosen = self._choose_peer(self.connected_hosts)
                self._select_peer(chosen)
            if self.peer_mac in self.connected_hosts:
                if self.peer_mac not in self.peers:
                    self.peers.add(self.peer_mac)
                    self._announce_peers()
            return

        if op == aacp.Opcode.AUDIO_SOURCE:
            self.source_mac = pkt.parsed["mac"]
            self.source_type = int(pkt.parsed["source_type"])
            has_local = bool(self.self_mac)
            active_src = self.source_type != 0 and self.source_mac != "00:00:00:00:00:00"
            if not active_src:
                self.clock.cancel(self._remote_release_timer)
                return
            was_local = has_local and self.self_mac.upper() == (self.last_active_source_mac or "").upper()
            if has_local and self.self_mac.upper() == self.source_mac.upper():
                self.last_active_source_mac = self.source_mac
                self.takeover_retry_used = False
                if self.owns is not False:
                    self.ownership_lost_during_grace = False
                self.clock.cancel(self._remote_release_timer)
                return
            if not self._accept_peer_source(self.source_mac):
                self.clock.cancel(self._remote_release_timer)
                return
            if self.peer_mac.upper() != self.source_mac.upper():
                self._select_peer(self.source_mac)
            self.last_active_source_mac = self.source_mac
            discovered = self.source_mac not in self.peers
            self.peers.add(self.source_mac)
            if self.keep_local and self.mode == SessionMode.AUTO_HANDOFF and not self.in_call and not self._fast.audio_is_yielded():
                if self.config.protect_remote_call_in_keep_local and self.source_type == aacp.AudioSourceType.CALL:
                    self._log("keep_local_respect_remote_call", "")
                    return
                if discovered and self._fast.routing_is_pending():
                    self._finish_pending_take("audio-source-peer")
                elif not self.local_retry_used and self.aacp_ready and self._has_active_media() and self.target_output_confirmed:
                    self.local_retry_used = True
                    self._take("keep-local", reclaim=True)
                return
            if self.mode == SessionMode.AUTO_HANDOFF and (was_local or self.takeover_retry_used) and not self._fast.audio_is_yielded() and not self.in_call:
                if not self._defer_takeover_loss("audio-source-remote-takeover"):
                    self._release("audio-source-remote-takeover", False)
                return
            if discovered:
                self._finish_pending_take("audio-source-peer")
            if self.mode == SessionMode.AUTO_HANDOFF and not self._fast.audio_is_yielded() and not self.ownership_lost_during_grace and self._is_idle():
                self.clock.cancel(self._remote_release_timer)
                self._remote_release_timer = self.clock.schedule_in(
                    1500,
                    lambda: self._release("audio-source-remote", False) if self._is_idle() and self.a2dp_state == 2 else None,
                    label="remote-source-release",
                )

    def _choose_peer(self, candidates: list[str]) -> str:
        if self.config.explicit_peer_mac:
            return self.config.explicit_peer_mac
        if not self.self_mac:
            return ""
        remotes = [m for m in candidates if m.upper() not in (self.self_mac.upper(), self.airpods.mac.upper())]
        return remotes[0] if len(remotes) == 1 else ""

    def _accept_peer_source(self, src: str) -> bool:
        if self.connected_hosts is not None and src not in self.connected_hosts:
            return False
        if self.peer_mac.upper() == src.upper():
            return True
        if self.config.explicit_peer_mac:
            return False
        if self.connected_hosts is None and self.peer_mac:
            return False
        return bool(self._choose_peer([src]))

    def _select_peer(self, next_peer: str) -> None:
        if self.peer_mac == next_peer and not self.peers:
            return
        self.peer_mac = next_peer
        self.peers.clear()
        self._fast.peer_reset()
        if self.bridge is not None:
            self.bridge.peer_reset(self.sid)
        self.last_media_state = None

    def _announce_peers(self) -> None:
        if self.mode != SessionMode.AUTO_HANDOFF or not self.aacp_ready or not self.self_mac:
            return
        for peer in sorted(self.peers):
            pkt = (
                self.bridge.encode_announce(self.self_mac, peer)
                if self.bridge is not None
                else aacp.build_announce(self.self_mac, peer)
            )
            self.transport.send(self.host_id, "airpods", pkt)
        if self.peers:
            self.last_media_state = None
            self._send_media_info(self._has_active_stream())
            self._finish_pending_take("peer-ready-player-play")

    def _finish_pending_take(self, reason: str) -> None:
        if self.mode != SessionMode.AUTO_HANDOFF:
            return
        yielded = self._fast.audio_is_yielded()
        if yielded and self.a2dp_state != 0:
            return
        target_ok = self.target_output_confirmed or (yielded and self.a2dp_state == 0)
        dec = self._routing_eval_take(self.aacp_ready, bool(self.peers), target_ok)
        if dec == "TAKE":
            self._take(reason)

    def _take(self, reason: str, *, reclaim: bool = False) -> None:
        if self.mode != SessionMode.AUTO_HANDOFF:
            return
        self.take_count += 1
        manual = reason in ("manual", "keep-local-enable")
        was_yielded = self._fast.audio_is_yielded()
        if manual:
            self._fast.routing_clear_pending()
        if not reclaim and not self.in_call:
            self.local_retry_used = False
        if manual or was_yielded:
            self._cancel_grace()
        self.clock.cancel(self._remote_release_timer)
        self.yield_cooldown_until = 0
        self.yielded_players.clear()

        can_claim = manual or (not self.ownership_lost_during_grace and not self.takeover_retry_used)
        local_media = self.self_mac.upper() == (self.source_mac or "").upper() and self.source_type != 0
        claim = reclaim or (can_claim and self._routing_needs_claim(self.owns is True, local_media))

        link_action = self._audio_want(True, self.a2dp_state)
        if claim:
            if not self.keep_local and not manual and not reclaim and self._grace_timer is None:
                self._grace_timer = self.clock.schedule_in(
                    self.config.takeover_grace_ms, self._finish_takeover_grace, label="takeover-grace"
                )
            own_pkt = self.bridge.encode_ownership(True) if self.bridge is not None else aacp.build_ownership(True)
            self.transport.send(self.host_id, "airpods", own_pkt)
            self.last_media_state = None
        self._send_media_info(True)
        if claim:
            for peer in sorted(self.peers):
                self._send_hijack_sequence(peer, manual=manual)
            if self.config.score_profile == HijackScoreProfile.PRIORITY_0X14 and self.self_mac:
                ordered = [self.self_mac] + sorted(self.peers)
                self.transport.send(self.host_id, "airpods", aacp.build_connect_priority_list(ordered))
        if link_action == "CONNECT":
            self._connect_a2dp()
        if reason == "call" and self.hfp_state == 0:
            self.airpods.connect_hfp(self.host_id)
        if self.a2dp_state == 2 and self._has_active_media():
            self.airpods.set_host_stream(self.host_id, streaming_media=True)
        self._log("take", f"reason={reason} claim={claim} profile={self.config.score_profile.value}")

    def _send_hijack_sequence(self, peer: str, *, manual: bool) -> None:
        prof = self.config.score_profile
        hijack_reason = "ManualRoute" if manual else "Hijackv2"
        nearby_reason = "ManualRoute" if manual else "hijackv2"
        if prof in (HijackScoreProfile.LINKPODS_301, HijackScoreProfile.PRIORITY_0X14):
            ui_pkt = self.bridge.encode_hijack(peer, nearby_reason, True) if self.bridge is not None else aacp.build_hijack_request(peer, reason=nearby_reason, show_nearby_ui=True, local_score=301)
            hj_pkt = self.bridge.encode_hijack(peer, hijack_reason, False) if self.bridge is not None else aacp.build_hijack_request(peer, reason=hijack_reason, show_nearby_ui=False, local_score=301)
            self.transport.send(self.host_id, "airpods", ui_pkt)
            self.transport.send(self.host_id, "airpods", hj_pkt)
        elif prof == HijackScoreProfile.OSS_100:
            self.transport.send(self.host_id, "airpods", aacp.build_hijack_request(peer, reason=nearby_reason, show_nearby_ui=True, local_score=301))
            self.transport.send(self.host_id, "airpods", aacp.build_hijack_request(peer, reason=hijack_reason, show_nearby_ui=False, local_score=100))
        else:  # MINIMAL_NO_UI
            self.transport.send(self.host_id, "airpods", aacp.build_hijack_request(peer, reason=hijack_reason, show_nearby_ui=False, local_score=100))

    def _defer_takeover_loss(self, reason: str) -> bool:
        if self._grace_timer is None or self.takeover_retry_used:
            return False
        self.ownership_lost_during_grace = True
        self.clock.cancel(self._remote_release_timer)
        self._log("defer_loss", reason)
        return True

    def _finish_takeover_grace(self) -> None:
        self._grace_timer = None
        if not self.ownership_lost_during_grace:
            return
        self.ownership_lost_during_grace = False
        if self.mode != SessionMode.AUTO_HANDOFF or self._fast.audio_is_yielded():
            return
        if self._has_active_stream() and not self.takeover_retry_used:
            self.takeover_retry_used = True
            self._log("reclaim_after_grace", "")
            self._take("takeover-grace", reclaim=True)
        else:
            self._release("ownership-loss-after-grace", False)

    def _cancel_grace(self) -> None:
        self.clock.cancel(self._grace_timer)
        self._grace_timer = None
        self.ownership_lost_during_grace = False
        self.takeover_retry_used = False

    def _release(self, reason: str, acknowledge: bool) -> None:
        if self.mode != SessionMode.AUTO_HANDOFF or self._fast.audio_is_yielded() or self.in_call:
            return
        if self.keep_local:
            self._log("keep_local_blocked_release", reason)
            remote_call = (
                self.config.protect_remote_call_in_keep_local
                and (
                    (self.source_type == aacp.AudioSourceType.CALL and self._has_active_peer_source())
                    or self._fast.peer_call_active
                )
            )
            if (
                reason == "ownership-loss"
                and not remote_call
                and not self.local_retry_used
                and self.aacp_ready
                and self._has_active_media()
                and self.target_output_confirmed
            ):
                self.local_retry_used = True
                self._take("keep-local", reclaim=True)
            return
        self.release_count += 1
        self._cancel_grace()
        self.clock.cancel(self._remote_release_timer)
        self._routing_on_remote()
        self.owns = False
        action = self._audio_want(False, self.a2dp_state)
        self.yield_cooldown_until = self.clock.now_ms + self.config.yield_cooldown_ms
        self._log("release", reason)
        if acknowledge and self.aacp_ready:
            pkt = self.bridge.encode_ownership(False) if self.bridge is not None else aacp.build_ownership(False)
            self.transport.send(self.host_id, "airpods", pkt)
        self._send_media_info(False)
        self._pause_active_players()
        if action == "DISCONNECT":
            self._disconnect_a2dp()

    def _send_media_info(self, active: bool) -> None:
        if self.mode != SessionMode.AUTO_HANDOFF:
            return
        active = active and not self._fast.audio_is_yielded()
        if self.last_media_state == active:
            return
        if self.self_mac and self.peers and self.aacp_ready:
            self.last_media_state = active
            for peer in sorted(self.peers):
                pkt = (
                    self.bridge.encode_media(self.self_mac, peer, active)
                    if self.bridge is not None
                    else aacp.build_media_information(self.self_mac, peer, streaming=active)
                )
                self.transport.send(self.host_id, "airpods", pkt)

    # --- Rootless / Hybrid fallback ---
    def _fallback_allowed(self) -> bool:
        return (
            self.mode == SessionMode.AUTO_HANDOFF
            and not self.aacp_ready
            and not self._fast.audio_is_yielded()
            and not self.in_call
            and self.config.rootless_opt_in
            and self.config.strategy in (RoutingStrategy.FALLBACK, RoutingStrategy.HYBRID)
        )

    def _try_fallback(self) -> None:
        if not self._fallback_allowed() or not self._fast.routing_is_pending():
            return
        # HYBRID rule: if A2DP is already connected (dual-link coexistence), preserve existing link!
        if self.a2dp_state != 0:
            if self.config.strategy == RoutingStrategy.HYBRID:
                self._fast.routing_clear_pending()
                self.airpods.set_host_stream(self.host_id, streaming_media=self.is_music_active)
                self._log("hybrid_preserve_existing_a2dp", "")
            return
        self._fast.routing_clear_pending()
        self.clock.cancel(self._fallback_debounce_timer)
        self._fallback_debounce_timer = self.clock.schedule_in(
            self.config.play_debounce_ms, self._execute_fallback_connect, label="rootless-debounce"
        )

    def _execute_fallback_connect(self) -> None:
        self._fallback_debounce_timer = None
        if not self._fallback_allowed() or not self._has_active_media():
            return
        if not self.is_music_active:
            self.silent_sessions_skipped += 1
            self._log("rootless_skip_silent", "")
            return
        if self.a2dp_state != 0:
            return
        if not self._rootless_request(self.clock.now_ms, True, True):
            self._log("rootless_cooldown", "")
            return
        self._connect_a2dp()

    def _sync_inactive_media_state(self) -> None:
        if self._is_idle():
            self.clock.cancel(self._fallback_debounce_timer)
            self._fallback_debounce_timer = None
            if self._fallback_allowed() and not self.keep_local and (
                self._idle_release_timer is None or self._idle_release_timer.cancelled
            ):
                self._idle_release_timer = self.clock.schedule_in(
                    self.config.idle_release_ms, self._execute_idle_release, label="rootless-idle-release"
                )
            if self.aacp_ready:
                self._send_media_info(False)

    def _execute_idle_release(self) -> None:
        self._idle_release_timer = None
        if not self._fallback_allowed() or self.keep_local or not self._is_idle():
            return
        if self._rootless_release(self.clock.now_ms, True, self.a2dp_state == 2):
            self._disconnect_a2dp()
            if self.config.dual_profile_hfp_release and not self.in_call:
                self._disconnect_hfp()
            self.release_count += 1
            self._log("rootless_idle_release", "")

    def _pause_active_players(self) -> None:
        for player, playing in list(self.active_players.items()):
            if playing:
                self.active_players[player] = False
                self.yielded_players.add(player)
        self.is_music_active = False
        self.airpods.set_host_stream(self.host_id, streaming_media=False)

    def _connect_a2dp(self) -> None:
        self.a2dp_connect_calls += 1
        self.airpods.connect_a2dp(self.host_id)

    def _disconnect_a2dp(self) -> None:
        self.a2dp_disconnect_calls += 1
        self.airpods.disconnect_a2dp(self.host_id)

    def _disconnect_hfp(self) -> None:
        if self.hfp_state != 0:
            self.hfp_disconnect_calls += 1
            self.airpods.disconnect_hfp(self.host_id)

    def _has_active_media(self) -> bool:
        return self._fast.routing_has_playback()

    def _has_active_stream(self) -> bool:
        return self._has_active_media() or self.in_call

    def _is_idle(self) -> bool:
        return (not self._has_active_media()) and (not self.in_call)

    def _has_active_peer_source(self) -> bool:
        return self.source_type != 0 and bool(self.peer_mac) and self.peer_mac.upper() == (self.source_mac or "").upper()
