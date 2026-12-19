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

    static String setupHint(ConnectionPolicy.Snapshot state, SessionStatus session, boolean media,
                            boolean syncOnly, boolean fallback) {
        if (state != null) {
            switch (state.phase) {
                case DIRECT_CONNECTING:
                case BRIDGE_PREPARING:
                case BRIDGE_CONNECTING:
                case RECONNECTING:
                    return "请等待连接结果，无需重复操作。";
                case FAILED:
                    if (state.compatibilityRequired)
                        return "直连协议不受支持。请查看下方兼容桥接的检查结果，实验开关无法恢复耳机控制。";
                    return "先检查附近设备权限和系统蓝牙连接，再重试。普通超时不能说明缺少 Root。";
                default: break;
            }
        }
        if (session == null || !session.serviceRunning)
            return "先点「连接耳机（仅控制）」。无论是否有 Root，实验开关都可以先关着。";
        if (session.mode != SessionMode.AUTO_HANDOFF)
            return "只看电量、调降噪就保持当前模式。想随播放切换，再启用自动交接。";
        if (!media) return "请在设置中允许通知使用权，以便监听播放状态。";
        if (syncOnly) return "仅同步播放状态已开启。不会主动抢占、暂停或断连，也不会启用免 Root 交接。";
        if (session.channelReady)
            return fallback ? "自动交接使用控制通道。免 Root 交接已待命，通道断开后可能介入，建议关闭。"
                    : "自动交接已启用。无需再开免 Root 交接，实际切换请以耳机出声为准。";
        return "请先确认耳机控制通道能否连接。";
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
