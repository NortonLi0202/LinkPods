package local.airpods.handoffprobe;

/**
 * Pure AACP ear-detection parser and opt-in media pause/resume policy.
 *
 * <p>Inspired by OPPO AirPodsMediaController's anti-misfire guards: only resumes media that
 * ear detection itself paused, suppresses auto-resume after {@link #AUTO_PLAY_THRESHOLD_MS},
 * and never triggers media actions on the initial baseline observation.</p>
 */
public final class EarDetectionPolicy {
    public static final long AUTO_PLAY_THRESHOLD_MS = 60_000L;
    public static final int STATE_IN_EAR = 0x00;
    public static final int STATE_OUT_OF_EAR = 0x01;
    public static final int STATE_IN_CASE = 0x02;
    public static final int STATE_OUT_OF_CASE = 0x03;

    public enum Action { NONE, PAUSE, RESUME }

    private Boolean lastWorn;
    private boolean pausedByEarDetection;
    private long removedAtMs;

    /** Parse AACP ear-detection report (04 00 04 00 06 00 primary secondary). */
    public static int[] parse(byte[] rawPacket) {
        byte[] packet = AapPackets.normalize(rawPacket);
        if (packet == null || packet.length != 8
                || packet[0] != 4 || packet[1] != 0 || packet[2] != 4 || packet[3] != 0
                || packet[4] != 6 || packet[5] != 0) {
            return null;
        }
        int primary = packet[6] & 0xFF;
        int secondary = packet[7] & 0xFF;
        if (primary > STATE_OUT_OF_CASE || secondary > STATE_OUT_OF_CASE) {
            return null;
        }
        return new int[]{primary, secondary};
    }

    /** Single bud in ear while the other is in the case counts as worn; otherwise both must be in ear. */
    public static boolean isWorn(int primary, int secondary) {
        boolean primaryInEar = primary == STATE_IN_EAR;
        boolean secondaryInEar = secondary == STATE_IN_EAR;
        if (primary == STATE_IN_CASE || secondary == STATE_IN_CASE) {
            return primaryInEar || secondaryInEar;
        }
        return primaryInEar && secondaryInEar;
    }

    public synchronized Action onReport(int primary, int secondary, boolean featureEnabled,
                                        boolean playbackActive, boolean allowMediaControl, long nowMs) {
        boolean worn = isWorn(primary, secondary);
        if (lastWorn == null) {
            lastWorn = worn;
            return Action.NONE;
        }
        if (lastWorn.booleanValue() == worn) {
            return Action.NONE;
        }
        lastWorn = worn;
        if (!worn) {
            removedAtMs = nowMs;
            if (featureEnabled && allowMediaControl && playbackActive) {
                pausedByEarDetection = true;
                return Action.PAUSE;
            }
            pausedByEarDetection = false;
            return Action.NONE;
        }
        boolean shouldResume = featureEnabled && allowMediaControl && pausedByEarDetection
                && !playbackActive && nowMs >= removedAtMs && (nowMs - removedAtMs) <= AUTO_PLAY_THRESHOLD_MS;
        pausedByEarDetection = false;
        return shouldResume ? Action.RESUME : Action.NONE;
    }

    public synchronized void onExternalPlaybackStarted() {
        pausedByEarDetection = false;
    }

    public synchronized boolean isPausedByEarDetection() {
        return pausedByEarDetection;
    }

    public synchronized Boolean wornState() {
        return lastWorn;
    }

    public synchronized void reset() {
        lastWorn = null;
        pausedByEarDetection = false;
        removedAtMs = 0L;
    }
}
