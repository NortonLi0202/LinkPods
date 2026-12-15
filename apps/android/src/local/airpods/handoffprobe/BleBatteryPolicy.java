package local.airpods.handoffprobe;

import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;

/**
 * Pure attribution, ambiguity, and staleness policy for foreground BLE battery fallback (N05).
 *
 * <p>Never picks the strongest RSSI among multiple nearby AirPods; ambiguous or stale readings
 * are explicitly discarded so unrelated devices cannot pollute the selected target.</p>
 */
public final class BleBatteryPolicy {
    public static final long AMBIGUITY_WINDOW_MS = 15_000L;
    public static final long STALE_MS = 30_000L;

    public enum Status {
        DISABLED,
        PERMISSION_DENIED,
        SCANNING,
        AVAILABLE,
        AMBIGUOUS,
        STALE
    }

    public static final class Snapshot {
        public final String targetAddress;
        public final Status status;
        public final Integer left;
        public final Integer right;
        public final Integer caseBattery;
        public final long updatedAtMs;

        Snapshot(String targetAddress, Status status, Integer left, Integer right, Integer caseBattery, long updatedAtMs) {
            this.targetAddress = targetAddress == null ? "" : targetAddress;
            this.status = status;
            this.left = left;
            this.right = right;
            this.caseBattery = caseBattery;
            this.updatedAtMs = updatedAtMs;
        }

        public boolean hasReading() {
            return status == Status.AVAILABLE && (left != null || right != null || caseBattery != null);
        }
    }

    private static final class Observation {
        final String sourceAddress;
        final BleBatteryParser.Reading reading;
        final long seenAtMs;

        Observation(String sourceAddress, BleBatteryParser.Reading reading, long seenAtMs) {
            this.sourceAddress = sourceAddress;
            this.reading = reading;
            this.seenAtMs = seenAtMs;
        }
    }

    private String targetAddress = "";
    private int expectedModelId;
    private boolean enabled;
    private boolean permissionGranted;
    private final Map<String, Observation> observations = new LinkedHashMap<>();
    private Observation lastAttributed;

    public synchronized void setEnabled(boolean enabled) {
        this.enabled = enabled;
        if (!enabled) clearObservations();
    }

    public synchronized void setPermissionGranted(boolean granted) {
        this.permissionGranted = granted;
        if (!granted) clearObservations();
    }

    public synchronized void setTarget(String address, int expectedModelId) {
        String normalized = normalize(address);
        if (!targetAddress.equals(normalized)) {
            targetAddress = normalized;
            clearObservations();
        }
        this.expectedModelId = expectedModelId;
    }

    public synchronized void reset() {
        clearObservations();
    }

    private void clearObservations() {
        observations.clear();
        lastAttributed = null;
    }

    public synchronized void observe(String sourceAddress, BleBatteryParser.Reading reading, long nowMs) {
        if (!enabled || !permissionGranted || targetAddress.isEmpty() || reading == null || !reading.hasAnyBattery()) {
            return;
        }
        String source = normalize(sourceAddress);
        if (source.isEmpty()) return;
        prune(nowMs);
        observations.put(source, new Observation(source, reading, nowMs));

        Observation direct = observations.get(targetAddress);
        if (direct != null) {
            lastAttributed = direct;
            return;
        }
        Observation candidate = resolveSingleCandidate(nowMs);
        if (candidate != null) {
            lastAttributed = candidate;
        } else if (countMatchingSources(nowMs) > 1) {
            // Multiple nearby AirPods with unknown attribution: drop cached reading immediately.
            lastAttributed = null;
        }
    }

    public synchronized Snapshot snapshot(String address, long nowMs) {
        String normalized = normalize(address);
        if (!enabled) return new Snapshot(normalized, Status.DISABLED, null, null, null, 0L);
        if (!permissionGranted) return new Snapshot(normalized, Status.PERMISSION_DENIED, null, null, null, 0L);
        if (normalized.isEmpty() || !normalized.equals(targetAddress)) {
            return new Snapshot(normalized, Status.SCANNING, null, null, null, 0L);
        }
        prune(nowMs);

        Observation direct = observations.get(targetAddress);
        if (direct != null) {
            if (nowMs - direct.seenAtMs > STALE_MS) {
                return new Snapshot(targetAddress, Status.STALE, null, null, null, direct.seenAtMs);
            }
            return available(direct);
        }

        int candidates = countMatchingSources(nowMs);
        if (candidates > 1) {
            lastAttributed = null;
            return new Snapshot(targetAddress, Status.AMBIGUOUS, null, null, null, 0L);
        }

        Observation single = resolveSingleCandidate(nowMs);
        if (single != null) {
            lastAttributed = single;
            return available(single);
        }

        if (lastAttributed != null) {
            if (nowMs - lastAttributed.seenAtMs > STALE_MS) {
                return new Snapshot(targetAddress, Status.STALE, null, null, null, lastAttributed.seenAtMs);
            }
            return available(lastAttributed);
        }
        return new Snapshot(targetAddress, Status.SCANNING, null, null, null, 0L);
    }

    private Snapshot available(Observation obs) {
        return new Snapshot(
                targetAddress,
                Status.AVAILABLE,
                obs.reading.left,
                obs.reading.right,
                obs.reading.caseBattery,
                obs.seenAtMs);
    }

    private void prune(long nowMs) {
        Iterator<Map.Entry<String, Observation>> it = observations.entrySet().iterator();
        while (it.hasNext()) {
            if (nowMs - it.next().getValue().seenAtMs > AMBIGUITY_WINDOW_MS) {
                it.remove();
            }
        }
    }

    private int countMatchingSources(long nowMs) {
        int count = 0;
        for (Observation obs : observations.values()) {
            if (nowMs - obs.seenAtMs > AMBIGUITY_WINDOW_MS) continue;
            if (expectedModelId == 0 || obs.reading.modelId == expectedModelId) {
                count++;
            }
        }
        return count;
    }

    private Observation resolveSingleCandidate(long nowMs) {
        Observation match = null;
        for (Observation obs : observations.values()) {
            if (nowMs - obs.seenAtMs > AMBIGUITY_WINDOW_MS) continue;
            if (expectedModelId != 0 && obs.reading.modelId != expectedModelId) continue;
            if (match != null) return null;
            match = obs;
        }
        return match;
    }

    private static String normalize(String address) {
        return address == null ? "" : address.trim().toUpperCase(Locale.ROOT);
    }
}
