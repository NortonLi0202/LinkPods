package local.airpods.handoffprobe;

/**
 * A2DP follows requested ownership. Once yielded, passive CONNECTED reconnects are torn down
 * until an explicit switch back (manual handoff, confirmed new playback or mode change).
 * Passive CONNECTING is not aborted in flight so Android/Samsung Bluetooth does not report a
 * 1->0 connection failure toast.
 */
final class AudioLinkPolicy {
    enum Action { NONE, CONNECT, DISCONNECT }
    private enum State { OBSERVING, LOCAL, YIELDED }
    private State intent = State.OBSERVING;
    private boolean pendingConnect;
    boolean isWanted() { return intent == State.LOCAL; }
    boolean isYielded() { return intent == State.YIELDED; }
    Action want(boolean active, int state) {
        if (active) {
            intent = State.LOCAL;
            pendingConnect = state != 1 && state != 2;
            return update(state);
        }
        intent = State.YIELDED;
        pendingConnect = false;
        return (state == 1 || state == 2) ? Action.DISCONNECT : Action.NONE;
    }
    void reset() {
        intent = State.OBSERVING;
        pendingConnect = false;
    }
    void clear() { reset(); }
    void clearPendingConnect() { pendingConnect = false; }
    Action update(int state) {
        if (isWanted()) {
            if (state == 1 || state == 2) {
                pendingConnect = false;
                return Action.NONE;
            }
            if (state == 0 && pendingConnect) {
                pendingConnect = false;
                return Action.CONNECT;
            }
            return Action.NONE;
        }
        if (isYielded() && state == 2) return Action.DISCONNECT;
        return Action.NONE;
    }
}
