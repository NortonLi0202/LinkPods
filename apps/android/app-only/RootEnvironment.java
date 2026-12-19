package local.airpods.handoffprobe;

import android.content.Context;

/** App-only builds never probe for privileges or start a bridge. */
final class RootEnvironment {
    static final RootWorkQueue WORK = new RootWorkQueue();
    static final class Prepared {
        final String targetAddress;
        final String local = "", adapterId = "", diagnostic = "此安装包仅支持直连";
        final String missing = "此安装包不含兼容桥接";
        final boolean bridgeOwned = false, temporarySupported = false, temporaryAttempted = false;
        final BridgeRuntimeLease lease = null;
        final RootAccess.Result access = new RootAccess.Result(RootAccess.Status.UNSUPPORTED);

        Prepared(String target) { targetAddress = target; }
    }

    static Prepared prepare(Context context, String target, boolean enable, boolean allowTemporary) {
        return new Prepared(target);
    }

    static boolean acceptBridge(Prepared ignored) { return false; }
    static boolean bridgeUsable(Prepared ignored) { return false; }
    static boolean stopOwnedBridge(Prepared ignored) { return true; }
    static void queueBridgeStop(Prepared ignored) {}
    static void markBridgeStopping(Prepared ignored) {}
}
