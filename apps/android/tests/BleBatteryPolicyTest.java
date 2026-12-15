package local.airpods.handoffprobe;

/** Host tests for N05 BLE battery parsing, attribution, ambiguity, target switch, and staleness. */
public final class BleBatteryPolicyTest {
    private static final String TARGET = "AA:BB:CC:DD:EE:01";
    private static final String OTHER_TARGET = "AA:BB:CC:DD:EE:02";
    private static final String RPA_1 = "41:22:33:44:55:01";
    private static final String RPA_2 = "41:22:33:44:55:02";

    private static void expect(boolean ok, String message) {
        if (!ok) throw new AssertionError(message);
    }

    private static byte[] proximityPayload(int modelId, int status, int leftNibble, int rightNibble,
                                           int caseNibble, int chargeFlags) {
        boolean flipped = (status & 0x20) == 0;
        int primary = flipped ? leftNibble : rightNibble;
        int secondary = flipped ? rightNibble : leftNibble;
        byte[] payload = new byte[27];
        payload[0] = 0x07;
        payload[1] = 0x19;
        payload[2] = 0x01;
        payload[3] = (byte) ((modelId >>> 8) & 0xFF);
        payload[4] = (byte) (modelId & 0xFF);
        payload[5] = (byte) status;
        payload[6] = (byte) (((secondary & 0x0F) << 4) | (primary & 0x0F));
        payload[7] = (byte) (((chargeFlags & 0x0F) << 4) | (caseNibble & 0x0F));
        return payload;
    }

    public static void main(String[] args) {
        // 1. Parser: flipped=true (status bit5=0), left=80%, right=90%, case=60%, left+case charging.
        byte[] normal = proximityPayload(0x2720, 0x00, 8, 9, 6, 0x05);
        BleBatteryParser.Reading r1 = BleBatteryParser.parseManufacturerData(normal);
        expect(r1 != null && r1.modelId == 0x2720 && r1.left == 80 && r1.right == 90 && r1.caseBattery == 60
                && r1.leftCharging && !r1.rightCharging && r1.caseCharging,
            "normal proximity frame decodes model, 10%-step batteries, and charging bits");

        // 2. Parser: flipped=false (status bit5=1), disconnected case (0xF -> null).
        byte[] swapped = proximityPayload(0x2420, 0x20, 5, 10, 0x0F, 0x02);
        BleBatteryParser.Reading r2 = BleBatteryParser.parseManufacturerData(swapped);
        expect(r2 != null && r2.left == 50 && r2.right == 100 && r2.caseBattery == null
                && r2.leftCharging && !r2.rightCharging && !r2.caseCharging,
            "swapped status bit flips left/right nibbles and maps 0xF to null");

        // 3. Parser: prefixed TLV + invalid/truncated frames.
        byte[] combined = new byte[4 + normal.length];
        combined[0] = 0x10; combined[1] = 0x02; combined[2] = 0x01; combined[3] = 0x02;
        System.arraycopy(normal, 0, combined, 4, normal.length);
        BleBatteryParser.Reading r3 = BleBatteryParser.parseManufacturerData(combined);
        expect(r3 != null && r3.left == 80 && r3.right == 90, "TLV scan skips preceding Continuity messages");
        expect(BleBatteryParser.parseManufacturerData(new byte[]{0x07, 0x19, 0x01}) == null,
            "truncated proximity frame rejected");
        expect(BleBatteryParser.parseManufacturerData(proximityPayload(0x2720, 0x00, 0x0F, 0x0F, 0x0F, 0)) == null,
            "all-disconnected battery nibbles produce null reading");

        // 4. Policy: disabled / permission denied stay clean.
        BleBatteryPolicy policy = new BleBatteryPolicy();
        policy.setTarget(TARGET, 0x2720);
        expect(policy.snapshot(TARGET, 1000).status == BleBatteryPolicy.Status.DISABLED, "disabled by default");
        policy.setEnabled(true);
        expect(policy.snapshot(TARGET, 1000).status == BleBatteryPolicy.Status.PERMISSION_DENIED,
            "missing scan permission reports PERMISSION_DENIED");
        policy.observe(RPA_1, r1, 1000);
        expect(!policy.snapshot(TARGET, 1000).hasReading(), "permission-denied policy ignores observations");

        // 5. Policy: single matching AirPods reading attributed cleanly.
        policy.setPermissionGranted(true);
        policy.observe(RPA_1, r1, 2000);
        BleBatteryPolicy.Snapshot single = policy.snapshot(TARGET, 2500);
        expect(single.hasReading() && single.left == 80 && single.right == 90 && single.caseBattery == 60,
            "single matching broadcast attributes to target");

        // 6. Policy: second nearby same-model AirPods triggers AMBIGUOUS and clears cached reading.
        BleBatteryParser.Reading otherSameModel = BleBatteryParser.parseManufacturerData(
                proximityPayload(0x2720, 0x00, 3, 4, 5, 0));
        policy.observe(RPA_2, otherSameModel, 3000);
        BleBatteryPolicy.Snapshot ambiguous = policy.snapshot(TARGET, 3500);
        expect(ambiguous.status == BleBatteryPolicy.Status.AMBIGUOUS && !ambiguous.hasReading()
                && ambiguous.left == null,
            "multiple same-model broadcasts must report AMBIGUOUS and never pick one by RSSI");

        // 7. Policy: direct target address match overrides ambiguity.
        policy.observe(TARGET, r1, 4000);
        BleBatteryPolicy.Snapshot direct = policy.snapshot(TARGET, 4500);
        expect(direct.hasReading() && direct.left == 80, "exact target address attribution stays valid");

        // 8. Policy: staleness expires after STALE_MS.
        BleBatteryPolicy.Snapshot stale = policy.snapshot(TARGET, 4000 + BleBatteryPolicy.STALE_MS + 1);
        expect(stale.status == BleBatteryPolicy.Status.STALE && !stale.hasReading(),
            "expired BLE reading becomes STALE and hides old percentages");

        // 9. Policy: target switch clears prior target data immediately.
        policy.observe(RPA_1, r1, 50_000);
        expect(policy.snapshot(TARGET, 50_500).hasReading(), "fresh reading present before target switch");
        policy.setTarget(OTHER_TARGET, 0x2420);
        BleBatteryPolicy.Snapshot switched = policy.snapshot(OTHER_TARGET, 50_600);
        expect(switched.status == BleBatteryPolicy.Status.SCANNING && !switched.hasReading(),
            "switching target clears previous target BLE readings");

        System.out.println("PASS: BLE battery parsing, attribution, ambiguity guard, target switch and staleness");
    }
}
