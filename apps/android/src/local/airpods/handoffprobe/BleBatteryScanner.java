package local.airpods.handoffprobe;

import android.Manifest;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothManager;
import android.bluetooth.le.BluetoothLeScanner;
import android.bluetooth.le.ScanCallback;
import android.bluetooth.le.ScanFilter;
import android.bluetooth.le.ScanRecord;
import android.bluetooth.le.ScanResult;
import android.bluetooth.le.ScanSettings;
import android.content.Context;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.SystemClock;
import java.util.Collections;
import java.util.List;

/**
 * Foreground-only on-demand BLE scanner for approximate AirPods battery fallback (N05).
 *
 * <p>Uses software filtering by default to avoid HyperOS offloaded-filter drops (CAPod #603),
 * stops immediately when the UI leaves foreground, and never unlocks AACP controls or handoff.</p>
 */
final class BleBatteryScanner {
    interface Listener {
        void onBleBatteryUpdated(BleBatteryPolicy.Snapshot snapshot);
    }

    private final Context context;
    private final BleBatteryPolicy policy = new BleBatteryPolicy();
    private final Listener listener;
    private BluetoothLeScanner scanner;
    private boolean scanning;
    private boolean softwareFilter = true;

    private final ScanCallback callback = new ScanCallback() {
        @Override public void onScanResult(int callbackType, ScanResult result) {
            handleResult(result);
        }

        @Override public void onBatchScanResults(List<ScanResult> results) {
            if (results == null) return;
            for (ScanResult result : results) handleResult(result);
        }
    };

    BleBatteryScanner(Context context, Listener listener) {
        this.context = context.getApplicationContext();
        this.listener = listener;
    }

    void setEnabled(boolean enabled) {
        policy.setEnabled(enabled);
        if (!enabled) stop();
    }

    void setSoftwareFilter(boolean softwareFilter) {
        if (this.softwareFilter == softwareFilter) return;
        this.softwareFilter = softwareFilter;
        if (scanning) {
            stop();
            start();
        }
    }

    void setTarget(String address, AirPodsModels.Model knownModel) {
        policy.setTarget(address, BleBatteryParser.productIdForModel(knownModel));
    }

    boolean hasPermission() {
        return Build.VERSION.SDK_INT < 31
                || context.checkSelfPermission(Manifest.permission.BLUETOOTH_SCAN) == PackageManager.PERMISSION_GRANTED;
    }

    BleBatteryPolicy.Snapshot snapshot(String address) {
        policy.setPermissionGranted(hasPermission());
        return policy.snapshot(address, SystemClock.elapsedRealtime());
    }

    void start() {
        boolean granted = hasPermission();
        policy.setPermissionGranted(granted);
        if (!granted || scanning) return;
        BluetoothManager manager = context.getSystemService(BluetoothManager.class);
        BluetoothAdapter adapter = manager == null ? null : manager.getAdapter();
        if (adapter == null || !adapter.isEnabled()) return;
        BluetoothLeScanner leScanner = adapter.getBluetoothLeScanner();
        if (leScanner == null) return;
        try {
            ScanSettings settings = new ScanSettings.Builder()
                    .setScanMode(ScanSettings.SCAN_MODE_LOW_POWER)
                    .build();
            if (softwareFilter) {
                leScanner.startScan(Collections.<ScanFilter>emptyList(), settings, callback);
            } else {
                ScanFilter apple = new ScanFilter.Builder()
                        .setManufacturerData(BleBatteryParser.APPLE_COMPANY_ID, new byte[0])
                        .build();
                leScanner.startScan(Collections.singletonList(apple), settings, callback);
            }
            scanner = leScanner;
            scanning = true;
        } catch (SecurityException | IllegalStateException ignored) {
            scanning = false;
            scanner = null;
        }
    }

    void stop() {
        if (!scanning) return;
        scanning = false;
        BluetoothLeScanner active = scanner;
        scanner = null;
        if (active != null) {
            try { active.stopScan(callback); }
            catch (SecurityException | IllegalStateException ignored) {}
        }
    }

    private void handleResult(ScanResult result) {
        if (result == null || result.getDevice() == null) return;
        ScanRecord record = result.getScanRecord();
        if (record == null) return;
        byte[] data = record.getManufacturerSpecificData(BleBatteryParser.APPLE_COMPANY_ID);
        if (data == null) return;
        BleBatteryParser.Reading reading = BleBatteryParser.parseManufacturerData(data);
        if (reading == null) return;
        long now = SystemClock.elapsedRealtime();
        policy.observe(result.getDevice().getAddress(), reading, now);
        if (listener != null) {
            listener.onBleBatteryUpdated(policy.snapshot(result.getDevice().getAddress(), now));
        }
    }
}
