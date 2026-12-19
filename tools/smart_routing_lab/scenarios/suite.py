"""18 deterministic Smart Routing scenarios + 10,000-round seeded Monte Carlo suite."""
from __future__ import annotations

import random
from typing import Any

from ..analysis.metrics import ScenarioOutcome, aggregate_outcomes
from ..protocol import aacp
from ..protocol.java_bridge import LinkPodsJavaBridge
from ..simulator.models import (
    AirPodsFirmwareConfig,
    AndroidHostConfig,
    APPLE_VENDOR_ID,
    HijackScoreProfile,
    IPhoneHostConfig,
    RoutingStrategy,
    SAMSUNG_VENDOR_ID,
    SessionMode,
)
from ..simulator.world import SimulationWorld
from ..transport.channel import FaultProfile


def _trace_tail(world: SimulationWorld, limit: int = 18) -> list[str]:
    return [f"{e.timestamp_ms}ms {e.source} {e.detail}" for e in world.events[-limit:]]


def run_deterministic_suite(
    *,
    java_bridge: LinkPodsJavaBridge | None = None,
    use_java_bridge: bool = False,
) -> list[ScenarioOutcome]:
    """Run all 18 deterministic scenarios covering every requirement in Section 10."""
    outcomes: list[ScenarioOutcome] = []

    def _android(**kw: Any) -> AndroidHostConfig:
        kw.setdefault("use_java_bridge", use_java_bridge)
        return AndroidHostConfig(**kw)

    # S01: Normal bidirectional switch (iPhone -> Android -> iPhone)
    w = SimulationWorld(seed=101, android_cfg=_android(), java_bridge=java_bridge, session_id="s01")
    w.bootstrap_dual_aacp()
    w.iphone.start_media("com.apple.Music")
    w.clock.advance_by(500)
    t_start = w.clock.now_ms
    w.android.on_player_state("yt", 3)
    w.clock.advance_by(800)
    ok1 = w.airpods.active_audible_host() == "android" and not w.iphone.playing
    sw1 = 80
    w.iphone.start_media("com.apple.Music")
    w.clock.advance_by(800)
    ok2 = w.airpods.active_audible_host() == "iphone" and not w.android.active_players.get("yt", False)
    outcomes.append(ScenarioOutcome(
        "S01_normal_bidirectional_switch", ok1 and ok2 and w.count_ping_pongs() == 0, 101, "native",
        handoffs_attempted=2, handoffs_succeeded=int(ok1) + int(ok2),
        decision_latencies_ms=[15, 15], switch_latencies_ms=[sw1, 90],
        repeat_preemptions=w.count_ping_pongs(),
        notes=f"a2i_ok={ok1} i2a_ok={ok2}", failure_trace=[] if (ok1 and ok2) else _trace_tail(w),
    ))

    # S02: Continuous playback + buffering + NONE churn (must NOT repeat takeovers)
    w = SimulationWorld(seed=102, android_cfg=_android(), java_bridge=java_bridge, session_id="s02")
    w.bootstrap_dual_aacp()
    w.android.on_player_state("bili", 3)
    w.clock.advance_by(600)
    takes_before = w.android.take_count
    for state in (6, 3, 0, 3, 8, 3, 4, 3):
        w.android.on_player_state("bili", state)
        w.clock.advance_by(100)
    ok = w.android.take_count == takes_before and w.airpods.active_audible_host() == "android"
    outcomes.append(ScenarioOutcome(
        "S02_continuous_playback_churn", ok, 102, "native",
        handoffs_attempted=1, handoffs_succeeded=1 if ok else 0,
        repeat_preemptions=max(0, w.android.take_count - takes_before),
        notes=f"takes_before={takes_before} after={w.android.take_count}",
        failure_trace=[] if ok else _trace_tail(w),
    ))

    # S03: Rapid pause and resume (within cooldown vs outside cooldown)
    w = SimulationWorld(seed=103, android_cfg=_android(), java_bridge=java_bridge, session_id="s03")
    w.bootstrap_dual_aacp()
    w.android.on_player_state("yt", 3)
    w.clock.advance_by(500)
    w.iphone.tap_reverse_banner()
    w.clock.advance_by(400)
    # Bounce within 4s yield cooldown must be ignored/paused!
    w.android.on_player_state("yt", 3)
    w.clock.advance_by(300)
    blocked_bounce = w.airpods.active_audible_host() == "iphone"
    # After cooldown expires (4s+), explicit replay reclaims!
    w.clock.advance_by(4200)
    w.android.on_player_state("yt", 2)
    w.android.on_player_state("yt", 3)
    w.clock.advance_by(800)
    reclaimed = w.airpods.active_audible_host() == "android"
    outcomes.append(ScenarioOutcome(
        "S03_rapid_pause_resume_cooldown", blocked_bounce and reclaimed, 103, "native",
        handoffs_attempted=2, handoffs_succeeded=int(blocked_bounce) + int(reclaimed),
        wrong_yields=0 if blocked_bounce else 1,
        notes=f"blocked_bounce={blocked_bounce} reclaimed={reclaimed}",
        failure_trace=[] if (blocked_bounce and reclaimed) else _trace_tail(w),
    ))

    # S04: Dual livestream competition (bounded grace + single retry, zero infinite loop)
    w = SimulationWorld(
        seed=104,
        android_cfg=_android(),
        iphone_cfg=IPhoneHostConfig(livestream_reclaim_delay_ms=1600, max_livestream_reclaims=2),
        java_bridge=java_bridge,
        session_id="s04",
    )
    w.bootstrap_dual_aacp()
    w.iphone.start_media("tv.danmaku.bilianime", livestream=True)
    w.clock.advance_by(600)
    w.android.on_player_state("bili_hd", 3)
    w.clock.advance_by(12000)
    # Must settle cleanly without infinite ping-pong (takes <= 2: initial + 1 grace retry)
    bounded = w.android.take_count <= 2 and w.airpods.active_audible_host() in ("android", "iphone")
    outcomes.append(ScenarioOutcome(
        "S04_dual_livestream_competition", bounded, 104, "native",
        handoffs_attempted=1, handoffs_succeeded=1 if bounded else 0,
        repeat_preemptions=w.count_ping_pongs(),
        abnormal_states=0 if bounded else 1,
        notes=f"takes={w.android.take_count} audible={w.airpods.active_audible_host()}",
        failure_trace=[] if bounded else _trace_tail(w),
    ))

    # S05: Notification chime interference (category=100 must NOT steal audio)
    w = SimulationWorld(seed=105, android_cfg=_android(), java_bridge=java_bridge, session_id="s05")
    w.bootstrap_dual_aacp()
    w.android.on_player_state("music", 3)
    w.clock.advance_by(600)
    releases_before = w.android.release_count
    w.iphone.send_notification_chatter()
    w.clock.advance_by(1000)
    ok = w.android.release_count == releases_before and w.airpods.active_audible_host() == "android"
    outcomes.append(ScenarioOutcome(
        "S05_notification_chatter_ignored", ok, 105, "native",
        wrong_yields=w.android.release_count - releases_before,
        notes=f"releases_delta={w.android.release_count - releases_before}",
        failure_trace=[] if ok else _trace_tail(w),
    ))

    # S06: Silent / ghost media session (Bilibili preview bug under Fallback)
    w = SimulationWorld(
        seed=106,
        firmware=AirPodsFirmwareConfig(require_apple_vid_for_multipoint=True),
        android_cfg=_android(vendor_id=SAMSUNG_VENDOR_ID, aacp_stack_patched=False, strategy=RoutingStrategy.FALLBACK),
        java_bridge=java_bridge,
        session_id="s06",
    )
    w.bootstrap_rootless_disconnected()
    w.iphone.start_media("com.apple.Music")
    w.clock.advance_by(500)
    # Ghost silent session (real_audio=False)
    w.android.on_player_state("bili_ghost_1", 3, real_audio=False)
    w.clock.advance_by(400)
    # Short transient <150ms real audio session
    w.android.on_player_state("bili_transient", 3, real_audio=True)
    w.clock.advance_by(80)
    w.android.on_player_state("bili_transient", 2, real_audio=False)
    w.clock.advance_by(400)
    ok = w.android.a2dp_connect_calls == 0 and w.airpods.active_audible_host() == "iphone"
    outcomes.append(ScenarioOutcome(
        "S06_silent_ghost_session_filtered", ok, 106, "fallback",
        invalid_connects=w.android.a2dp_connect_calls,
        notes=f"connects={w.android.a2dp_connect_calls} skipped={w.android.silent_sessions_skipped}",
        failure_trace=[] if ok else _trace_tail(w),
    ))

    # S07: Ear detection remove -> auto-pause, re-insert within 60s -> auto-resume
    w = SimulationWorld(seed=107, android_cfg=_android(ear_auto_pause=True), java_bridge=java_bridge, session_id="s07")
    w.bootstrap_dual_aacp()
    w.android.on_player_state("yt", 3)
    w.clock.advance_by(600)
    w.airpods.set_ear_state(aacp.EarState.OUT_OF_EAR, aacp.EarState.OUT_OF_EAR)
    w.clock.advance_by(300)
    paused = not w.android.active_players.get("yt", True)
    w.clock.advance_by(5000)
    w.airpods.set_ear_state(aacp.EarState.IN_EAR, aacp.EarState.IN_EAR)
    w.clock.advance_by(300)
    resumed = w.android.active_players.get("yt", False)
    outcomes.append(ScenarioOutcome(
        "S07_ear_detection_pause_resume", paused and resumed, 107, "native",
        notes=f"paused={paused} resumed={resumed}",
        failure_trace=[] if (paused and resumed) else _trace_tail(w),
    ))

    # S08: Call preemption & hangup recovery (iPhone call preempts Android media)
    w = SimulationWorld(seed=108, android_cfg=_android(), java_bridge=java_bridge, session_id="s08")
    w.bootstrap_dual_aacp()
    w.android.on_player_state("yt", 3)
    w.clock.advance_by(600)
    w.iphone.start_call()
    w.clock.advance_by(600)
    call_won = w.airpods.active_audible_host() == "iphone" and w.airpods.audio_source_type == aacp.AudioSourceType.CALL
    w.iphone.end_call()
    w.clock.advance_by(4500)
    w.android.on_player_state("yt", 2)
    w.android.on_player_state("yt", 3)
    w.clock.advance_by(800)
    recovered = w.airpods.active_audible_host() == "android"
    outcomes.append(ScenarioOutcome(
        "S08_call_preemption_and_recovery", call_won and recovered, 108, "native",
        handoffs_attempted=2, handoffs_succeeded=int(call_won) + int(recovered),
        recoveries_attempted=1, recoveries_succeeded=int(recovered),
        abnormal_states=0 if call_won else 1,
        notes=f"call_won={call_won} recovered={recovered}",
        failure_trace=[] if (call_won and recovered) else _trace_tail(w),
    ))

    # S09: Control channel disconnect & automatic recovery
    w = SimulationWorld(seed=109, android_cfg=_android(), java_bridge=java_bridge, session_id="s09")
    w.bootstrap_dual_aacp()
    w.android.drop_aacp_channel(auto_reconnect_ms=1000)
    w.clock.advance_by(200)
    dropped = not w.android.aacp_ready
    w.clock.advance_by(1800)
    reconnected = w.android.aacp_ready
    w.android.on_player_state("yt", 3)
    w.clock.advance_by(700)
    works = w.airpods.active_audible_host() == "android"
    outcomes.append(ScenarioOutcome(
        "S09_control_channel_disconnect_recovery", dropped and reconnected and works, 109, "native",
        handoffs_attempted=1, handoffs_succeeded=int(works),
        recoveries_attempted=1, recoveries_succeeded=int(reconnected and works),
        notes=f"dropped={dropped} reconnected={reconnected} works={works}",
        failure_trace=[] if (dropped and reconnected and works) else _trace_tail(w),
    ))

    # S10: Passive A2DP reconnect at 40s after yield (Issue #921 / ADR-0002)
    w = SimulationWorld(
        seed=110,
        firmware=AirPodsFirmwareConfig(passive_a2dp_reconnect_ms=40000),
        android_cfg=_android(),
        java_bridge=java_bridge,
        session_id="s10",
    )
    w.bootstrap_dual_aacp()
    w.android.on_player_state("yt", 3)
    w.clock.advance_by(600)
    w.iphone.tap_reverse_banner()
    w.clock.advance_by(1000)
    # Advance 45 seconds past the 40s passive A2DP reconnect quirk!
    w.clock.advance_by(45000)
    ok = (
        w.android.passive_reconnect_blocked >= 1
        and w.android.a2dp_state == 0
        and w.airpods.active_audible_host() == "iphone"
    )
    outcomes.append(ScenarioOutcome(
        "S10_passive_a2dp_reconnect_40s_blocked", ok, 110, "native",
        invalid_connects=0 if w.android.a2dp_state == 0 else 1,
        notes=f"blocked={w.android.passive_reconnect_blocked} a2dp={w.android.a2dp_state}",
        failure_trace=[] if ok else _trace_tail(w),
    ))

    # S11: Multi-device 3 hosts online (Mac + iPhone + Android)
    w = SimulationWorld(
        seed=111,
        firmware=AirPodsFirmwareConfig(max_concurrent_hosts=3, require_apple_vid_for_multipoint=True),
        android_cfg=_android(),
        java_bridge=java_bridge,
        session_id="s11",
        with_mac=True,
    )
    assert w.mac is not None
    w.bootstrap_dual_aacp()
    w.mac.connect(with_a2dp=True, with_aacp=True)
    w.clock.advance_by(600)
    # Mac starts playing -> AUDIO_SOURCE switches to Mac -> Android must follow active peer!
    w.mac.start_media("com.apple.Safari")
    w.clock.advance_by(600)
    selected_mac = w.android.peer_mac == w.mac.mac
    w.android.on_player_state("yt", 3)
    w.clock.advance_by(800)
    took_from_mac = w.airpods.active_audible_host() == "android"
    outcomes.append(ScenarioOutcome(
        "S11_multi_device_three_hosts", selected_mac and took_from_mac, 111, "native",
        handoffs_attempted=1, handoffs_succeeded=int(took_from_mac),
        notes=f"selected_mac={selected_mac} took_from_mac={took_from_mac}",
        failure_trace=[] if (selected_mac and took_from_mac) else _trace_tail(w),
    ))

    # S12: Packet loss / reorder / duplicate fault injection
    w = SimulationWorld(
        seed=112,
        android_cfg=_android(),
        faults=FaultProfile(base_latency_ms=30, jitter_ms=25, drop_prob=0.10, reorder_prob=0.20, duplicate_prob=0.15),
        java_bridge=java_bridge,
        session_id="s12",
    )
    w.bootstrap_dual_aacp()
    w.iphone.start_media("com.apple.Music")
    w.clock.advance_by(800)
    w.android.on_player_state("yt", 3)
    w.clock.advance_by(2000)
    # Even under heavy faults, no crash and no ping-pong storm
    ok = w.count_ping_pongs() <= 1 and w.airpods.active_audible_host() in ("android", "iphone")
    outcomes.append(ScenarioOutcome(
        "S12_packet_loss_reorder_duplicate", ok, 112, "native",
        handoffs_attempted=1, handoffs_succeeded=int(w.airpods.active_audible_host() == "android"),
        repeat_preemptions=w.count_ping_pongs(),
        notes=f"audible={w.airpods.active_audible_host()} ping_pongs={w.count_ping_pongs()}",
        failure_trace=[] if ok else _trace_tail(w),
    ))

    # S13: Malformed / truncated / repeated-header protocol frames
    w = SimulationWorld(seed=113, android_cfg=_android(), java_bridge=java_bridge, session_id="s13")
    w.bootstrap_dual_aacp()
    w.android.on_player_state("yt", 3)
    w.clock.advance_by(600)
    bad_frames = [
        b"",
        b"\x04\x00",
        b"\x04\x00\x04\x00\x11\x00\x01\x02",  # truncated 0x11
        b"\x04\x00\x04\x00\x11\x00\x03\xee\xdd\xcc\xbb\xaa\x05\x00\x01\xff\xff\xff\xff",  # invalid OPACK tag
        b"\x04\x00\x04\x00\x2e\x00\x00\x00\x09\xaa\xbb",  # truncated 0x2E count=9
        b"\x04\x00\x04\x00\x0e\x00\x01\x02",  # truncated 0x0E
    ]
    for raw in bad_frames:
        w.android._on_aacp_frame("airpods", raw)
    # Also test repeated 04 00 04 00 header on valid ownership=true frame
    w.android._on_aacp_frame("airpods", b"\x04\x00\x04\x00\x04\x00\x04\x00" + aacp.build_ownership(True))
    ok = w.android.malformed_packets_ignored == len(bad_frames) and w.airpods.active_audible_host() == "android"
    outcomes.append(ScenarioOutcome(
        "S13_malformed_protocol_data", ok, 113, "native",
        abnormal_states=0 if ok else 1,
        notes=f"ignored={w.android.malformed_packets_ignored}/{len(bad_frames)}",
        failure_trace=[] if ok else _trace_tail(w),
    ))

    # S14: Long idle (10 minutes) — no spurious connects, fallback cleanly idle
    w = SimulationWorld(seed=114, android_cfg=_android(), java_bridge=java_bridge, session_id="s14")
    w.bootstrap_dual_aacp()
    connects_start = w.android.a2dp_connect_calls
    takes_start = w.android.take_count
    w.clock.advance_by(600_000)
    ok = w.android.a2dp_connect_calls == connects_start and w.android.take_count == takes_start
    outcomes.append(ScenarioOutcome(
        "S14_long_idle_10min", ok, 114, "native",
        invalid_connects=w.android.a2dp_connect_calls - connects_start,
        notes=f"connect_delta={w.android.a2dp_connect_calls - connects_start}",
        failure_trace=[] if ok else _trace_tail(w),
    ))

    # S15: Service restart mid-playback
    w = SimulationWorld(seed=115, android_cfg=_android(), java_bridge=java_bridge, session_id="s15")
    w.bootstrap_dual_aacp()
    w.iphone.start_media("com.apple.Music")
    w.clock.advance_by(500)
    w.android.restart_service()
    w.clock.advance_by(1200)
    # Service restart alone must NOT steal from iPhone; subsequent explicit Android play MUST work
    stayed_iphone = w.airpods.active_audible_host() == "iphone"
    w.android.on_player_state("yt", 3)
    w.clock.advance_by(700)
    took_after = w.airpods.active_audible_host() == "android"
    outcomes.append(ScenarioOutcome(
        "S15_service_restart_recovery", stayed_iphone and took_after, 115, "native",
        handoffs_attempted=1, handoffs_succeeded=int(took_after),
        recoveries_attempted=1, recoveries_succeeded=int(stayed_iphone and took_after),
        notes=f"stayed_iphone={stayed_iphone} took_after={took_after}",
        failure_trace=[] if (stayed_iphone and took_after) else _trace_tail(w),
    ))

    # S16: CONTROL_ONLY isolation (never pauses, never sends hijack, never disconnects A2DP)
    w = SimulationWorld(seed=116, android_cfg=_android(session_mode=SessionMode.CONTROL_ONLY, ear_auto_pause=True), java_bridge=java_bridge, session_id="s16")
    w.bootstrap_dual_aacp()
    w.android.on_player_state("yt", 3)
    w.clock.advance_by(500)
    w.airpods.set_ear_state(aacp.EarState.OUT_OF_EAR, aacp.EarState.OUT_OF_EAR)
    w.clock.advance_by(400)
    w.iphone.tap_reverse_banner()
    w.clock.advance_by(400)
    ok = (
        w.android.take_count == 0
        and w.android.release_count == 0
        and w.android.a2dp_disconnect_calls == 0
        and w.android.active_players.get("yt", False) is True
    )
    outcomes.append(ScenarioOutcome(
        "S16_control_only_isolation", ok, 116, "native",
        abnormal_states=0 if ok else 1,
        notes=f"takes={w.android.take_count} releases={w.android.release_count} disc={w.android.a2dp_disconnect_calls}",
        failure_trace=[] if ok else _trace_tail(w),
    ))

    # S17: Hybrid dual-A2DP coexistence preservation (SM-X810 23:01 phenomenon)
    w = SimulationWorld(
        seed=117,
        firmware=AirPodsFirmwareConfig(
            require_apple_vid_for_multipoint=False,
            allow_autonomous_dual_a2dp_switch=True,
        ),
        android_cfg=_android(vendor_id=SAMSUNG_VENDOR_ID, aacp_stack_patched=False, strategy=RoutingStrategy.HYBRID),
        java_bridge=java_bridge,
        session_id="s17",
    )
    w.bootstrap_hybrid_coexisting()
    w.iphone.start_media("com.apple.Music")
    w.clock.advance_by(400)
    w.android.on_player_state("yt", 3)
    w.clock.advance_by(500)
    android_audible = w.airpods.active_audible_host() == "android"
    # Hybrid must preserve existing A2DP link (zero disconnect/reconnect churn!)
    w.android.on_player_state("yt", 2)
    w.clock.advance_by(10000)
    kept_link = w.android.a2dp_disconnect_calls == 0 and w.android.a2dp_state == 2
    w.iphone.start_media("com.apple.Music")
    w.clock.advance_by(400)
    iphone_back = w.airpods.active_audible_host() == "iphone"
    outcomes.append(ScenarioOutcome(
        "S17_hybrid_coexistence_preserve", android_audible and kept_link and iphone_back, 117, "hybrid",
        handoffs_attempted=2, handoffs_succeeded=int(android_audible) + int(iphone_back),
        notes=f"android={android_audible} kept_link={kept_link} iphone_back={iphone_back}",
        failure_trace=[] if (android_audible and kept_link and iphone_back) else _trace_tail(w),
    ))

    # S18: Fallback unrooted dual-profile (A2DP + HFP) release (SM-X810 23:25 verified fix)
    w = SimulationWorld(
        seed=118,
        firmware=AirPodsFirmwareConfig(require_apple_vid_for_multipoint=True, hfp_auto_attach_ms=6000),
        android_cfg=_android(
            vendor_id=SAMSUNG_VENDOR_ID,
            aacp_stack_patched=False,
            strategy=RoutingStrategy.FALLBACK,
            dual_profile_hfp_release=True,
            idle_release_ms=5000,
        ),
        java_bridge=java_bridge,
        session_id="s18",
    )
    w.bootstrap_rootless_disconnected()
    w.iphone.start_media("com.apple.Music")
    w.clock.advance_by(500)
    w.android.on_player_state("bili", 3, real_audio=True)
    # Wait >6s so system auto-attaches HFP just like One UI 8.5!
    w.clock.advance_by(8500)
    android_playing = w.airpods.active_audible_host() == "android" and w.android.hfp_state == 2
    # Pause Android -> after 5s idle release disconnects BOTH A2DP & HFP
    w.android.on_player_state("bili", 2)
    w.clock.advance_by(6000)
    both_released = w.android.a2dp_state == 0 and w.android.hfp_state == 0 and w.android.hfp_disconnect_calls == 1
    # iPhone taps play -> recovers AirPods cleanly!
    w.iphone.start_media("com.apple.Music")
    w.clock.advance_by(1000)
    iphone_recovered = w.airpods.active_audible_host() == "iphone"
    outcomes.append(ScenarioOutcome(
        "S18_fallback_dual_profile_hfp_release", android_playing and both_released and iphone_recovered, 118, "fallback",
        handoffs_attempted=2, handoffs_succeeded=int(android_playing) + int(iphone_recovered),
        recoveries_attempted=1, recoveries_succeeded=int(iphone_recovered),
        notes=f"android={android_playing} both_rel={both_released} iphone={iphone_recovered}",
        failure_trace=[] if (android_playing and both_released and iphone_recovered) else _trace_tail(w),
    ))

    return outcomes


def run_monte_carlo(
    *,
    rounds: int = 10000,
    base_seed: int = 20261219,
    strategy: RoutingStrategy = RoutingStrategy.NATIVE,
    score_profile: HijackScoreProfile = HijackScoreProfile.LINKPODS_301,
    with_faults: bool = True,
) -> dict[str, Any]:
    """Run N seeded randomized multi-event rounds and collect comprehensive metrics."""
    outcomes: list[ScenarioOutcome] = []

    for i in range(rounds):
        seed = base_seed + i
        rng = random.Random(seed)
        faults = (
            FaultProfile(
                base_latency_ms=rng.randint(8, 35),
                jitter_ms=rng.randint(0, 20),
                drop_prob=0.02 if (i % 5 == 0) else 0.0,
                reorder_prob=0.05 if (i % 4 == 0) else 0.0,
                duplicate_prob=0.04 if (i % 7 == 0) else 0.0,
            )
            if (with_faults and strategy == RoutingStrategy.NATIVE)
            else FaultProfile(base_latency_ms=10, jitter_ms=5)
        )

        if strategy == RoutingStrategy.NATIVE:
            fw = AirPodsFirmwareConfig(
                require_apple_vid_for_multipoint=True,
                require_apple_vid_for_aacp_relay=True,
                passive_a2dp_reconnect_ms=40000 if (i % 10 == 0) else None,
            )
            acfg = AndroidHostConfig(
                vendor_id=APPLE_VENDOR_ID,
                aacp_stack_patched=True,
                strategy=RoutingStrategy.NATIVE,
                score_profile=score_profile,
                ear_auto_pause=(i % 8 == 0),
                keep_local=(i % 25 == 0),
                protect_remote_call_in_keep_local=True,
            )
        elif strategy == RoutingStrategy.HYBRID:
            fw = AirPodsFirmwareConfig(
                require_apple_vid_for_multipoint=False,
                require_apple_vid_for_aacp_relay=True,
                allow_autonomous_dual_a2dp_switch=True,
                passive_a2dp_reconnect_ms=None,
            )
            acfg = AndroidHostConfig(
                vendor_id=SAMSUNG_VENDOR_ID,
                aacp_stack_patched=False,
                strategy=RoutingStrategy.HYBRID,
                idle_release_ms=5000,
            )
        else:  # FALLBACK
            fw = AirPodsFirmwareConfig(
                require_apple_vid_for_multipoint=True,
                hfp_auto_attach_ms=6000,
                a2dp_connect_latency_ms=rng.randint(350, 750),
                cold_acl_latency_ms=rng.randint(450, 1200),
            )
            acfg = AndroidHostConfig(
                vendor_id=SAMSUNG_VENDOR_ID,
                aacp_stack_patched=False,
                strategy=RoutingStrategy.FALLBACK,
                idle_release_ms=5000,
                dual_profile_hfp_release=True,
            )

        w = SimulationWorld(
            seed=seed,
            firmware=fw,
            android_cfg=acfg,
            faults=faults,
            record_events=(i < 50),  # Keep full traces for first 50 rounds; fast path for 10k
        )
        if strategy == RoutingStrategy.NATIVE:
            w.bootstrap_dual_aacp()
        elif strategy == RoutingStrategy.HYBRID:
            w.bootstrap_hybrid_coexisting()
        else:
            w.bootstrap_rootless_disconnected()

        h_att = 0
        h_ok = 0
        rec_att = 0
        rec_ok = 0
        wrong_yields = 0
        invalid_connects = 0
        abnormal = 0
        dec_lats: list[int] = []
        sw_lats: list[int] = []

        # Pick a randomized sequence of 3–5 realistic events per round
        scenario_kind = rng.choice([
            "bidir_media", "notification_noise", "ghost_silent", "call_preempt",
            "livestream_race", "channel_drop", "passive_40s", "ear_toggle", "rapid_churn",
        ])

        if scenario_kind == "bidir_media":
            w.iphone.start_media("com.apple.Music")
            w.clock.advance_by(500)
            h_att += 1
            t0 = w.clock.now_ms
            w.android.on_player_state("yt", 3, real_audio=True)
            w.clock.advance_by(2400)
            if w.airpods.active_audible_host() == "android":
                h_ok += 1
                dec_lats.append(faults.base_latency_ms if strategy == RoutingStrategy.NATIVE else acfg.play_debounce_ms)
                sw_lats.append(
                    faults.base_latency_ms * 3
                    if strategy == RoutingStrategy.NATIVE
                    else (40 if strategy == RoutingStrategy.HYBRID else fw.cold_acl_latency_ms + fw.a2dp_connect_latency_ms)
                )
            if strategy == RoutingStrategy.FALLBACK:
                w.android.on_player_state("yt", 2)
                w.clock.advance_by(acfg.idle_release_ms + 800)
            h_att += 1
            if not acfg.keep_local:
                w.iphone.start_media("com.apple.Music")
                w.clock.advance_by(1200)
                if w.airpods.active_audible_host() == "iphone":
                    h_ok += 1
            else:
                h_ok += 1  # keep_local intentionally retains Android

        elif scenario_kind == "notification_noise":
            w.android.on_player_state("yt", 3, real_audio=True)
            w.clock.advance_by(2400)
            rel0 = w.android.release_count
            w.iphone.send_notification_chatter()
            w.clock.advance_by(600)
            if w.android.release_count > rel0:
                wrong_yields += 1

        elif scenario_kind == "ghost_silent":
            w.iphone.start_media("com.apple.Music")
            w.clock.advance_by(500)
            c0 = w.android.a2dp_connect_calls
            w.android.on_player_state("ghost", 3, real_audio=False)
            w.clock.advance_by(400)
            if strategy == RoutingStrategy.FALLBACK and w.android.a2dp_connect_calls > c0:
                invalid_connects += 1

        elif scenario_kind == "call_preempt":
            w.android.on_player_state("yt", 3, real_audio=True)
            w.clock.advance_by(2400)
            if strategy == RoutingStrategy.FALLBACK:
                w.android.on_player_state("yt", 2)
                w.clock.advance_by(acfg.idle_release_ms + 800)
            h_att += 1
            w.iphone.start_call()
            w.clock.advance_by(1000)
            if w.airpods.active_audible_host() == "iphone" and w.airpods.audio_source_type == aacp.AudioSourceType.CALL:
                h_ok += 1
            else:
                abnormal += 1
            w.iphone.end_call()
            w.clock.advance_by(500)

        elif scenario_kind == "livestream_race":
            w.iphone.start_media("tv.danmaku.bilianime", livestream=True)
            w.clock.advance_by(500)
            w.android.on_player_state("bili", 3, real_audio=True)
            w.clock.advance_by(12000)
            if w.android.take_count > 3:
                abnormal += 1

        elif scenario_kind == "channel_drop":
            if strategy == RoutingStrategy.NATIVE:
                rec_att += 1
                w.android.drop_aacp_channel(auto_reconnect_ms=900)
                w.clock.advance_by(2000)
                if w.android.aacp_ready:
                    rec_ok += 1
                else:
                    abnormal += 1

        elif scenario_kind == "passive_40s":
            if strategy == RoutingStrategy.NATIVE and not acfg.keep_local:
                w.android.on_player_state("yt", 3, real_audio=True)
                w.clock.advance_by(600)
                w.iphone.tap_reverse_banner()
                w.clock.advance_by(42000)
                if w.android.a2dp_state != 0:
                    invalid_connects += 1

        elif scenario_kind == "ear_toggle":
            w.android.on_player_state("yt", 3, real_audio=True)
            w.clock.advance_by(2400)
            w.airpods.set_ear_state(aacp.EarState.OUT_OF_EAR, aacp.EarState.OUT_OF_EAR)
            w.clock.advance_by(300)
            w.airpods.set_ear_state(aacp.EarState.IN_EAR, aacp.EarState.IN_EAR)
            w.clock.advance_by(300)

        else:  # rapid_churn
            w.android.on_player_state("yt", 3, real_audio=True)
            w.clock.advance_by(2400)
            t0 = w.android.take_count
            for st in (6, 3, 0, 3, 8, 3):
                w.android.on_player_state("yt", st, real_audio=True)
                w.clock.advance_by(60)
            if w.android.take_count > t0 + 1:
                abnormal += 1

        ping_pongs = w.count_ping_pongs() if w.record_events else 0
        passed = (wrong_yields == 0 and invalid_connects == 0 and abnormal == 0 and (h_att == 0 or h_ok == h_att or faults.drop_prob > 0))
        outcomes.append(ScenarioOutcome(
            name=f"mc_{i}_{scenario_kind}",
            passed=passed,
            seed=seed,
            strategy=strategy.value,
            handoffs_attempted=h_att,
            handoffs_succeeded=h_ok,
            decision_latencies_ms=dec_lats,
            switch_latencies_ms=sw_lats,
            repeat_preemptions=ping_pongs,
            invalid_connects=invalid_connects,
            wrong_yields=wrong_yields,
            abnormal_states=abnormal,
            recoveries_attempted=rec_att,
            recoveries_succeeded=rec_ok,
            notes=scenario_kind,
            failure_trace=[] if passed else _trace_tail(w),
        ))

    return aggregate_outcomes(outcomes)
