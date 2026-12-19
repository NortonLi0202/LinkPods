package local.airpods.handoffprobe;

/** Host checks for the UI's unknown/pending safety boundary. */
public final class EarbudUiPolicyTest {
    private static void expect(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }
    public static void main(String[] args) {
        ConnectionPolicy.Snapshot bridge = new ConnectionPolicy.Snapshot("A", ConnectionPolicy.Phase.BRIDGE_READY, "", true);
        expect(EarbudUiPolicy.bridgeStatus(bridge).contains("正在使用"), "ready bridge supersedes previous failure");
        SessionStatus auto = new SessionStatus("A", SessionMode.AUTO_HANDOFF, true, true, "", "");
        expect(EarbudUiPolicy.setupHint(bridge, auto, true, false, true).contains("待命"), "fallback is dormant when ready");
        expect(EarbudUiPolicy.setupHint(bridge, auto, true, true, true).contains("仅同步"), "sync only overrides fallback");
        expect(EarbudUiPolicy.setupHint(bridge, auto, false, false, false).contains("通知使用权"), "missing permission");
        ConnectionPolicy.Snapshot io = new ConnectionPolicy.Snapshot("A", ConnectionPolicy.Phase.FAILED, "", false);
        expect(EarbudUiPolicy.bridgeStatus(io).contains("未确认"), "ordinary failure is inconclusive");
        expect(EarbudUiPolicy.setupHint(io, null, false, false, false).contains("重试"), "retry ordinary failure");
        expect(!EarbudUiPolicy.canWrite(false, 2, false), "disconnected observations cannot enable writes");
        expect(!EarbudUiPolicy.canWrite(true, null, false), "unknown settings cannot enable writes");
        expect(!EarbudUiPolicy.canWrite(true, 2, true), "pending commands cannot be resubmitted");
        expect(EarbudUiPolicy.canWrite(true, 2, false), "live observed setting is writable");
        expect(EarbudUiPolicy.nearestSegment(-100, 300, 3) == 0, "left drag clamps to first mode");
        expect(EarbudUiPolicy.nearestSegment(149, 300, 3) == 1, "middle drag chooses middle mode");
        expect(EarbudUiPolicy.nearestSegment(400, 300, 3) == 2, "right drag clamps to last mode");
        expect(EarbudUiPolicy.nearestSegment(0, 0, 3) == 0, "unlaid-out control is safe");
        expect(EarbudUiPolicy.arrowTarget(-1, 3, true) == 0, "unlisted observation: left picks the first mode");
        expect(EarbudUiPolicy.arrowTarget(-1, 3, false) == 2, "unlisted observation: right picks the last mode");
        expect(EarbudUiPolicy.arrowTarget(1, 3, true) == 0, "observed middle mode: left steps down");
        expect(EarbudUiPolicy.arrowTarget(1, 3, false) == 2, "observed middle mode: right steps up");
        expect(EarbudUiPolicy.arrowTarget(0, 3, true) == 0, "left stays inside the first mode");
        expect(EarbudUiPolicy.arrowTarget(2, 3, false) == 2, "right stays inside the last mode");
        expect(EarbudUiPolicy.arrowTarget(-1, 0, false) == 0, "empty selector stays safe");
        int[] modes = {EarbudCommands.MODE_TRANSPARENCY, EarbudCommands.MODE_ANC};
        String[] names = {"通透", "降噪"};
        expect("尚未读取".equals(EarbudUiPolicy.listeningModeLabel(null, modes, names)),
            "unknown observation is not rendered as a selectable mode");
        expect("通透".equals(EarbudUiPolicy.listeningModeLabel(EarbudCommands.MODE_TRANSPARENCY, modes, names)),
            "observed selectable mode keeps its label");
        expect("未知或不支持的模式".equals(EarbudUiPolicy.listeningModeLabel(EarbudCommands.MODE_ADAPTIVE, modes, names)),
            "mode outside the capability list is reported as unsupported, not as the first option");
        System.out.println("PASS: UI disables unknown/pending/disconnected writes, clamps mode drags and targets arrow keys");
    }
}
