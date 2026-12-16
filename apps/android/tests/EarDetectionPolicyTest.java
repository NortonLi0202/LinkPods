package local.airpods.handoffprobe;

/** Host tests for EarDetectionPolicy parsing and anti-misfire pause/resume rules. */
public final class EarDetectionPolicyTest {
    private static void expect(boolean ok, String message) {
        if (!ok) throw new AssertionError(message);
    }

    private static byte[] report(int primary, int secondary) {
        return new byte[]{4, 0, 4, 0, 6, 0, (byte) primary, (byte) secondary};
    }

    public static void main(String[] args) {
        // 1. Packet parsing (normal, repeated header, invalid states/lengths).
        int[] parsed = EarDetectionPolicy.parse(report(0, 0));
        expect(parsed != null && parsed[0] == 0 && parsed[1] == 0, "valid both-in-ear report parsed");
        byte[] repeated = new byte[]{4, 0, 4, 0, 4, 0, 4, 0, 6, 0, 1, 2};
        int[] nested = EarDetectionPolicy.parse(repeated);
        expect(nested != null && nested[0] == 1 && nested[1] == 2, "repeated AACP header normalized");
        expect(EarDetectionPolicy.parse(new byte[]{4, 0, 4, 0, 6, 0, 0}) == null, "truncated ear report rejected");
        expect(EarDetectionPolicy.parse(report(4, 0)) == null, "out-of-range ear state rejected");

        // 2. Worn semantics: single bud in ear while the other is in case counts as worn.
        expect(EarDetectionPolicy.isWorn(0, 0), "both in ear is worn");
        expect(!EarDetectionPolicy.isWorn(0, 1), "one removed outside case pauses");
        expect(EarDetectionPolicy.isWorn(0, 2), "single bud in ear with other in case stays worn");
        expect(!EarDetectionPolicy.isWorn(1, 2), "removed bud with other in case is not worn");

        // 3. Initial baseline never pauses or resumes.
        EarDetectionPolicy policy = new EarDetectionPolicy();
        expect(policy.onReport(1, 1, true, true, true, 1000) == EarDetectionPolicy.Action.NONE,
            "initial out-of-ear baseline must not pause");
        expect(policy.onReport(0, 0, true, false, true, 2000) == EarDetectionPolicy.Action.NONE,
            "putting buds in without prior ear-detection pause must not auto-play");

        // 4. Remove while playing -> PAUSE; re-insert within threshold -> RESUME.
        expect(policy.onReport(1, 0, true, true, true, 3000) == EarDetectionPolicy.Action.PAUSE,
            "removing one bud while playing triggers PAUSE");
        expect(policy.isPausedByEarDetection(), "records that ear detection paused media");
        expect(policy.onReport(0, 0, true, false, true, 3000 + EarDetectionPolicy.AUTO_PLAY_THRESHOLD_MS)
                == EarDetectionPolicy.Action.RESUME,
            "re-inserting at exact threshold triggers RESUME");
        expect(!policy.isPausedByEarDetection(), "resume clears ear-detection pause state");

        // 5. Re-insert after threshold -> NONE (no surprise auto-play).
        expect(policy.onReport(1, 1, true, true, true, 100_000) == EarDetectionPolicy.Action.PAUSE,
            "second removal pauses");
        expect(policy.onReport(0, 0, true, false, true, 100_000 + EarDetectionPolicy.AUTO_PLAY_THRESHOLD_MS + 1)
                == EarDetectionPolicy.Action.NONE,
            "re-inserting past threshold must not auto-play");

        // 6. User-paused media must never auto-resume on re-insert.
        expect(policy.onReport(1, 1, true, false, true, 200_000) == EarDetectionPolicy.Action.NONE,
            "removing while already paused does not pause");
        expect(policy.onReport(0, 0, true, false, true, 205_000) == EarDetectionPolicy.Action.NONE,
            "re-inserting after user pause must not auto-resume");

        // 7. Disabled feature or disallowed control (e.g. CONTROL_ONLY / in-call / yielded) stays NONE.
        expect(policy.onReport(1, 1, false, true, true, 210_000) == EarDetectionPolicy.Action.NONE,
            "disabled toggle never pauses");
        policy.reset();
        expect(policy.onReport(0, 0, true, true, false, 220_000) == EarDetectionPolicy.Action.NONE, "baseline");
        expect(policy.onReport(1, 1, true, true, false, 221_000) == EarDetectionPolicy.Action.NONE,
            "disallowed media control never pauses");

        // 8. Manual playback clears ear-detection pause marker; reset clears state.
        policy.reset();
        policy.onReport(0, 0, true, true, true, 300_000);
        expect(policy.onReport(1, 1, true, true, true, 301_000) == EarDetectionPolicy.Action.PAUSE, "paused");
        policy.onExternalPlaybackStarted();
        expect(policy.onReport(0, 0, true, false, true, 302_000) == EarDetectionPolicy.Action.NONE,
            "manual playback invalidates pending auto-resume");

        System.out.println("PASS: ear detection parsing and anti-misfire pause/resume policy");
    }
}
