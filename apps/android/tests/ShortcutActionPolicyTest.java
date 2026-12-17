package local.airpods.handoffprobe;

import java.util.Collections;
import java.util.HashSet;
import java.util.Set;

public final class ShortcutActionPolicyTest {
    private static void expect(boolean ok, String message) {
        if (!ok) throw new AssertionError(message);
    }

    private static EarbudSnapshot snapshot(boolean ready, Integer currentMode, int... supportedModes) {
        Set<Integer> modes = new HashSet<>();
        for (int mode : supportedModes) modes.add(mode);
        return new EarbudSnapshot(
                "AA:BB:CC:DD:EE:FF",
                ready,
                80,
                80,
                60,
                "ready",
                currentMode == null
                        ? Collections.emptyMap()
                        : Collections.singletonMap(EarbudCommands.LISTENING_MODE, currentMode),
                Collections.emptySet(),
                modes,
                AirPodsModels.find("A3047"),
                "A3047",
                "AirPods Pro",
                "7A305",
                "1");
    }

    public static void main(String[] args) {
        expect(ShortcutActionPolicy.fromId(null) == null, "null id rejected");
        expect(ShortcutActionPolicy.fromId("") == null, "empty id rejected");
        expect(ShortcutActionPolicy.fromId("arbitrary_packet") == null, "unknown id rejected");

        Set<String> seenIds = new HashSet<>();
        for (ShortcutActionPolicy.Action action : ShortcutActionPolicy.Action.values()) {
            expect(seenIds.add(action.id), "duplicate shortcut id: " + action.id);
            expect(ShortcutActionPolicy.fromId(action.id) == action, "roundtrip lookup for " + action.id);
            expect(!action.shortLabel.isEmpty(), "non-empty shortLabel for " + action.id);
            expect(!action.description.isEmpty(), "non-empty description for " + action.id);
            expect(!action.iconName.isEmpty(), "non-empty iconName for " + action.id);
        }

        expect(ShortcutActionPolicy.nextListeningMode(null) == null, "null snapshot cannot cycle");
        expect(ShortcutActionPolicy.nextListeningMode(snapshot(false, EarbudCommands.MODE_ANC,
                EarbudCommands.MODE_ANC, EarbudCommands.MODE_TRANSPARENCY)) == null,
                "not-ready snapshot cannot cycle");

        // 2-mode cycle: ANC <-> Transparency
        EarbudSnapshot twoAnc = snapshot(true, EarbudCommands.MODE_ANC,
                EarbudCommands.MODE_ANC, EarbudCommands.MODE_TRANSPARENCY);
        expect(Integer.valueOf(EarbudCommands.MODE_TRANSPARENCY)
                .equals(ShortcutActionPolicy.nextListeningMode(twoAnc)), "ANC -> Transparency");
        EarbudSnapshot twoTrans = snapshot(true, EarbudCommands.MODE_TRANSPARENCY,
                EarbudCommands.MODE_ANC, EarbudCommands.MODE_TRANSPARENCY);
        expect(Integer.valueOf(EarbudCommands.MODE_ANC)
                .equals(ShortcutActionPolicy.nextListeningMode(twoTrans)), "Transparency -> ANC");

        // 4-mode cycle: ANC -> Transparency -> Adaptive -> Off -> ANC
        int[] allFour = {
            EarbudCommands.MODE_OFF,
            EarbudCommands.MODE_ANC,
            EarbudCommands.MODE_TRANSPARENCY,
            EarbudCommands.MODE_ADAPTIVE
        };
        expect(Integer.valueOf(EarbudCommands.MODE_TRANSPARENCY)
                .equals(ShortcutActionPolicy.nextListeningMode(snapshot(true, EarbudCommands.MODE_ANC, allFour))),
                "4-mode ANC -> Transparency");
        expect(Integer.valueOf(EarbudCommands.MODE_ADAPTIVE)
                .equals(ShortcutActionPolicy.nextListeningMode(snapshot(true, EarbudCommands.MODE_TRANSPARENCY, allFour))),
                "4-mode Transparency -> Adaptive");
        expect(Integer.valueOf(EarbudCommands.MODE_OFF)
                .equals(ShortcutActionPolicy.nextListeningMode(snapshot(true, EarbudCommands.MODE_ADAPTIVE, allFour))),
                "4-mode Adaptive -> Off");
        expect(Integer.valueOf(EarbudCommands.MODE_ANC)
                .equals(ShortcutActionPolicy.nextListeningMode(snapshot(true, EarbudCommands.MODE_OFF, allFour))),
                "4-mode Off -> ANC");

        // Unknown current mode falls back to first supported mode in cycle order
        expect(Integer.valueOf(EarbudCommands.MODE_ANC)
                .equals(ShortcutActionPolicy.nextListeningMode(snapshot(true, null, allFour))),
                "null current mode defaults to first supported mode");

        // Result factory helpers
        ShortcutActionPolicy.Result ok = ShortcutActionPolicy.Result.success("ok");
        expect(ok.accepted && "ok".equals(ok.message), "success result");
        ShortcutActionPolicy.Result fail = ShortcutActionPolicy.Result.failure("err");
        expect(!fail.accepted && "err".equals(fail.message), "failure result");

        System.out.println("PASS: shortcut action whitelist and listening mode cycling invariants");
    }
}
