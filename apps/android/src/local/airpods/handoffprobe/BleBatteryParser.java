package local.airpods.handoffprobe;

/**
 * Pure parser for Apple Continuity Proximity Pairing BLE manufacturer payloads (Company ID 0x004C).
 *
 * <p>Provides approximate 10%-step battery readings only. Never unlocks AACP controls or handoff.</p>
 */
public final class BleBatteryParser {
    public static final int APPLE_COMPANY_ID = 0x004C;
    private static final int TYPE_PROXIMITY_PAIRING = 0x07;
    private static final int PROXIMITY_LENGTH = 0x19;

    public static final class Reading {
        public final int modelId;
        public final Integer left;
        public final Integer right;
        public final Integer caseBattery;
        public final boolean leftCharging;
        public final boolean rightCharging;
        public final boolean caseCharging;

        public Reading(int modelId, Integer left, Integer right, Integer caseBattery,
                       boolean leftCharging, boolean rightCharging, boolean caseCharging) {
            this.modelId = modelId;
            this.left = left;
            this.right = right;
            this.caseBattery = caseBattery;
            this.leftCharging = leftCharging;
            this.rightCharging = rightCharging;
            this.caseCharging = caseCharging;
        }

        public boolean hasAnyBattery() {
            return left != null || right != null || caseBattery != null;
        }
    }

    private BleBatteryParser() {}

    /** Parse the first valid Proximity Pairing (0x07, len 0x19) TLV inside 0x004C manufacturer data. */
    public static Reading parseManufacturerData(byte[] data) {
        if (data == null || data.length < 10) return null;
        int offset = 0;
        while (offset + 2 <= data.length) {
            int type = data[offset] & 0xFF;
            int length = data[offset + 1] & 0xFF;
            int valueStart = offset + 2;
            if (length <= 0 || valueStart + length > data.length) {
                // Some stacks deliver truncated tail after the 10-byte cleartext prefix of 0x07 0x19.
                if (type == TYPE_PROXIMITY_PAIRING && length == PROXIMITY_LENGTH && data.length - offset >= 10) {
                    return decodeProximity(data, offset);
                }
                return null;
            }
            if (type == TYPE_PROXIMITY_PAIRING && length == PROXIMITY_LENGTH) {
                return decodeProximity(data, offset);
            }
            offset = valueStart + length;
        }
        return null;
    }

    private static Reading decodeProximity(byte[] data, int off) {
        // Layout: [0]=0x07, [1]=0x19, [2]=prefix, [3..4]=modelId (BE), [5]=status,
        // [6]=bud batteries (lo/hi nibbles), [7]=case battery (lo) + charge flags (hi).
        int modelId = ((data[off + 3] & 0xFF) << 8) | (data[off + 4] & 0xFF);
        int status = data[off + 5] & 0xFF;
        boolean flipped = (status & 0x20) == 0;
        int buds = data[off + 6] & 0xFF;
        int caseAndFlags = data[off + 7] & 0xFF;

        int rawPrimary = buds & 0x0F;
        int rawSecondary = (buds >>> 4) & 0x0F;
        int rawCase = caseAndFlags & 0x0F;
        int flags = (caseAndFlags >>> 4) & 0x0F;

        Integer left = decodeNibble(flipped ? rawPrimary : rawSecondary);
        Integer right = decodeNibble(flipped ? rawSecondary : rawPrimary);
        Integer caseBattery = decodeNibble(rawCase);

        boolean primaryCharging = (flags & 0x01) != 0;
        boolean secondaryCharging = (flags & 0x02) != 0;
        boolean leftCharging = flipped ? primaryCharging : secondaryCharging;
        boolean rightCharging = flipped ? secondaryCharging : primaryCharging;
        boolean caseCharging = (flags & 0x04) != 0;

        Reading reading = new Reading(modelId, left, right, caseBattery, leftCharging, rightCharging, caseCharging);
        return reading.hasAnyBattery() ? reading : null;
    }

    private static Integer decodeNibble(int nibble) {
        if (nibble < 0 || nibble > 10) return null;
        return Integer.valueOf(nibble * 10);
    }

    /** Map known AirPodsModels id to Apple Continuity 16-bit product ID, or 0 if unknown. */
    public static int productIdForModel(AirPodsModels.Model model) {
        if (model == null) return 0;
        switch (model.id) {
            case "airpods1": return 0x0220;
            case "airpods2": return 0x0F20;
            case "airpods3": return 0x1320;
            case "airpods4": return 0x1920;
            case "airpods4anc": return 0x1B20;
            case "pro1": return 0x0E20;
            case "pro2-lightning": return 0x1420;
            case "pro2-usbc": return 0x2420;
            case "pro3": return 0x2720;
            default: return 0;
        }
    }
}
