package local.airpods.handoffprobe;

import java.util.Collections;
import java.util.HashSet;
import java.util.Set;

public final class WidgetStatePolicyTest {
    private static void expect(boolean ok, String message) {
        if (!ok) throw new AssertionError(message);
    }

    private static EarbudSnapshot readyEarbud(Integer left, Integer right, Integer box, Integer mode) {
        Set<Integer> modes = new HashSet<>();
        modes.add(EarbudCommands.MODE_ANC);
        modes.add(EarbudCommands.MODE_TRANSPARENCY);
        modes.add(EarbudCommands.MODE_ADAPTIVE);
        return new EarbudSnapshot(
                "AA:BB:CC:DD:EE:FF",
                true,
                left,
                right,
                box,
                "ready",
                mode == null
                        ? Collections.emptyMap()
                        : Collections.singletonMap(EarbudCommands.LISTENING_MODE, mode),
                Collections.emptySet(),
                modes,
                AirPodsModels.find("A3047"),
                "A3047",
                "AirPods Pro",
                "7A305",
                "1");
    }

    public static void main(String[] args) {
        // 1. Stopped / idle service
        WidgetStatePolicy.WidgetState idle = WidgetStatePolicy.evaluate(null, null, null, false, "");
        expect("LinkPods".equals(idle.title), "idle title");
        expect("未连接".equals(idle.badge), "idle badge");
        expect(!idle.listeningReady && !idle.routingEnabled && !idle.keepLocalActive, "idle flags");
        expect("保持本机".equals(idle.keepLocalButtonLabel), "idle keep-local label");

        // 2. Ready AACP session with battery, ANC, and keepLocal enabled
        SessionStatus ready = new SessionStatus(
                "AA:BB:CC:DD:EE:FF", SessionMode.AUTO_HANDOFF, true, true, "ready", "off");
        WidgetStatePolicy.WidgetState active = WidgetStatePolicy.evaluate(
                ready, readyEarbud(85, 90, 60, EarbudCommands.MODE_ANC), null, true, "");
        expect(active.title.contains("AirPods Pro"), "model title populated");
        expect("降噪".equals(active.badge), "active ANC badge");
        expect("左 85%  ·  右 90%  ·  盒 60%".equals(active.detail), "battery detail");
        expect(Integer.valueOf(EarbudCommands.MODE_ANC).equals(active.activeListeningMode), "active mode ANC");
        expect(active.keepLocalActive && "保持本机 ✓".equals(active.keepLocalButtonLabel), "keep-local active");

        // 3. Pending listening mode label overrides badge
        WidgetStatePolicy.WidgetState pending = WidgetStatePolicy.evaluate(
                ready, readyEarbud(80, 80, null, EarbudCommands.MODE_ADAPTIVE), null, false, "通透");
        expect("切换至通透…".equals(pending.badge), "pending mode badge");
        expect("自适应 ✓".equals(pending.cycleButtonLabel), "adaptive cycle button label");
        expect("左 80%  ·  右 80%".equals(pending.detail), "left+right battery without case");

        // 4. Rootless fallback mode (channel not ready, fallback enabled)
        SessionStatus fallback = new SessionStatus(
                "AA:BB:CC:DD:EE:FF", SessionMode.AUTO_HANDOFF, true, false, "fallback", "off",
                "", false, false, true);
        SamsungAudioSnapshot disconnected = new SamsungAudioSnapshot(
                "AA:BB:CC:DD:EE:FF",
                true,
                SamsungAudioSnapshot.ConnectionState.DISCONNECTED,
                SamsungAudioSnapshot.ConnectionState.DISCONNECTED,
                false, "", false, 0, true,
                SamsungAudioSnapshot.RouteState.UNKNOWN, "", 100L);
        WidgetStatePolicy.WidgetState fallbackDisconnected = WidgetStatePolicy.evaluate(
                fallback, null, disconnected, false, "");
        expect("Smart Router".equals(fallbackDisconnected.badge), "fallback badge");
        expect(WidgetStatePolicy.evaluate(fallback, null, disconnected, true, "").keepLocalActive,
                "Smart Router pin remains visible without AACP");
        expect(fallbackDisconnected.detail.contains("切到本机"), "fallback disconnected hint");

        SamsungAudioSnapshot connected = new SamsungAudioSnapshot(
                "AA:BB:CC:DD:EE:FF",
                true,
                SamsungAudioSnapshot.ConnectionState.CONNECTED,
                SamsungAudioSnapshot.ConnectionState.CONNECTED,
                true, "", false, 0, true,
                SamsungAudioSnapshot.RouteState.ROUTE_OBSERVED, "a2dp", 200L);
        WidgetStatePolicy.WidgetState fallbackConnected = WidgetStatePolicy.evaluate(
                fallback, null, connected, false, "");
        expect(fallbackConnected.detail.contains("让出音频"), "fallback connected yield hint");

        System.out.println("PASS: widget state formatting and mode/fallback indicators");
    }
}
