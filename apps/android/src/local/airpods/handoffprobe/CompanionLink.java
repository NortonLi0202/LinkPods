package local.airpods.handoffprobe;

import android.app.Activity;
import android.bluetooth.BluetoothDevice;
import android.companion.AssociationInfo;
import android.companion.AssociationRequest;
import android.companion.BluetoothDeviceFilter;
import android.companion.CompanionDeviceManager;
import android.content.Context;
import android.content.IntentSender;
import android.os.Build;
import android.widget.Toast;

/** Optional API 37 device-wide operations. No profile policy changes. */
final class CompanionLink {
    static final int MIN_IDLE_RELEASE_SEC = 1;
    static final int MAX_IDLE_RELEASE_SEC = 15;
    static final int DEFAULT_IDLE_RELEASE_SEC = 5;

    static boolean profileOnly() {
        return Build.VERSION.SDK_INT == 36 && "SM-X810".equals(Build.MODEL);
    }

    private static String preferences() {
        return profileOnly() ? "rootlessA2dp36" : "rootless37";
    }

    static int idleReleaseSeconds(Context c) {
        if (c == null) return DEFAULT_IDLE_RELEASE_SEC;
        int raw = c.getSharedPreferences(preferences(), 0).getInt("idle_release_sec", DEFAULT_IDLE_RELEASE_SEC);
        return Math.max(MIN_IDLE_RELEASE_SEC, Math.min(MAX_IDLE_RELEASE_SEC, raw));
    }

    static void setIdleReleaseSeconds(Context c, int seconds) {
        if (c == null) return;
        int clamped = Math.max(MIN_IDLE_RELEASE_SEC, Math.min(MAX_IDLE_RELEASE_SEC, seconds));
        c.getSharedPreferences(preferences(), 0).edit().putInt("idle_release_sec", clamped).apply();
    }

    static long idleReleaseDelayMs(Context c) {
        return idleReleaseSeconds(c) * 1000L;
    }

    static boolean enabled(Context c, String mac) {
        return (profileOnly() || Build.VERSION.SDK_INT >= 37) && c.getSharedPreferences(preferences(), 0).getBoolean(mac, false);
    }

    private static boolean associated(Context c, String mac) {
        CompanionDeviceManager manager = c.getSystemService(CompanionDeviceManager.class);
        if (manager == null) return false;
        for (AssociationInfo info : manager.getMyAssociations()) {
            if (mac.equalsIgnoreCase(String.valueOf(info.getDeviceMacAddress()))) return true;
        }
        return false;
    }

    private static void message(Activity a, String s) {
        Toast.makeText(a, s, Toast.LENGTH_LONG).show();
    }

    private static void save(Activity a, String mac, boolean on) {
        a.getSharedPreferences(preferences(), 0).edit().putBoolean(mac, on).apply();
        HandoffService.onSmartRouterChanged(mac, on);
        message(a, on ? "已开启，需运行自动交接" : "已关闭，保留系统关联");
    }

    static void toggle(Activity a, String mac) {
        if (mac.isEmpty()) { message(a, "请先选择耳机"); return; }
        if (profileOnly()) { save(a, mac, !enabled(a, mac)); return; }
        if (enabled(a, mac)) { save(a, mac, false); return; }
        try {
            if (associated(a, mac)) { save(a, mac, true); return; }
            CompanionDeviceManager manager = a.getSystemService(CompanionDeviceManager.class);
            if (manager == null) { message(a, "系统不支持设备关联"); return; }
            AssociationRequest request = new AssociationRequest.Builder()
                .addDeviceFilter(new BluetoothDeviceFilter.Builder().setAddress(mac).build())
                .setSingleDevice(true).build();
            manager.associate(request, a.getMainExecutor(), new CompanionDeviceManager.Callback() {
                @Override public void onAssociationPending(IntentSender sender) {
                    try { a.startIntentSenderForResult(sender, 4737, null, 0, 0, 0); }
                    catch (Exception e) { onFailure(e.getClass().getSimpleName()); }
                }
                @Override public void onAssociationCreated(AssociationInfo info) {
                    if (mac.equalsIgnoreCase(String.valueOf(info.getDeviceMacAddress()))) save(a, mac, true);
                    else onFailure("目标不匹配");
                }
                @Override public void onFailure(CharSequence reason) { message(a, "关联失败 " + reason); }
            });
        } catch (RuntimeException e) { message(a, e.getClass().getSimpleName()); }
    }

    // Resolve public methods at runtime to keep the existing SDK 36 release build.
    static String submit(Context c, BluetoothDevice device, boolean connect) {
        if (profileOnly() || device == null || !enabled(c, device.getAddress())) return "disabled";
        try {
            if (!associated(c, device.getAddress())) return "association-missing";
            if (device.getBondState() != BluetoothDevice.BOND_BONDED) return "not-bonded";
            Object code = BluetoothDevice.class.getMethod(connect ? "connect" : "disconnect").invoke(device);
            return Integer.valueOf(0).equals(code) ? "submitted" : "status-" + code;
        } catch (Exception e) {
            return (e.getCause() == null ? e : e.getCause()).getClass().getSimpleName();
        }
    }
}
