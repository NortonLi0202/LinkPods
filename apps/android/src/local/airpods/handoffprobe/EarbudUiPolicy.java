package local.airpods.handoffprobe;

/** Pure interaction policy shared by the native controls. */
final class EarbudUiPolicy {
    // A compatibility failure is historical evidence. A live bridge takes priority.
    static String bridgeStatus(ConnectionPolicy.Snapshot state) {
        if (state == null) return "尚未评估";
        switch (state.phase) {
            case DIRECT_READY: return "直连可用，无需桥接";
            case DIRECT_CONNECTING: return "正在尝试直连";
            case BRIDGE_PREPARING: return "正在检查兼容条件";
            case BRIDGE_CONNECTING: return "已准备，等待耳机回应";
            case BRIDGE_READY: return "正在使用桥接";
            case RECONNECTING: return "正在重连";
            case FAILED: return state.compatibilityRequired ? "直连不支持，查看兼容条件" : "未确认需要桥接";
            default: return "尚未评估";
        }
    }

    static boolean canWrite(boolean ready, Integer observed, boolean pending) {
        return ready && observed != null && !pending;
    }
    static int nearestSegment(float x, float width, int count) {
        if (width <= 0 || count <= 1) return 0;
        return Math.max(0, Math.min(count - 1, (int) (x / width * count)));
    }
    /** Keyboard target; an unlisted observation still gets an explicit endpoint. */
    static int arrowTarget(int observedIndex, int count, boolean left) {
        if (count <= 0) return 0;
        if (observedIndex < 0) return left ? 0 : count - 1;
        return Math.max(0, Math.min(count - 1, observedIndex + (left ? -1 : 1)));
    }
    static String listeningModeLabel(Integer current, int[] values, String[] names) {
        if (current == null) return "尚未读取";
        for (int i = 0; i < values.length; i++) {
            if (values[i] == current) return names[i];
        }
        return "未知或不支持的模式";
    }
}
