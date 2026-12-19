"""Configuration models and enums for Smart Routing simulation."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


ANDROID_MAC = "AA:BB:CC:DD:EE:01"
AIRPODS_MAC = "AA:BB:CC:DD:EE:02"
IPHONE_MAC = "AA:BB:CC:DD:EE:03"
MACBOOK_MAC = "AA:BB:CC:DD:EE:04"

APPLE_VENDOR_ID = 0x004C
SAMSUNG_VENDOR_ID = 0x0075
OPPO_VENDOR_ID = 0x079A


class RoutingStrategy(str, Enum):
    NATIVE = "native"      # AACP Smart Routing (when control channel & peer relay available)
    HYBRID = "hybrid"      # Preserve existing dual-device link when coexisting; AACP if ready, fallback otherwise
    FALLBACK = "fallback"  # Rootless dual-profile (A2DP+HFP) connect/release without AACP


class SessionMode(str, Enum):
    CONTROL_ONLY = "CONTROL_ONLY"
    AUTO_HANDOFF = "AUTO_HANDOFF"


class HijackScoreProfile(str, Enum):
    LINKPODS_301 = "linkpods_301"      # ShowNearbyUI + Hijackv2 with 301/301/301
    OSS_100 = "oss_100"                # ShowNearbyUI (301) + Hijackv2 (local=100, routing=301, remote=301)
    MINIMAL_NO_UI = "minimal_no_ui"    # Hijackv2 only (100/301/301), no ShowNearbyUI
    PRIORITY_0X14 = "priority_0x14"    # LinkPods 301 + experimental 0x14 Connect Priority List


@dataclass
class AirPodsFirmwareConfig:
    model_number: str = "A3063"  # AirPods Pro 3
    max_concurrent_hosts: int = 2
    require_apple_vid_for_multipoint: bool = True
    require_apple_vid_for_aacp_relay: bool = True
    require_full_init_for_routing: bool = True
    allow_autonomous_dual_a2dp_switch: bool = False  # Tests H5 (earbud-side arbitration without AACP)
    passive_a2dp_reconnect_ms: int | None = 40000    # Issue #921 / ADR-0002 40s quirk
    hfp_auto_attach_ms: int = 6000                   # One UI 8.5 HFP follow-connect after A2DP connect
    a2dp_connect_latency_ms: int = 550
    cold_acl_latency_ms: int = 1200
    send_0x4f_query_on_apple_vid: bool = False       # fw 9442752 quirk


@dataclass
class AndroidHostConfig:
    mac: str = ANDROID_MAC
    vendor_id: int = APPLE_VENDOR_ID  # Set SAMSUNG_VENDOR_ID for unrooted Android
    aacp_stack_patched: bool = True   # True if AOSP #371713238 fixed or bridge active
    strategy: RoutingStrategy = RoutingStrategy.NATIVE
    score_profile: HijackScoreProfile = HijackScoreProfile.LINKPODS_301
    session_mode: SessionMode = SessionMode.AUTO_HANDOFF
    keep_local: bool = False
    ear_auto_pause: bool = False
    rootless_opt_in: bool = True
    idle_release_ms: int = 5000
    play_debounce_ms: int = 150
    takeover_grace_ms: int = 5000
    yield_cooldown_ms: int = 4000
    dual_profile_hfp_release: bool = True  # Fix from ROOTLESS_RESEARCH.md 23:23
    use_java_bridge: bool = False
    local_mac_known: bool = True
    explicit_peer_mac: str = ""
    # Experimental toggle (default off per requirements): protect remote calls even under keep_local
    protect_remote_call_in_keep_local: bool = False


@dataclass
class IPhoneHostConfig:
    mac: str = IPHONE_MAC
    vendor_id: int = APPLE_VENDOR_ID
    livestream_reclaim_delay_ms: int = 1600
    max_livestream_reclaims: int = 2
    auto_resume_after_peer_idle: bool = False  # Real iOS does NOT auto-resume paused media (H8)
    locked_screen: bool = False
