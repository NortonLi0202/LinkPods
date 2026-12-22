package local.airpods.handoffprobe;

import android.Manifest;
import android.app.Activity;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothManager;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import android.view.View;
import android.widget.ArrayAdapter;
import android.widget.Spinner;
import android.widget.TextView;
import java.io.FileOutputStream;
import java.lang.reflect.InvocationTargetException;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.Locale;

/** LinkPods setup, environment status and automatic handoff controls. */
public class MainActivity extends Activity {
    private static final String TAG = "LinkPods";
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final ArrayList<BluetoothDevice> devices = new ArrayList<>();
    private final ArrayList<LinkPodsUi.DeviceOption> deviceOptions = new ArrayList<>();
    private int selectedIndex = -1;
    private BluetoothAdapter adapter;
    private SamsungAudioMonitor localAudioMonitor;
    private BleBatteryScanner bleBatteryScanner;
    private TextView status;
    private TextView output;
    private volatile boolean destroyed;
    private final java.util.concurrent.atomic.AtomicReference<RootEnvironment.Prepared> pendingPrepared=
        new java.util.concurrent.atomic.AtomicReference<>();
    private RootEnvironment.Prepared bridgeToStart;
    private DeviceConfig savedConfig;
    private final RequestGate environmentRequests = new RequestGate();
    private java.util.concurrent.Future<?> environmentWorker;
    private boolean environmentEnabling;
    private String environmentStatus = "Root 尚未检测；直连无需此项";
    private boolean nativeBackendReady;
    private String preparedLocalAddress="";
    private SessionMode requestedMode = SessionMode.CONTROL_ONLY;

    private final SamsungAudioMonitor.Listener audioMonitorListener = new SamsungAudioMonitor.Listener() {
        @Override public void onAudioSnapshotChanged(SamsungAudioSnapshot snapshot) {
            if (destroyed || ui == null) return;
            refreshStatus();
            refreshControls();
        }
    };

    private LinkPodsUi ui;
    private boolean visible;
    private String restoredTarget;
    private android.window.OnBackInvokedCallback backCallback;
    private final Runnable controlPoll = new Runnable() {
        @Override public void run() {
            if (!visible || destroyed) return;
            refreshControls();
            handler.postDelayed(this, 1000);
        }
    };

    @Override public void onCreate(Bundle state) {
        boolean dark=(getResources().getConfiguration().uiMode & android.content.res.Configuration.UI_MODE_NIGHT_MASK)==android.content.res.Configuration.UI_MODE_NIGHT_YES;
        setTheme(dark?android.R.style.Theme_Material_NoActionBar:android.R.style.Theme_Material_Light_NoActionBar);
        super.onCreate(state);
        if (state != null && this instanceof NotificationEntry && getIntent() != null) {
            getIntent().removeExtra(HandoffService.EXTRA_PENDING_ACTION);
        }
        restoredTarget = state == null ? null : state.getString("selected_device");
        if (state != null) {
            String savedMode = state.getString("requested_mode");
            if (savedMode != null) {
                try { requestedMode = SessionMode.valueOf(savedMode); }
                catch (IllegalArgumentException ignored) {}
            }
        }
        syncWithRunningService(restoredTarget == null);
        ui = new LinkPodsUi(this, null, new LinkPodsUi.Actions() {
            @Override public void openBluetooth() { startActivity(new Intent(android.provider.Settings.ACTION_BLUETOOTH_SETTINGS)); }
            @Override public void requestNearby() {
                if (!hasPermission()) requestPermissions(new String[]{Manifest.permission.BLUETOOTH_CONNECT}, 1);
                else { initialize(); refreshStatus(); }
            }
            @Override public void openMediaAccess() { startActivity(new Intent(android.provider.Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS)); }
            @Override public void requestNotifications() {
                if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)
                    requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 2);
                else if (!notificationsEnabled())
                    startActivity(new Intent(android.provider.Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                        .putExtra(android.provider.Settings.EXTRA_APP_PACKAGE, getPackageName()));
                else showUiNotice("通知权限已开启");
            }
            @Override public void refreshDevices() {
                initialize(); refreshStatus();
                BluetoothDevice target=hasPermission()?selected():null;
                boolean requested=target!=null && HandoffService.refreshEarbudState(target.getAddress());
                log(requested?"已请求刷新耳机设置与电量，等待耳机回报。":"控制通道未就绪，无法刷新耳机设置与电量。");
                showUiNotice(requested ? "已刷新耳机状态" : "已刷新已配对设备");
                refreshControls();
            }
            @Override public void connectEarbuds() { startControlOnly(); }
            @Override public void enableHandoff() { startAutomatic(); }
            @Override public void disableHandoff() { MainActivity.this.disableHandoff(); }
            @Override public void manualHandoff() { requestManualHandoff(); }
            @Override public void manualYield() { requestManualYield(); }
            @Override public void stopConnection() { stopSession(); }
            @Override public void setRootlessSimulation(boolean enabled) {
                if (enabled == HandoffService.simulateRootless(MainActivity.this)) return;
                if (environmentRequests.pending()) {
                    showUiNotice("请等待运行环境检查结束");
                    return;
                }
                getSharedPreferences("devices", MODE_PRIVATE).edit().putBoolean("simulateRootless", enabled).apply();
                savedConfig = BluetoothAutoStartReceiver.loadSavedConfig(MainActivity.this);
                preparedLocalAddress = "";
                environmentStatus = enabled ? "模拟无 Root 已开启" : "Root 尚未检测；直连无需此项";
                stopSession();
                showUiNotice("模式已切换，请重新连接耳机");
            }
            @Override public void stopHandoff() { stopSession(); }
            @Override public void checkEnvironment() { prepareEnvironment(false); }
            @Override public void prepareBridge() { prepareEnvironment(true,false); }
            @Override public boolean setSetting(int id,int value) {
                BluetoothDevice target=selected();
                boolean accepted=target!=null && HandoffService.setEarbudSetting(target.getAddress(),id,value);
                refreshControls();return accepted;
            }
            @Override public String deviceName() { return selectedName(); }
            @Override public String connectionStatus() { return audioConnectionLabel(); }
            @Override public void runPrimaryAction(StatusSummary.PrimaryAction action) { executePrimaryAction(action); }
            @Override public boolean isBleBatteryEnabled() { return bleBatteryEnabled(); }
            @Override public void setBleBatteryEnabled(boolean enabled) { toggleBleBattery(enabled); }
            @Override public java.util.List<LinkPodsUi.DeviceOption> bondedDevices() {
                return new ArrayList<>(deviceOptions);
            }
            @Override public int selectedDeviceIndex() { return selectedIndex; }
            @Override public void selectDevice(int index) {
                if (index < 0 || index >= devices.size()) return;
                selectedIndex = index;
                BluetoothDevice currentTarget = hasPermission() ? selected() : null;
                if (localAudioMonitor != null && localAudioMonitor.isStarted()) {
                    localAudioMonitor.setTargetAddress(currentTarget == null ? "" : currentTarget.getAddress());
                }
                refreshStatus();
                refreshControls();
            }
        }, state == null ? null : state.getString("ui_page"));
        status=ui.environmentStatus; output=ui.logOutput;
        localAudioMonitor = new SamsungAudioMonitor(this, handler, audioMonitorListener);
        bleBatteryScanner = new BleBatteryScanner(this, snap -> handler.post(() -> {
            if (!destroyed && visible && ui != null) refreshControls();
        }));
        bleBatteryScanner.setEnabled(bleBatteryEnabled());
        if(Build.VERSION.SDK_INT>=33) {
            backCallback=()->{if(ui==null || !ui.back())finish();};
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT,backCallback);
        }
        log("系统：" + Build.MODEL + " / Android " + Build.VERSION.RELEASE + " / targetSdk=" + getApplicationInfo().targetSdkVersion);
        initialize(); syncLocalAudioMonitor(); refreshControls();
    }

    private String selectedName() {
        BluetoothDevice target=selected();
        if(target==null || !hasPermission())return "AirPods";
        try { String name=target.getName();return name==null || name.trim().isEmpty()?"AirPods":name; }
        catch(SecurityException ignored){return "AirPods";}
    }
    private void syncWithRunningService(boolean adoptServiceTarget) {
        if (!HandoffService.isRunning()) {
            return;
        }
        SessionMode activeMode = HandoffService.currentMode();
        if (activeMode != null) {
            requestedMode = activeMode;
        }
        String activeTarget = HandoffService.activeTarget();
        if (adoptServiceTarget && !activeTarget.isEmpty()) {
            restoredTarget = activeTarget;
        }
    }
    private void syncLocalAudioMonitor() {
        if (localAudioMonitor == null) return;
        if (destroyed || HandoffService.isRunning()) {
            localAudioMonitor.stop();
            return;
        }
        if (!localAudioMonitor.isStarted()) {
            localAudioMonitor.start();
        }
        localAudioMonitor.refreshPermission();
        BluetoothDevice target = hasPermission() ? selected() : null;
        localAudioMonitor.setTargetAddress(target == null ? "" : target.getAddress());
    }
    private SamsungAudioSnapshot currentAudioSnapshot(String address) {
        if (HandoffService.isRunning()) {
            return HandoffService.audioSnapshot(address);
        }
        if (localAudioMonitor != null) {
            return localAudioMonitor.snapshot(address);
        }
        return SamsungAudioSnapshot.empty(address, hasPermission(), 0L);
    }
    private String audioConnectionLabel() {
        if(!hasPermission())return "等待附近设备权限";
        BluetoothDevice target=selected();
        if(target==null)return "请在 LinkPods 设置中选择耳机";
        return SamsungAudioPolicy.formatA2dpSummary(currentAudioSnapshot(target.getAddress()));
    }
    private void refreshControls() {
        if(ui==null)return;
        BluetoothDevice target=hasPermission()?selected():null;
        String address=target==null?"":target.getAddress();
        EarbudSnapshot observed=target==null?EarbudSnapshot.empty(address,"请在应用设置中选择耳机"):HandoffService.earbudSnapshot(address);
        SessionStatus session=HandoffService.sessionStatus(address);
        SamsungAudioSnapshot audioSnap = currentAudioSnapshot(address);
        ConnectionPolicy.Snapshot caps = HandoffService.capabilities(address);
        boolean mediaOk = mediaAccessGranted();
        boolean bridgeRequired = !session.channelReady && caps != null && caps.compatibilityRequired && !HandoffService.simulateRootless(this);
        StatusSummary summary = StatusSummaryPolicy.evaluate(
                hasPermission(), mediaOk, target != null, session, observed, audioSnap, bridgeRequired);
        ui.bind(observed,address,session);
        ui.bindAudio(audioSnap);
        ui.bindCapabilities(caps, mediaOk);
        ui.bindSummary(summary);
        if (bleBatteryScanner != null) {
            bleBatteryScanner.setTarget(address, observed.model);
            ui.bindBleBattery(bleBatteryScanner.snapshot(address));
        }
        ui.bindRuntimeFlags(hasPermission(), mediaOk, notificationPermissionGranted(),
                BluetoothAutoStartReceiver.isAutoStartOptedIn(this),
                BluetoothAutoStartReceiver.isAutoStartSuppressed());
    }

    private void showUiNotice(String text) {
        if (ui != null) ui.showNotice(text);
    }

    private void requestManualHandoff() {
        String notice;
        String userNotice;
        if (!hasPermission()) {
            notice = "缺少附近设备权限，请先授予附近设备权限。";
            userNotice = "请先允许附近设备权限";
        } else {
            BluetoothDevice target = selected();
            if (target == null) {
                notice = "未选择耳机，请先在设置中选择目标耳机。";
                userNotice = "请先选择你的 AirPods";
            } else if (!HandoffService.isRunning()) {
                notice = "控制服务未运行，请先连接当前耳机并启用自动交接。";
                userNotice = "请先连接耳机";
            } else if (!target.getAddress().equalsIgnoreCase(HandoffService.activeTarget())) {
                notice = "当前服务连接的是其他耳机，请重新连接当前选中的耳机。";
                userNotice = "请重新连接当前选中的耳机";
            } else if (HandoffService.currentMode() != SessionMode.AUTO_HANDOFF) {
                notice = "当前处于纯控制模式，请先启用自动交接。";
                userNotice = "请先开启自动切换设备";
            } else if (HandoffService.manualHandoff(target.getAddress())) {
                notice = "已发起手动切换到此耳机，请按实际出声确认。";
                userNotice = "正在切到本机";
            } else {
                notice = "控制通道尚未就绪，请稍候或重新连接。";
                userNotice = "正在连接耳机，请稍候重试";
            }
        }
        log(notice);
        showUiNotice(userNotice);
        refreshStatus();
        refreshControls();
    }

    private void requestManualYield() {
        BluetoothDevice target = selected();
        if (target == null) {
            showUiNotice("请先选择你的 AirPods");
            return;
        }
        boolean yielded = HandoffService.manualYield(target.getAddress());
        log(yielded ? "已手动暂停本机并让出耳机。" : "当前无法让出耳机音频。");
        showUiNotice(yielded ? "已交给其他设备" : "当前无法切换，请稍候重试");
        refreshStatus();
        refreshControls();
    }

    private void executePrimaryAction(StatusSummary.PrimaryAction action) {
        if (action == null) return;
        switch (action) {
            case GRANT_BLUETOOTH_PERMISSION:
                if (Build.VERSION.SDK_INT >= 31) requestPermissions(new String[]{Manifest.permission.BLUETOOTH_CONNECT}, 1);
                break;
            case SELECT_DEVICE:
                if (ui != null) ui.openDevicePicker();
                break;
            case START_CONTROL:
                startControlOnly();
                break;
            case ENABLE_HANDOFF:
                startAutomatic();
                break;
            case PREPARE_BRIDGE:
                if (ui != null) ui.openDeveloperBridge();
                break;
            case GRANT_NOTIFICATION_ACCESS:
                startActivity(new Intent(android.provider.Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS));
                break;
            case MANUAL_HANDOFF:
                requestManualHandoff();
                break;
            case MANUAL_YIELD:
                requestManualYield();
                break;
            case OPEN_APP:
                if (ui != null) ui.show(LinkPodsUi.HOME);
                break;
            default:
                break;
        }
    }

    private void handleNotificationAction(Intent intent) {
        if (!(this instanceof NotificationEntry) || intent == null) return;
        String raw = intent.getStringExtra(HandoffService.EXTRA_PENDING_ACTION);
        if (raw == null) return;
        intent.removeExtra(HandoffService.EXTRA_PENDING_ACTION);
        try {
            StatusSummary.PrimaryAction action = StatusSummary.PrimaryAction.valueOf(raw);
            executePrimaryAction(action == StatusSummary.PrimaryAction.PREPARE_BRIDGE
                    ? StatusSummary.PrimaryAction.PREPARE_BRIDGE : action);
        } catch (IllegalArgumentException ignored) {}
    }

    /** Notification buttons enter through this non-exported Activity. */
    public static final class NotificationEntry extends MainActivity {}

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        handleNotificationAction(intent);
    }
    @Override protected void onStart() {
        super.onStart();
        syncWithRunningService(false);
        syncLocalAudioMonitor();
        syncBleBatteryScanner();
        refreshStatus();
        refreshControls();
        handleNotificationAction(getIntent());
    }
    @Override protected void onResume() {
        super.onResume();visible=true;handler.removeCallbacks(controlPoll);handler.post(controlPoll);
    }
    @Override protected void onPause() {
        visible=false;handler.removeCallbacks(controlPoll);super.onPause();
    }
    @Override protected void onStop() {
        if (localAudioMonitor != null) localAudioMonitor.stop();
        if (bleBatteryScanner != null) bleBatteryScanner.stop();
        super.onStop();
    }
    @Override protected void onSaveInstanceState(Bundle state) {
        if(ui!=null)state.putString("ui_page",ui.page());
        BluetoothDevice target=selected();if(target!=null)state.putString("selected_device",target.getAddress());
        state.putString("requested_mode",requestedMode.name());
        super.onSaveInstanceState(state);
    }
    @Override public void onBackPressed() {if(ui==null || !ui.back())super.onBackPressed();}

    private boolean hasPermission() {
        return Build.VERSION.SDK_INT < 31 || checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) == PackageManager.PERMISSION_GRANTED;
    }

    private boolean notificationsEnabled() {
        android.app.NotificationManager manager = getSystemService(android.app.NotificationManager.class);
        return manager != null && manager.areNotificationsEnabled();
    }

    private boolean notificationPermissionGranted() {
        boolean runtimeGranted = Build.VERSION.SDK_INT < 33 || checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED;
        return runtimeGranted && notificationsEnabled();
    }

    @Override public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(requestCode, permissions, results);
        if (requestCode == 1) {
            if (hasPermission()) initialize(); else log("请允许附近设备权限以连接耳机。");
        } else if (requestCode == 3) {
            syncBleBatteryScanner();
            if (bleBatteryScanner != null && !bleBatteryScanner.hasPermission()) {
                log("未授予蓝牙扫描权限：跳过 BLE 广播电量补充，不影响系统音频与控制。");
            }
        }
        refreshStatus();refreshControls();
    }

    private boolean bleBatteryEnabled() {
        return getSharedPreferences("devices", MODE_PRIVATE).getBoolean("ble_battery_enabled", false);
    }

    private void toggleBleBattery(boolean enabled) {
        getSharedPreferences("devices", MODE_PRIVATE).edit().putBoolean("ble_battery_enabled", enabled).apply();
        if (bleBatteryScanner != null) bleBatteryScanner.setEnabled(enabled);
        if (enabled && Build.VERSION.SDK_INT >= 31
                && checkSelfPermission(Manifest.permission.BLUETOOTH_SCAN) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.BLUETOOTH_SCAN}, 3);
        } else {
            syncBleBatteryScanner();
        }
        refreshControls();
    }

    private void syncBleBatteryScanner() {
        if (bleBatteryScanner == null) return;
        boolean enabled = bleBatteryEnabled();
        bleBatteryScanner.setEnabled(enabled);
        if (destroyed || !enabled) {
            bleBatteryScanner.stop();
            return;
        }
        BluetoothDevice target = hasPermission() ? selected() : null;
        String address = target == null ? "" : target.getAddress();
        EarbudSnapshot observed = address.isEmpty() ? null : HandoffService.earbudSnapshot(address);
        bleBatteryScanner.setTarget(address, observed == null ? null : observed.model);
        bleBatteryScanner.start();
    }

    private void initialize() {
        if (!hasPermission()) {
            status.setText("请在 LinkPods 设置中允许附近设备权限");
            return;
        }
        try {
            adapter = getSystemService(BluetoothManager.class).getAdapter();
            if (adapter == null || !adapter.isEnabled()) { log("请先在系统设置开启蓝牙。"); return; }
            savedConfig = BluetoothAutoStartReceiver.loadSavedConfig(this);
            String previous = selected() == null ? (restoredTarget != null ? restoredTarget : savedConfig == null ? null : savedConfig.target) : selected().getAddress();
            restoredTarget=null;
            devices.clear();
            deviceOptions.clear();
            ArrayList<BluetoothDevice> airpodsFirst = new ArrayList<>();
            ArrayList<BluetoothDevice> others = new ArrayList<>();
            for (BluetoothDevice device : adapter.getBondedDevices()) {
                String name = device.getName() == null ? "未命名设备" : device.getName();
                boolean isAirPods = hasAirPodsUuid(device) || name.toLowerCase(Locale.ROOT).contains("airpod");
                if (isAirPods) airpodsFirst.add(device);
                else others.add(device);
            }
            devices.addAll(airpodsFirst);
            devices.addAll(others);

            int chosen = devices.isEmpty() ? -1 : 0;
            int uuidMatch = -1;
            int nameMatch = -1;
            int previousMatch = -1;
            for (int index = 0; index < devices.size(); index++) {
                BluetoothDevice device = devices.get(index);
                String name = device.getName() == null ? "未命名设备" : device.getName();
                boolean uuid = hasAirPodsUuid(device);
                boolean isAirPods = uuid || name.toLowerCase(Locale.ROOT).contains("airpod");
                deviceOptions.add(new LinkPodsUi.DeviceOption(
                        name, isAirPods ? "AirPods · 已配对" : "已配对蓝牙设备", device.getAddress(), isAirPods));
                if (previous != null && device.getAddress().equalsIgnoreCase(previous)) {
                    previousMatch = index;
                } else if (previous == null) {
                    if (uuidMatch < 0 && uuid) uuidMatch = index;
                    if (nameMatch < 0 && name.toLowerCase(Locale.ROOT).contains("airpod")) nameMatch = index;
                }
            }
            if (previousMatch >= 0) chosen = previousMatch;
            else if (uuidMatch >= 0) chosen = uuidMatch;
            else if (nameMatch >= 0) chosen = nameMatch;
            selectedIndex = chosen;
            syncLocalAudioMonitor();
            log("已读取已配对设备（共 " + devices.size() + " 台）。");
            refreshStatus();
        } catch (Exception error) { failure("初始化", error); }
    }

    static boolean hasAirPodsUuid(BluetoothDevice device) {
        if (device == null) return false;
        try {
            Object raw = BluetoothDevice.class.getMethod("getUuids").invoke(device);
            if (!(raw instanceof Object[])) return false;
            for (Object item : (Object[]) raw) {
                if (item == null) continue;
                String text = item.toString();
                if (AapPackets.AAP_UUID.equalsIgnoreCase(text) || AapPackets.ALT_AAP_UUID.equalsIgnoreCase(text)) {
                    return true;
                }
            }
        } catch (Throwable ignored) {}
        return false;
    }

    private BluetoothDevice selected() {
        return selectedIndex >= 0 && selectedIndex < devices.size() ? devices.get(selectedIndex) : null;
    }

    private void refreshStatus() {
        if (!hasPermission()) { status.setText("等待附近设备权限"); return; }
        BluetoothDevice target = selected();
        if (target == null) { status.setText(environmentStatus + "\n" + audioConnectionLabel()); return; }
        SamsungAudioSnapshot audio = currentAudioSnapshot(target.getAddress());
        status.setText(environmentStatus + "\n" + selectedName()
            + "\nA2DP：" + SamsungAudioPolicy.connectionLabel(audio.a2dpState)
            + " · 通话：" + SamsungAudioPolicy.connectionLabel(audio.headsetState)
            + "\n" + SamsungAudioPolicy.formatRouteSummary(audio)
            + (audio.routeState == SamsungAudioSnapshot.RouteState.ROUTE_OBSERVED
                ? "\n已观察到系统路由，实际声音请用试听确认。" : ""));
    }

    private boolean mediaAccessGranted() {
        return Build.VERSION.SDK_INT<27 || getSystemService(android.app.NotificationManager.class).isNotificationListenerAccessGranted(
            new android.content.ComponentName(this,PlaybackListener.class));
    }
    private void startControlOnly() {
        if(!hasPermission() || selected()==null){log("请先授权附近设备并选择耳机。");return;}
        cancelEnvironment();
        nativeBackendReady=false;preparedLocalAddress="";
        requestedMode = SessionMode.CONTROL_ONLY;
        log("启动耳机控制会话（CONTROL_ONLY）；不检测或请求 Root，无需媒体权限。");
        startServicePrepared(SessionMode.CONTROL_ONLY);
    }
    private void startAutomatic() {
        if(!hasPermission() || selected()==null){log("请先授权附近设备并选择耳机。");return;}
        cancelEnvironment();
        BluetoothAutoStartReceiver.setAutoStartOptIn(this, true);
        BluetoothAutoStartReceiver.onManualAutoHandoffEnabled();
        nativeBackendReady=false;preparedLocalAddress="";
        requestedMode = SessionMode.AUTO_HANDOFF;
        if(!mediaAccessGranted())log("媒体状态权限未授权：可以使用耳机控制，自动交接还缺少播放状态。");
        log("启动自动交接（AUTO_HANDOFF）；先直接连接耳机控制通道，不检测或请求 Root。");
        startServicePrepared(SessionMode.AUTO_HANDOFF);
    }
    private void disableHandoff() {
        BluetoothAutoStartReceiver.setAutoStartOptIn(this, false);
        BluetoothAutoStartReceiver.onUserStoppedOrDowngraded();
        requestedMode = SessionMode.CONTROL_ONLY;
        if (!HandoffService.isRunning()) {
            log("已关闭自动交接偏好；控制服务未运行。");
            refreshControls();
            return;
        }
        cancelEnvironment();
        nativeBackendReady = false;
        preparedLocalAddress = "";
        log("正在切换为纯控制模式（CONTROL_ONLY）；保留耳机控制，停止自动路由。");
        startServicePrepared(SessionMode.CONTROL_ONLY);
    }
    private void stopSession() {
        cancelEnvironment();
        BluetoothAutoStartReceiver.onUserStoppedOrDowngraded();
        nativeBackendReady=false;
        requestedMode = SessionMode.CONTROL_ONLY;
        stopService(new Intent(MainActivity.this,HandoffService.class));
        log("已请求停止会话；仅清理本次应用实际启动的桥接。");
        syncLocalAudioMonitor();
        refreshStatus();
        refreshControls();
    }
    private void confirmTemporaryRoot(final SessionMode launchMode) {
        new android.app.AlertDialog.Builder(this).setTitle("运行临时 Root")
            .setMessage("将先复用已有 Root；没有时，仅在系统精确匹配适配方案后运行漏洞。临时 Root 重启后失效。请选择耳机后继续。")
            .setPositiveButton("继续",(dialog,which)->prepareEnvironment(true,true,launchMode))
            .setNegativeButton("仅连接耳机",(dialog,which)->startServicePrepared(launchMode)).show();
    }
    private void prepareEnvironment(boolean enable) { prepareEnvironment(enable,false); }

    private void prepareEnvironment(boolean enable,boolean allowTemporary) {
        String requestedTarget=selected()==null?null:selected().getAddress();
        SessionMode fixedMode=enable
            ? SessionMode.forBridgePreparation(HandoffService.sessionStatus(requestedTarget))
            : requestedMode;
        if(enable) requestedMode=fixedMode;
        prepareEnvironment(enable,allowTemporary,fixedMode);
    }

    private void prepareEnvironment(boolean enable,boolean allowTemporary,final SessionMode launchMode) {
        if (HandoffService.simulateRootless(this)) {
            showUiNotice("模拟无 Root 期间只使用直连");
            return;
        }
        if (environmentRequests.pending()) { log("正在检查运行环境，请等待。"); return; }
        if (enable && (!hasPermission() || selected()==null)) { log("请先授权并选择耳机。"); return; }
        long request=environmentRequests.begin();
        environmentEnabling=enable;
        final String requestedTarget=selected()==null?null:selected().getAddress();
        log("检测可用 Root；若已安装 Root 管理器，可能出现授权提示。");
        environmentWorker=RootEnvironment.WORK.submit(() -> {
            RootEnvironment.Prepared prepared=RootEnvironment.prepare(this,requestedTarget,enable,allowTemporary);
            RootEnvironment.Prepared displaced=pendingPrepared.getAndSet(prepared);
            if(displaced!=null && displaced!=prepared)queueBridgeStop(displaced);
            if(destroyed || Thread.currentThread().isInterrupted()) {
                pendingPrepared.compareAndSet(prepared,null);
                queueBridgeStop(prepared);
                return;
            }
            RootAccess.Result result=prepared.access;
            String local=prepared.local;
            handler.post(() -> {
                if(!pendingPrepared.compareAndSet(prepared,null)){queueBridgeStop(prepared);return;}
                if (destroyed || !environmentRequests.complete(request)) {queueBridgeStop(prepared);return;}
                environmentWorker=null;
                environmentEnabling=false;
                switch (result.status) {
                    case EXISTING_ROOT: environmentStatus="已验证应用可执行 UID 0 命令"; break;
                    case TEMPORARY_ROOT: environmentStatus="已验证临时 Root"; break;
                    case DENIED: environmentStatus="Root 授权未通过，不尝试绕过授权"; break;
                    case UNKNOWN: environmentStatus="Root 检测未完成，可重新检查"; break;
                    case UNSUPPORTED: {
                        String missing=prepared.missing;
                        if(missing.equals("matching_bridge_adapter_missing"))
                            environmentStatus="缺少匹配的系统桥接适配，未请求 Root";
                        else if(missing.equals("no_exact_root_payload"))
                            environmentStatus="没有与当前机型/固件精确匹配的临时 Root payload；未执行漏洞";
                        else if(missing.equals("ambiguous_root_payload"))
                            environmentStatus="payload 目录存在多个匹配项；已拒绝选择";
                        else if(missing.equals("root_module_missing"))
                            environmentStatus="蓝牙模块不可读，无法核对临时 Root payload";
                        else if(missing.equals("exploit_already_loaded"))
                            environmentStatus="本机已加载临时 Root 模块，未重复执行漏洞";
                        else environmentStatus="未取得应用 Root 控制权限；本次没有可用的 Root 路线";
                        break;
                    }
                    case PREPARATION_FAILED: environmentStatus=prepared.temporaryAttempted
                        ?"Root 准备流程异常，尚未确认 UID 0；请查看运行记录"
                        :"Root 运行环境准备失败，请查看运行记录；未执行临时 Root"; break;
                    default: environmentStatus="临时 Root 流程未完成，尚未确认 UID 0；请查看运行记录";
                }
                log(environmentStatus);
                if(!prepared.diagnostic.isEmpty())log(prepared.diagnostic);
                nativeBackendReady=RootEnvironment.bridgeUsable(prepared);
                if(nativeBackendReady)log("原生桥接状态已核对；实际交接仍需试听验收。");
                preparedLocalAddress=local;
                refreshStatus();
                if (enable) {
                    if(selected()==null || !selected().getAddress().equalsIgnoreCase(requestedTarget)) {
                        nativeBackendReady=false;queueBridgeStop(prepared);log("设备选择已变化，已请求清理本次桥接，请重新启用。");return;
                    }
                    if(!allowTemporary && result.status==RootAccess.Status.UNSUPPORTED && prepared.temporarySupported) {confirmTemporaryRoot(launchMode);return;}
                    if (!result.ready()) log("仅尝试当前系统的控制通道，不启用原生桥接；通道成功不代表双向交接已验证。");
                    if(RootEnvironment.bridgeUsable(prepared))bridgeToStart=prepared;
                    else queueBridgeStop(prepared);
                    startServicePrepared(launchMode);
                }
            });
        });
    }

    private void cancelEnvironment() {
        environmentRequests.cancel();
        if (environmentWorker!=null) environmentWorker.cancel(true);
        environmentWorker=null;
        environmentEnabling=false;
        queueBridgeStop(pendingPrepared.getAndSet(null));
        queueBridgeStop(bridgeToStart);bridgeToStart=null;
    }
    private void queueBridgeStop(RootEnvironment.Prepared prepared) {
        if(prepared==null)return;
        RootEnvironment.markBridgeStopping(prepared);
        if(!prepared.bridgeOwned)return;
        RootEnvironment.WORK.submit(()->{
            boolean restored=RootEnvironment.stopOwnedBridge(prepared);
            handler.post(()->{if(!destroyed)log(restored?"本次启动的桥接已恢复。":"未确认本次桥接恢复，未停止其他运行实例。");});
        });
    }

    private void startServicePrepared(SessionMode mode) {
        BluetoothDevice target = selected();
        if (target == null || !hasPermission()) {queueBridgeStop(bridgeToStart);bridgeToStart=null;return;}
        final boolean simulated = HandoffService.simulateRootless(this);
        final DeviceConfig config;
        try {
            String local = preparedLocalAddress.isEmpty() ? null : preparedLocalAddress;
            if (local == null && savedConfig != null) local = savedConfig.local;
            String peer = null;
            if (peer == null && savedConfig != null && savedConfig.target.equalsIgnoreCase(target.getAddress())) peer = savedConfig.peer;
            config = DeviceConfig.create(target.getAddress(), simulated ? "" : local, simulated ? "" : peer);
        } catch (IllegalArgumentException error) {queueBridgeStop(bridgeToStart);bridgeToStart=null;log(error.getMessage());return;}
        android.content.SharedPreferences.Editor editor = getSharedPreferences("devices", MODE_PRIVATE).edit();
        if (!simulated) {
            for (java.util.Map.Entry<String,String> entry : config.save().entrySet()) editor.putString(entry.getKey(), entry.getValue());
            editor.apply();
            savedConfig = config;
        } else {
            // Keep the original device identity intact for the normal session.
            editor.putString("simulationTarget", config.target).apply();
            savedConfig = config;
            nativeBackendReady = false;
            queueBridgeStop(bridgeToStart);
            bridgeToStart = null;
        }
        Intent service = new Intent(this, HandoffService.class)
            .putExtra("address", config.target)
            .putExtra("local_mac", config.local)
            .putExtra("peer_address", config.peer)
            .putExtra(HandoffService.EXTRA_SESSION_MODE, mode.name());
        service.putExtra("native_backend_ready",nativeBackendReady);
        RootEnvironment.Prepared prepared=bridgeToStart;bridgeToStart=null;
        if(nativeBackendReady && (!RootEnvironment.bridgeUsable(prepared) || !HandoffService.adoptPreparedBridge(prepared))) {
            queueBridgeStop(prepared);nativeBackendReady=false;log("桥接未能交给当前会话，请重试。");return;
        }
        try {startForegroundService(service);}
        catch(RuntimeException error) {
            if(prepared!=null)HandoffService.discardPreparedBridge(prepared);
            if (Build.VERSION.SDK_INT >= 31 && error instanceof android.app.ForegroundServiceStartNotAllowedException) {
                log("系统限制当前状态下启动前台服务，请在前台界面重新连接。");
            }
            failure("启动控制会话",error);return;
        }
        syncLocalAudioMonitor();
        log(mode == SessionMode.AUTO_HANDOFF ? "自动交接服务已启动；请按实际出声验证。" : "耳机控制服务已启动（CONTROL_ONLY）；不触发音频路由。");
    }

    private void failure(String operation, Exception error) {
        Throwable cause = error instanceof InvocationTargetException ? ((InvocationTargetException) error).getTargetException() : error;
        log(operation + "失败：" + cause.getClass().getSimpleName() + ": " + cause.getMessage());
        Log.e(TAG, operation, cause);
    }

    private void log(String message) {
        String line = new SimpleDateFormat("HH:mm:ss", Locale.ROOT).format(new Date()) + " " + message;
        output.append(line + "\n");
        Log.i(TAG, message);
        try (FileOutputStream file = openFileOutput("linkpods.log", MODE_APPEND)) {
            file.write((line + "\n").getBytes(java.nio.charset.StandardCharsets.UTF_8));
        } catch (Exception error) { Log.e(TAG, "保存运行日志失败", error); }
    }

    @Override public void onDestroy() {
        destroyed = true;
        if(Build.VERSION.SDK_INT>=33 && backCallback!=null)getOnBackInvokedDispatcher().unregisterOnBackInvokedCallback(backCallback);
        cancelEnvironment();
        handler.removeCallbacksAndMessages(null);
        if (localAudioMonitor != null) localAudioMonitor.stop();
        super.onDestroy();
    }
}
