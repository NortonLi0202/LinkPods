package local.airpods.handoffprobe;

/** Pure state formatter for the LinkPods home-screen / One Hand Operation+ pop-up widget. */
public final class WidgetStatePolicy {
    public static final class WidgetState {
        public final String title;
        public final String badge;
        public final String detail;
        public final Integer activeListeningMode;
        public final boolean listeningReady;
        public final boolean routingEnabled;
        public final boolean keepLocalActive;
        public final String cycleButtonLabel;
        public final String keepLocalButtonLabel;

        public WidgetState(
                String title,
                String badge,
                String detail,
                Integer activeListeningMode,
                boolean listeningReady,
                boolean routingEnabled,
                boolean keepLocalActive,
                String cycleButtonLabel,
                String keepLocalButtonLabel) {
            this.title = title;
            this.badge = badge;
            this.detail = detail;
            this.activeListeningMode = activeListeningMode;
            this.listeningReady = listeningReady;
            this.routingEnabled = routingEnabled;
            this.keepLocalActive = keepLocalActive;
            this.cycleButtonLabel = cycleButtonLabel;
            this.keepLocalButtonLabel = keepLocalButtonLabel;
        }
    }

    private WidgetStatePolicy() {}

    public static WidgetState evaluate(
            SessionStatus session,
            EarbudSnapshot earbud,
            SamsungAudioSnapshot audio,
            boolean keepLocal,
            String pendingModeLabel) {
        String title = (earbud != null && earbud.model != null) ? earbud.model.name : "LinkPods";

        if (session == null || !session.serviceRunning) {
            return new WidgetState(
                    title,
                    "未连接",
                    "点击顶部打开 LinkPods 连接耳机",
                    null,
                    false,
                    false,
                    false,
                    "切换模式",
                    "保持本机");
        }

        boolean routingEnabled = session.mode.allowsRouting();
        boolean listeningReady = session.channelReady && earbud != null && earbud.ready;
        Integer currentMode = listeningReady ? earbud.value(EarbudCommands.LISTENING_MODE) : null;

        String badge;
        if (listeningReady) {
            if (pendingModeLabel != null && !pendingModeLabel.isEmpty()) {
                badge = "切换至" + pendingModeLabel + "…";
            } else if (currentMode != null) {
                badge = StatusSummaryPolicy.modeDisplayName(currentMode);
            } else {
                badge = "已连接";
            }
        } else if (routingEnabled && session.smartRouter) {
            badge = "Smart Router";
        } else {
            badge = "连接中";
        }

        String detail = formatDetail(session, earbud, audio, listeningReady, routingEnabled);
        String cycleLabel = formatCycleLabel(earbud, listeningReady, currentMode);
        boolean keepLocalActive = routingEnabled && (session.smartRouter || listeningReady) && keepLocal;
        String keepLocalLabel = keepLocalActive ? "保持本机 ✓" : "保持本机";

        return new WidgetState(
                title,
                badge,
                detail,
                currentMode,
                listeningReady,
                routingEnabled,
                keepLocalActive,
                cycleLabel,
                keepLocalLabel);
    }

    private static String formatDetail(
            SessionStatus session,
            EarbudSnapshot earbud,
            SamsungAudioSnapshot audio,
            boolean listeningReady,
            boolean routingEnabled) {
        if (listeningReady && earbud != null) {
            String battery = formatBattery(earbud);
            if (!battery.isEmpty()) return battery;
            return "控制通道已就绪，等待电量回报";
        }
        if (routingEnabled && session.smartRouter) {
            if (audio != null && audio.a2dpState == SamsungAudioSnapshot.ConnectionState.DISCONNECTED) {
                return "音频未在本机 · 点「切到本机」接回";
            }
            if (audio != null && SamsungAudioPolicy.isTargetOutputConfirmed(audio)) {
                return "蓝牙已连接 · 点「让出音频」释放";
            }
            return "Smart Router 已就绪";
        }
        return session.controlDescription.isEmpty() ? "正在建立耳机控制通道…" : session.controlDescription;
    }

    private static String formatBattery(EarbudSnapshot earbud) {
        StringBuilder sb = new StringBuilder();
        if (earbud.leftBattery != null) sb.append("左 ").append(earbud.leftBattery).append('%');
        if (earbud.rightBattery != null) {
            if (sb.length() > 0) sb.append("  ·  ");
            sb.append("右 ").append(earbud.rightBattery).append('%');
        }
        if (earbud.caseBattery != null) {
            if (sb.length() > 0) sb.append("  ·  ");
            sb.append("盒 ").append(earbud.caseBattery).append('%');
        }
        return sb.toString();
    }

    private static String formatCycleLabel(EarbudSnapshot earbud, boolean listeningReady, Integer currentMode) {
        if (!listeningReady || earbud == null) return "切换模式";
        if (Integer.valueOf(EarbudCommands.MODE_ADAPTIVE).equals(currentMode)) return "自适应 ✓";
        if (Integer.valueOf(EarbudCommands.MODE_OFF).equals(currentMode)) return "已关闭 ✓";
        return "切换模式";
    }
}
