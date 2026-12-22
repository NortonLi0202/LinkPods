package local.airpods.handoffprobe;

import java.util.ArrayList;
import java.util.List;

/** Whitelisted shortcut actions for Samsung One Hand Operation+ and Android launchers. */
public final class ShortcutActionPolicy {
    public static final String ACTION_RUN_SHORTCUT = "local.airpods.handoffprobe.action.RUN_SHORTCUT";
    public static final String EXTRA_SHORTCUT_ACTION = "shortcut_action";

    private static final int[] CYCLE_ORDER = {
        EarbudCommands.MODE_ANC,
        EarbudCommands.MODE_TRANSPARENCY,
        EarbudCommands.MODE_ADAPTIVE,
        EarbudCommands.MODE_OFF
    };

    public enum Action {
        CYCLE_LISTENING_MODE(
                "cycle_listening_mode",
                "切换降噪模式",
                "在当前耳机支持的聆听模式间循环切换",
                "lp_noise_cancellation",
                -1),
        MODE_ANC(
                "mode_anc",
                "降噪模式",
                "将耳机切换为降噪模式",
                "lp_noise_cancellation",
                EarbudCommands.MODE_ANC),
        MODE_TRANSPARENCY(
                "mode_transparency",
                "通透模式",
                "将耳机切换为通透模式",
                "lp_transparency",
                EarbudCommands.MODE_TRANSPARENCY),
        MODE_ADAPTIVE(
                "mode_adaptive",
                "自适应模式",
                "将耳机切换为自适应音频模式",
                "lp_adaptive",
                EarbudCommands.MODE_ADAPTIVE),
        MODE_OFF(
                "mode_off",
                "关闭降噪",
                "关闭耳机噪声控制",
                "lp_earbuds",
                EarbudCommands.MODE_OFF),
        MANUAL_HANDOFF(
                "manual_handoff",
                "切到本机",
                "手动将耳机音频交接到当前设备",
                "lp_earbuds",
                -1),
        MANUAL_YIELD(
                "manual_yield",
                "让出音频",
                "在 Smart Router 模式下主动让出耳机音频",
                "lp_earbuds",
                -1),
        TOGGLE_KEEP_LOCAL(
                "toggle_keep_local",
                "保持在本机",
                "开启或关闭“保持在本机”开关",
                "lp_earbuds",
                -1);

        public final String id;
        public final String shortLabel;
        public final String description;
        public final String iconName;
        public final int listeningMode;

        Action(String id, String shortLabel, String description, String iconName, int listeningMode) {
            this.id = id;
            this.shortLabel = shortLabel;
            this.description = description;
            this.iconName = iconName;
            this.listeningMode = listeningMode;
        }

        public boolean isListeningModeAction() {
            return this == CYCLE_LISTENING_MODE || listeningMode > 0;
        }
    }

    public static final class Result {
        public final boolean accepted;
        public final String message;

        private Result(boolean accepted, String message) {
            this.accepted = accepted;
            this.message = message == null ? "" : message;
        }

        public static Result success(String message) {
            return new Result(true, message);
        }

        public static Result failure(String message) {
            return new Result(false, message);
        }
    }

    private ShortcutActionPolicy() {}

    public static Action fromId(String id) {
        if (id == null || id.isEmpty()) return null;
        for (Action action : Action.values()) {
            if (action.id.equals(id)) return action;
        }
        return null;
    }

    /** Returns the next supported listening mode in cycle order, or null if none is available. */
    public static Integer nextListeningMode(EarbudSnapshot snapshot) {
        if (snapshot == null || !snapshot.ready) return null;
        List<Integer> supported = new ArrayList<>();
        for (int mode : CYCLE_ORDER) {
            if (snapshot.supportsListeningMode(mode)) {
                supported.add(mode);
            }
        }
        if (supported.isEmpty()) return null;
        Integer current = snapshot.value(EarbudCommands.LISTENING_MODE);
        if (current == null) return supported.get(0);
        int idx = supported.indexOf(current);
        if (idx < 0) return supported.get(0);
        return supported.get((idx + 1) % supported.size());
    }
}
