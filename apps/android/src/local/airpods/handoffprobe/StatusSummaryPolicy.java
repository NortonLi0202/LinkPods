package local.airpods.handoffprobe;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Pure policy that converges session, earbud, permission, and audio route into one StatusSummary. */
public final class StatusSummaryPolicy {
    private StatusSummaryPolicy() {}

    public static StatusSummary evaluate(
            boolean hasBluetoothPermission,
            boolean hasNotificationPermission,
            boolean targetSelected,
            SessionStatus session,
            EarbudSnapshot earbud,
            SamsungAudioSnapshot audio,
            boolean bridgeRequired) {
        if (!hasBluetoothPermission) {
            return new StatusSummary(
                    StatusSummary.Level.UNAVAILABLE,
                    "需要“附近设备”权限",
                    "允许附近设备权限后，才能找到并连接你的 AirPods。",
                    StatusSummary.PrimaryAction.GRANT_BLUETOOTH_PERMISSION);
        }
        if (!targetSelected) {
            return new StatusSummary(
                    StatusSummary.Level.UNAVAILABLE,
                    "尚未选择耳机",
                    "请先选择一副已在系统蓝牙里配对的 AirPods。",
                    StatusSummary.PrimaryAction.SELECT_DEVICE);
        }
        if (session == null || !session.serviceRunning) {
            return new StatusSummary(
                    StatusSummary.Level.UNAVAILABLE,
                    "未连接",
                    "连接后可查看电量、切换噪声控制并开启自动切换设备。",
                    StatusSummary.PrimaryAction.START_CONTROL);
        }
        if (!session.channelReady) {
            if (session.mode == SessionMode.AUTO_HANDOFF && session.audioYielded
                    && (audio == null || audio.a2dpState == SamsungAudioSnapshot.ConnectionState.DISCONNECTED)) {
                if (!hasNotificationPermission) {
                    return new StatusSummary(
                            StatusSummary.Level.ATTENTION,
                            "自动交接需要媒体监听权限",
                            "当前已让出给其他设备；允许通知使用权后，本机播放时才能自动切回。",
                            StatusSummary.PrimaryAction.GRANT_NOTIFICATION_ACCESS);
                }
                return new StatusSummary(
                        StatusSummary.Level.NORMAL,
                        "已让出给其他设备",
                        "耳机正在其他设备使用，本机开始播放时会自动切回，也可以随时手动切到本机。",
                        StatusSummary.PrimaryAction.MANUAL_HANDOFF);
            }
            if (session.mode == SessionMode.AUTO_HANDOFF && session.smartRouter) {
                if (!hasNotificationPermission) {
                    return new StatusSummary(StatusSummary.Level.ATTENTION, "Smart Router 需要媒体监听权限",
                            "允许通知使用权后，本机播放与暂停时才能自动切换耳机。", StatusSummary.PrimaryAction.GRANT_NOTIFICATION_ACCESS);
                }
                boolean disconnected = audio != null && audio.a2dpState == SamsungAudioSnapshot.ConnectionState.DISCONNECTED;
                String route = disconnected ? "等待本机播放" : "音源未确认";
                return new StatusSummary(StatusSummary.Level.ATTENTION, "Smart Router · " + route,
                        "当前暂不可读取电量与降噪；本机播放时会自动连上耳机，暂停后自动交给其他设备。",
                        disconnected ? StatusSummary.PrimaryAction.MANUAL_HANDOFF : StatusSummary.PrimaryAction.MANUAL_YIELD);
            }
            if (bridgeRequired) {
                return new StatusSummary(
                        StatusSummary.Level.UNAVAILABLE,
                        "此设备需要额外的兼容设置",
                        "当前系统暂不支持直接连接耳机控制，请先查看兼容方案说明。",
                        StatusSummary.PrimaryAction.PREPARE_BRIDGE);
            }
            String desc = session.controlDescription.isEmpty() ? "正在连接耳机…" : session.controlDescription;
            return new StatusSummary(
                    StatusSummary.Level.UNAVAILABLE,
                    desc,
                    "正在与耳机建立连接，通常几秒内完成。",
                    StatusSummary.PrimaryAction.OPEN_APP);
        }

        if (session.mode == SessionMode.AUTO_HANDOFF) {
            if (!hasNotificationPermission) {
                return new StatusSummary(
                        StatusSummary.Level.ATTENTION,
                        "自动交接需要媒体监听权限",
                        "耳机已连接，可查看电量和切降噪；允许通知使用权后即可随播放自动切换设备。",
                        StatusSummary.PrimaryAction.GRANT_NOTIFICATION_ACCESS);
            }
            if (session.smartRouter) {
                return new StatusSummary(StatusSummary.Level.NORMAL, "Smart Router · " + session.audioSource.label,
                        session.handoffNotice.isEmpty() ? "本机播放时连接耳机，空闲后让出音频。也可以从侧边栏手动切换。" : session.handoffNotice,
                        session.canRequestManualRoute ? StatusSummary.PrimaryAction.MANUAL_HANDOFF : StatusSummary.PrimaryAction.NONE);
            }
            if (!session.handoffNotice.isEmpty()) {
                return new StatusSummary(
                        StatusSummary.Level.ATTENTION,
                        session.handoffNotice,
                        "当前声音尚未切到这副耳机，可点下方按钮切到本机。",
                        StatusSummary.PrimaryAction.MANUAL_HANDOFF);
            }
            if (session.audioYielded && (audio == null || audio.a2dpState == SamsungAudioSnapshot.ConnectionState.DISCONNECTED)) {
                return new StatusSummary(
                        StatusSummary.Level.NORMAL,
                        "已让出给其他设备",
                        "本机开始播放时会自动切回，也可以随时手动切到本机。",
                        StatusSummary.PrimaryAction.MANUAL_HANDOFF);
            }
            if (session.audioYieldPending || session.audioYielded) {
                return new StatusSummary(
                        StatusSummary.Level.ATTENTION,
                        "正在交给其他设备…",
                        "等待系统释放蓝牙音频，稍等片刻即可。",
                        StatusSummary.PrimaryAction.MANUAL_HANDOFF);
            }
            if (session.audioSource != SessionStatus.AudioSource.LOCAL) {
                return new StatusSummary(
                        StatusSummary.Level.ATTENTION,
                        session.audioSource.label,
                        "耳机已连接；如果声音没有从这副耳机出来，可以手动切到本机。",
                        StatusSummary.PrimaryAction.MANUAL_HANDOFF);
            }
            return new StatusSummary(
                    StatusSummary.Level.NORMAL,
                    "声音在本机",
                    "耳机已连接。本机开始播放时会自动切过来，暂停一会儿后会交回其他设备。",
                    StatusSummary.PrimaryAction.NONE);
        }

        boolean a2dpConnected = audio != null && audio.a2dpState == SamsungAudioSnapshot.ConnectionState.CONNECTED;
        String headline = session.audioSource == SessionStatus.AudioSource.UNKNOWN ? "已连接" : "已连接 · " + session.audioSource.label;
        String detail = a2dpConnected
                ? "当前可查看电量和调整降噪，自动切换设备已关闭。"
                : "耳机已连接，可调整降噪；当前不干扰其他设备播放。";
        return new StatusSummary(
                StatusSummary.Level.NORMAL,
                headline,
                detail,
                StatusSummary.PrimaryAction.NONE);
    }

    /** Formats battery and listening mode line for the persistent notification. Empty when disconnected. */
    public static String formatNotificationTelemetry(
            SessionStatus session,
            EarbudSnapshot earbud,
            String pendingModeLabel) {
        if (session == null || !session.serviceRunning || !session.channelReady) {
            return "";
        }
        if (earbud == null || !earbud.ready) {
            return "";
        }
        boolean hasAnyBattery = earbud.leftBattery != null
                || earbud.rightBattery != null
                || earbud.caseBattery != null;
        String modePart = formatModePart(earbud, pendingModeLabel);
        if (!hasAnyBattery) {
            return modePart;
        }
        String batteryPart = "左 " + batteryText(earbud.leftBattery)
                + " · 右 " + batteryText(earbud.rightBattery)
                + " · 盒 " + batteryText(earbud.caseBattery);
        return modePart.isEmpty() ? batteryPart : batteryPart + " · " + modePart;
    }

    private static String formatModePart(EarbudSnapshot earbud, String pendingModeLabel) {
        if (pendingModeLabel != null && !pendingModeLabel.isEmpty()) {
            return "切换中：" + pendingModeLabel;
        }
        Integer mode = earbud.value(EarbudCommands.LISTENING_MODE);
        if (mode == null) {
            return "";
        }
        String name = modeDisplayName(mode);
        return name.isEmpty() ? "" : "模式：" + name;
    }

    public static String modeDisplayName(int mode) {
        if (mode == EarbudCommands.MODE_OFF) return "关闭";
        if (mode == EarbudCommands.MODE_ANC) return "降噪";
        if (mode == EarbudCommands.MODE_TRANSPARENCY) return "通透";
        if (mode == EarbudCommands.MODE_ADAPTIVE) return "自适应";
        return "";
    }

    private static String batteryText(Integer value) {
        return value == null ? "--" : value + "%";
    }

    /** Selects at most 3 notification actions following the agreed slot policy. */
    public static List<StatusSummary.NotificationAction> selectNotificationActions(
            StatusSummary summary,
            SessionStatus session,
            EarbudSnapshot earbud) {
        if (summary == null) {
            return StatusSummary.emptyActions();
        }
        boolean channelReady = session != null && session.serviceRunning && session.channelReady;
        if (!channelReady || earbud == null || !earbud.ready) {
            if (!summary.hasPrimaryAction()) {
                return StatusSummary.emptyActions();
            }
            return Collections.singletonList(StatusSummary.NotificationAction.primary(summary.primaryAction));
        }

        List<StatusSummary.NotificationAction> actions = new ArrayList<>(3);
        if (earbud.supportsListeningMode(EarbudCommands.MODE_TRANSPARENCY)) {
            actions.add(StatusSummary.NotificationAction.mode("通透", EarbudCommands.MODE_TRANSPARENCY));
        }
        if (earbud.supportsListeningMode(EarbudCommands.MODE_ANC)) {
            actions.add(StatusSummary.NotificationAction.mode("降噪", EarbudCommands.MODE_ANC));
        }

        if (actions.size() < 3 && (summary.level == StatusSummary.Level.ATTENTION || session.canRequestManualRoute) && summary.hasPrimaryAction()) {
            actions.add(StatusSummary.NotificationAction.primary(summary.primaryAction));
            return Collections.unmodifiableList(actions);
        }

        if (actions.size() < 3) {
            if (earbud.supportsListeningMode(EarbudCommands.MODE_ADAPTIVE)) {
                actions.add(StatusSummary.NotificationAction.mode("自适应", EarbudCommands.MODE_ADAPTIVE));
            } else if (earbud.supportsListeningMode(EarbudCommands.MODE_OFF)) {
                actions.add(StatusSummary.NotificationAction.mode("关闭", EarbudCommands.MODE_OFF));
            }
        }
        return Collections.unmodifiableList(actions);
    }
}
