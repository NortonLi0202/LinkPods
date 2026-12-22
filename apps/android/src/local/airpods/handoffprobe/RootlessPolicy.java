package local.airpods.handoffprobe;

/** Release links we acquired or confirmed as the output of local playback. */
final class RootlessPolicy {
    static final long CONNECT_WINDOW_MS = 6000L;
    static final long COOLDOWN_MS = 2000L;
    private long until, blockedUntil;
    private boolean acquired;

    boolean request(long now, boolean disconnected, boolean safe) {
        if (!safe || !disconnected || acquired || now < blockedUntil || now < until) return false;
        until = now + CONNECT_WINDOW_MS;
        blockedUntil = now + COOLDOWN_MS;
        return true;
    }

    long cooldownRemaining(long now) {
        return acquired || now < until ? 0 : Math.max(0L, blockedUntil - now);
    }

    void rejected() { until = 0; }

    void profile(long now, boolean connected) {
        if (!connected) {
            reset();
            blockedUntil = now + COOLDOWN_MS;
        } else if (until != 0) {
            acquired = now < until;
            until = 0;
        }
    }

    void onTargetPlayback() { acquired = true; }

    boolean release(long now, boolean idle, boolean safe) {
        if (!acquired || !idle || !safe) return false;
        acquired = false;
        blockedUntil = now + COOLDOWN_MS;
        return true;
    }

    void reset() { until = 0; acquired = false; }
}
