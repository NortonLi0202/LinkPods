"""Run production MainActivity against host-only Android boundaries."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = 'local/airpods/handoffprobe/'
STUBS = {
    PACKAGE + 'CompanionLink.java': '''package local.airpods.handoffprobe;
class CompanionLink {
 static final int MIN_IDLE_RELEASE_SEC=1,MAX_IDLE_RELEASE_SEC=15,DEFAULT_IDLE_RELEASE_SEC=5;
 static boolean profileOnly(){return true;}
 static boolean enabled(android.content.Context c,String mac){return false;}
 static int idleReleaseSeconds(android.content.Context c){return DEFAULT_IDLE_RELEASE_SEC;}
 static void setIdleReleaseSeconds(android.content.Context c,int s){}
 static long idleReleaseDelayMs(android.content.Context c){return DEFAULT_IDLE_RELEASE_SEC*1000L;}
 static String submit(android.content.Context c,android.bluetooth.BluetoothDevice d,boolean connect){return "disabled";}
}''',
    PACKAGE + 'LinkPodsWidgetProvider.java': '''package local.airpods.handoffprobe;
public final class LinkPodsWidgetProvider {
 public static void requestUpdate(android.content.Context c){}
}''',

    'android/Manifest.java': '''package android;
public class Manifest { public static class permission {
 public static final String BLUETOOTH_CONNECT="android.permission.BLUETOOTH_CONNECT";
 public static final String BLUETOOTH_SCAN="android.permission.BLUETOOTH_SCAN";
 public static final String POST_NOTIFICATIONS="android.permission.POST_NOTIFICATIONS";
}}''',
    'android/content/pm/PackageManager.java': 'package android.content.pm; public class PackageManager {public static final int PERMISSION_GRANTED=0,PERMISSION_DENIED=-1;}',
    'android/content/pm/ApplicationInfo.java': 'package android.content.pm; public class ApplicationInfo {public int targetSdkVersion=36;}',
    'android/content/res/Configuration.java': 'package android.content.res; public class Configuration {public static final int UI_MODE_NIGHT_MASK=48,UI_MODE_NIGHT_YES=32;public int uiMode=0;}',
    'android/content/res/Resources.java': 'package android.content.res; public class Resources {public int getIdentifier(String n,String t,String p){return 1;}private final Configuration c=new Configuration();public Configuration getConfiguration(){return c;}}',
    'android/os/Bundle.java': '''package android.os;
import java.util.*;
public class Bundle {
 private final Map<String,String> strings=new HashMap<>();
 public void putString(String k,String v){strings.put(k,v);}
 public String getString(String k){return strings.get(k);}
}''',
    'android/os/Build.java': '''package android.os;
public class Build {
 public static final String MODEL="SM-X810";
 public static class VERSION {public static int SDK_INT=36;public static final String RELEASE="16";}
}''',
    'android/os/Looper.java': 'package android.os; public class Looper {public static Looper getMainLooper(){return new Looper();}}',
    'android/os/SystemClock.java': 'package android.os; public class SystemClock {public static long elapsedRealtime(){return 0;}}',
    'android/os/IBinder.java': 'package android.os; public interface IBinder {}',
    'android/os/Handler.java': '''package android.os;
public class Handler {
 public boolean hasCallbacks(Runnable r){return false;}
 public Handler(Looper l){}
 public boolean post(Runnable r){r.run();return true;}
 public boolean postDelayed(Runnable r,long d){return true;}
 public void removeCallbacks(Runnable r){}
 public void removeCallbacksAndMessages(Object t){}
}''',
    'android/util/Log.java': 'package android.util; public class Log {public static int i(String t,String m){return 0;}public static int e(String t,String m,Throwable e){return 0;}}',
    'android/provider/Settings.java': 'package android.provider; public class Settings {public static final String ACTION_BLUETOOTH_SETTINGS="bt",ACTION_NOTIFICATION_LISTENER_SETTINGS="nls",ACTION_APP_NOTIFICATION_SETTINGS="android.settings.APP_NOTIFICATION_SETTINGS",EXTRA_APP_PACKAGE="android.provider.extra.APP_PACKAGE";}',
    'android/view/View.java': 'package android.view; public class View {}',
    'android/widget/TextView.java': '''package android.widget;
public class TextView extends android.view.View {
 private String text="";
 public TextView(android.content.Context c){}
 public void setText(CharSequence s){text=s==null?"":s.toString();}
 public void append(CharSequence s){text+=s==null?"":s.toString();}
 public String getText(){return text;}
}''',
    'android/widget/ArrayAdapter.java': '''package android.widget;
import java.util.*;
public class ArrayAdapter<T> {
 public final List<T> items;
 public ArrayAdapter(android.content.Context c,int r,List<T> items){this.items=items;}
 public void setDropDownViewResource(int r){}
}''',
    'android/widget/AdapterView.java': '''package android.widget;
public class AdapterView<T> {
 public interface OnItemSelectedListener {void onItemSelected(AdapterView<?> p,android.view.View v,int pos,long id);void onNothingSelected(AdapterView<?> p);}
}''',
    'android/widget/Spinner.java': '''package android.widget;
public class Spinner extends android.view.View {
 private ArrayAdapter<?> adapter;private int selected=0;
 public Spinner(android.content.Context c){}
 public void setAdapter(ArrayAdapter<?> a){adapter=a;}
 public void setSelection(int i){selected=i;}
 public int getSelectedItemPosition(){return selected;}
 public void setOnItemSelectedListener(AdapterView.OnItemSelectedListener l){}
}''',
    'android/widget/Toast.java': 'package android.widget; public class Toast {public static final int LENGTH_SHORT=0;public static String lastText;public static Toast makeText(android.content.Context c,CharSequence s,int d){lastText=s==null?null:s.toString();return new Toast();}public void show(){}}',
    'android/window/OnBackInvokedCallback.java': 'package android.window; public interface OnBackInvokedCallback {void onBackInvoked();}',
    'android/window/OnBackInvokedDispatcher.java': 'package android.window; public interface OnBackInvokedDispatcher {int PRIORITY_DEFAULT=0;void registerOnBackInvokedCallback(int p,OnBackInvokedCallback c);void unregisterOnBackInvokedCallback(OnBackInvokedCallback c);}',
    'android/content/DialogInterface.java': 'package android.content; public interface DialogInterface {interface OnClickListener{void onClick(DialogInterface d,int w);}}',
    'android/app/AlertDialog.java': '''package android.app;
import android.content.*;
public class AlertDialog {
 public static DialogInterface.OnClickListener lastPositive,lastNegative;
 public static class Builder {
  public Builder(Context c){}
  public Builder setTitle(CharSequence s){return this;}
  public Builder setMessage(CharSequence s){return this;}
  public Builder setPositiveButton(CharSequence s,DialogInterface.OnClickListener l){lastPositive=l;return this;}
  public Builder setNegativeButton(CharSequence s,DialogInterface.OnClickListener l){lastNegative=l;return this;}
  public AlertDialog show(){return new AlertDialog();}
 }
}''',
    'android/content/Context.java': '''package android.content;
import java.io.*;import java.util.*;
public class Context {
 public static final int MODE_PRIVATE=0,MODE_APPEND=32768,RECEIVER_EXPORTED=2;
 public final Map<Class<?>,Object> services=new HashMap<>();
 public final Map<String,Integer> permissions=new HashMap<>();
 public final List<Intent> startedServices=new ArrayList<>();
 public final List<Intent> startedActivities=new ArrayList<>();
 public java.util.function.Consumer<Intent> serviceStarter;
 public <T>T getSystemService(Class<T> type){return type.cast(services.get(type));}
 public Context getApplicationContext(){return this;}
 public String getPackageName(){return "lp.pods";}
 public java.util.concurrent.Executor getMainExecutor(){return Runnable::run;}
 public android.content.res.Resources getResources(){return new android.content.res.Resources();}
 public android.content.pm.ApplicationInfo getApplicationInfo(){return new android.content.pm.ApplicationInfo();}
 public int checkSelfPermission(String p){return permissions.getOrDefault(p,android.content.pm.PackageManager.PERMISSION_GRANTED);}
 public void registerReceiver(BroadcastReceiver r,IntentFilter f){}
 public void registerReceiver(BroadcastReceiver r,IntentFilter f,int flags){}
 public void unregisterReceiver(BroadcastReceiver r){}
 public FileOutputStream openFileOutput(String name,int mode)throws IOException{throw new IOException("host logging disabled");}
 private final SharedPreferences prefs=new SharedPreferences();
 public SharedPreferences getSharedPreferences(String name,int mode){return prefs;}
 public ComponentName startForegroundService(Intent i){startedServices.add(i);if(serviceStarter!=null)serviceStarter.accept(i);return null;}
 public ComponentName startService(Intent i){return null;}
 public boolean stopService(Intent i){return true;}
 public void startActivity(Intent i){startedActivities.add(i);}
}''',
    'android/content/SharedPreferences.java': '''package android.content;
public class SharedPreferences {
 final java.util.Map<String,String> data=new java.util.HashMap<>();
 public String getString(String k,String d){return data.getOrDefault(k,d);}
 public boolean getBoolean(String k,boolean d){return Boolean.parseBoolean(getString(k,Boolean.toString(d)));}
 public Editor edit(){return new Editor();}
 public class Editor {public Editor putString(String k,String v){data.put(k,v);return this;}public Editor putBoolean(String k,boolean v){return putString(k,Boolean.toString(v));}public void apply(){}}
}''',
    'android/content/Intent.java': '''package android.content;
import java.util.*;
public class Intent {
 public static final int FLAG_ACTIVITY_NEW_TASK=0x10000000,FLAG_ACTIVITY_CLEAR_TOP=0x04000000,FLAG_ACTIVITY_SINGLE_TOP=0x20000000;
 private String action;
 private final Map<String,Object> extras=new HashMap<>();
 public Intent(){}
 public Intent(String a){action=a;}
 public Intent(Context c,Class<?> cls){}
 public String getAction(){return action;}
 public Intent setAction(String a){action=a;return this;}
 public Intent addFlags(int f){return this;}
 public Intent putExtra(String k,String v){extras.put(k,v);return this;}
 public Intent putExtra(String k,boolean v){extras.put(k,v);return this;}
 public Intent putExtra(String k,int v){extras.put(k,v);return this;}
 public boolean hasExtra(String k){return extras.containsKey(k);}
 public void removeExtra(String k){extras.remove(k);}
 public String getStringExtra(String k){return (String)extras.get(k);}
 public boolean getBooleanExtra(String k,boolean d){return extras.containsKey(k)?(Boolean)extras.get(k):d;}
 public int getIntExtra(String k,int d){return extras.containsKey(k)?(Integer)extras.get(k):d;}
 public <T>T getParcelableExtra(String k){return (T)extras.get(k);}
 public <T>T getParcelableExtra(String k,Class<T> t){return t.cast(extras.get(k));}
}''',
    'android/content/ComponentName.java': 'package android.content; public class ComponentName {public ComponentName(Context c,Class<?> t){}}',
    'android/content/IntentFilter.java': 'package android.content; public class IntentFilter {public IntentFilter(){}public IntentFilter(String a){}public void addAction(String a){}}',
    'android/content/BroadcastReceiver.java': 'package android.content; public abstract class BroadcastReceiver {public abstract void onReceive(Context c,Intent i); public final PendingResult goAsync(){return new PendingResult();} public static class PendingResult {public void finish(){}}}',
    'android/service/notification/NotificationListenerService.java': 'package android.service.notification; public class NotificationListenerService {public void onListenerConnected(){}public void onListenerDisconnected(){}}',
    'android/app/Activity.java': '''package android.app;
public class Activity extends android.content.Context {
 public final java.util.List<String[]> requestedPermissions=new java.util.ArrayList<>();
 public void setTheme(int r){}
 public void onCreate(android.os.Bundle b){}
 protected void onNewIntent(android.content.Intent i){}
 private android.content.Intent intent;
 public void setIntent(android.content.Intent i){intent=i;}
 public android.content.Intent getIntent(){return intent;}
 protected void onStart(){}
 protected void onResume(){}
 protected void onPause(){}
 protected void onStop(){}
 protected void onSaveInstanceState(android.os.Bundle b){}
 public void onBackPressed(){}
 public void onRequestPermissionsResult(int r,String[] p,int[] res){}
 public void onDestroy(){}
 public void finish(){}
 public void requestPermissions(String[] p,int r){requestedPermissions.add(p);}
 public android.window.OnBackInvokedDispatcher getOnBackInvokedDispatcher(){return new android.window.OnBackInvokedDispatcher(){public void registerOnBackInvokedCallback(int p,android.window.OnBackInvokedCallback c){}public void unregisterOnBackInvokedCallback(android.window.OnBackInvokedCallback c){}};}
}''',
    'android/app/ForegroundServiceStartNotAllowedException.java': 'package android.app; public class ForegroundServiceStartNotAllowedException extends IllegalStateException {}',
    'android/app/Service.java': '''package android.app;
public class Service extends android.content.Context {
 public static final int START_NOT_STICKY=2;
 public void onCreate(){} public void onDestroy(){} public void stopSelf(){}
 public void startForeground(int id,Notification n){}
 public int onStartCommand(android.content.Intent i,int flags,int id){return 2;}
 public android.os.IBinder onBind(android.content.Intent i){return null;}
}''',
    'android/graphics/drawable/Icon.java': 'package android.graphics.drawable; public class Icon {}',
    'android/app/PendingIntent.java': '''package android.app;
public class PendingIntent {
 public static final int FLAG_UPDATE_CURRENT=134217728,FLAG_IMMUTABLE=67108864,FLAG_MUTABLE=33554432;
 public static PendingIntent getActivity(android.content.Context c,int r,android.content.Intent i,int f){return new PendingIntent();}
 public static PendingIntent getService(android.content.Context c,int r,android.content.Intent i,int f){return new PendingIntent();}
 public static PendingIntent getBroadcast(android.content.Context c,int r,android.content.Intent i,int f){return new PendingIntent();}
}''',
    'android/widget/RemoteViews.java': '''package android.widget;
import android.app.PendingIntent;
public class RemoteViews {
 public static final String EXTRA_CHECKED="android.widget.extra.CHECKED";
 public boolean checked;
 public PendingIntent manual,toggle;
 public RemoteViews(String pkg,int id){}
 public void setTextViewText(int id,CharSequence value){}
 public void setOnClickPendingIntent(int id,PendingIntent pi){manual=pi;}
 public void setCompoundButtonChecked(int id,boolean value){checked=value;}
 public void setOnCheckedChangeResponse(int id,RemoteResponse r){toggle=r.pi;}
 public static class RemoteResponse {
  PendingIntent pi;
  public static RemoteResponse fromPendingIntent(PendingIntent pi){RemoteResponse r=new RemoteResponse();r.pi=pi;return r;}
 }
}''',
    'android/app/Notification.java': '''package android.app;
public class Notification {
 public static class Style {}
 public static class DecoratedCustomViewStyle extends Style {}
 public android.widget.RemoteViews big;
 public static class BigTextStyle extends Style {public BigTextStyle bigText(CharSequence cs){return this;}}
 public static class Action {
  public static class Builder {
   public Builder(android.graphics.drawable.Icon i,CharSequence t,PendingIntent p){}
   public Action build(){return new Action();}
  }
 }
 public static class Builder {
  public Builder(android.content.Context c,String id){}
  public Builder setSmallIcon(int i){return this;} public Builder setContentTitle(String s){return this;}
  public Builder setContentText(String s){return this;} public Builder setOngoing(boolean b){return this;}
  public Builder setAutoCancel(boolean b){return this;}
  public Builder setContentIntent(PendingIntent p){return this;}
  public Builder setStyle(Style s){return this;}
  public Builder setCustomBigContentView(android.widget.RemoteViews view){return this;}
  public Builder addAction(Action a){return this;}
  public Notification build(){return new Notification();}}}''',
    'android/app/NotificationChannel.java': 'package android.app; public class NotificationChannel {public NotificationChannel(String a,String b,int c){}}',
    'android/app/NotificationManager.java': '''package android.app;
public class NotificationManager {
 public static final int IMPORTANCE_LOW=2;
 public boolean notificationsEnabled=true;
 public void createNotificationChannel(NotificationChannel c){}
 public void notify(int i,Notification n){}
 public boolean areNotificationsEnabled(){return notificationsEnabled;}
 public boolean isNotificationListenerAccessGranted(android.content.ComponentName c){return true;}
}''',
    'android/R.java': '''package android;
public class R {public static class id {public static final int title=1,text1=2,button1=3,button2=4;}
 public static class drawable {public static final int stat_sys_data_bluetooth=1;}
 public static class style {public static final int Theme_Material_NoActionBar=2,Theme_Material_Light_NoActionBar=3;}
 public static class layout {public static final int simple_spinner_item=4,simple_spinner_dropdown_item=5;}
}''',
    'android/bluetooth/BluetoothDevice.java': '''package android.bluetooth;
public class BluetoothDevice {
 public static final String EXTRA_DEVICE="device";
 public static final String EXTRA_TRANSPORT="transport";
 public static final int TRANSPORT_BREDR=1,TRANSPORT_LE=2;
 public static final String ACTION_ACL_CONNECTED="android.bluetooth.device.action.ACL_CONNECTED";
 public static final String ACTION_ACL_DISCONNECTED="android.bluetooth.device.action.ACL_DISCONNECTED";
 private final String address,name;
 public BluetoothDevice(String a){this(a,"AirPods",null);}
 public BluetoothDevice(String a,String n){this(a,n,null);}
 private final Object[] uuids;
 public BluetoothDevice(String a,String n,Object[] u){address=a;name=n;uuids=u;}
 public String getAddress(){return address;}
 public String getName(){return name;}
 public Object[] getUuids(){return uuids;}
 @Override public boolean equals(Object o){return o instanceof BluetoothDevice&&address.equalsIgnoreCase(((BluetoothDevice)o).address);}
}''',
    'android/bluetooth/BluetoothAdapter.java': '''package android.bluetooth;
import java.util.*;
public class BluetoothAdapter {
 public static final String ACTION_STATE_CHANGED="android.bluetooth.adapter.action.STATE_CHANGED";
 public static final Set<BluetoothDevice> bonded=new LinkedHashSet<>();
 public static boolean checkBluetoothAddress(String s){return s!=null&&s.matches("[0-9A-F]{2}(:[0-9A-F]{2}){5}");}
 public BluetoothDevice getRemoteDevice(String a){return new BluetoothDevice(a);}
 public Set<BluetoothDevice> getBondedDevices(){return bonded;}
 public void closeProfileProxy(int k,BluetoothProfile p){}
 public boolean getProfileProxy(android.content.Context c,BluetoothProfile.ServiceListener l,int k){return true;}
 public boolean isEnabled(){return true;}
}''',
    'android/bluetooth/BluetoothManager.java': 'package android.bluetooth; import java.util.*; public class BluetoothManager {public BluetoothAdapter getAdapter(){return new BluetoothAdapter();} public List<BluetoothDevice> getConnectedDevices(int p){return Collections.emptyList();}}',
    'android/bluetooth/BluetoothProfile.java': '''package android.bluetooth;
public interface BluetoothProfile {
 int A2DP=2,HEADSET=1,GATT=7,STATE_CONNECTED=2,STATE_CONNECTING=1,STATE_DISCONNECTING=3,STATE_DISCONNECTED=0;
 String EXTRA_STATE="state";
 int getConnectionState(BluetoothDevice d);
 interface ServiceListener {void onServiceConnected(int k,BluetoothProfile p);void onServiceDisconnected(int k);}
}''',
    'android/bluetooth/BluetoothA2dp.java': 'package android.bluetooth; public class BluetoothA2dp {public static final String ACTION_CONNECTION_STATE_CHANGED="android.bluetooth.a2dp.profile.action.CONNECTION_STATE_CHANGED";}',
    'android/bluetooth/BluetoothHeadset.java': 'package android.bluetooth; public class BluetoothHeadset {public static final String ACTION_CONNECTION_STATE_CHANGED="android.bluetooth.headset.profile.action.CONNECTION_STATE_CHANGED",ACTION_AUDIO_STATE_CHANGED="android.bluetooth.headset.profile.action.AUDIO_STATE_CHANGED";}',
    'android/media/session/MediaSession.java': 'package android.media.session; public class MediaSession {public static class Token {}}',
    'android/media/session/PlaybackState.java': 'package android.media.session; public class PlaybackState {public static final int STATE_PAUSED=2,STATE_PLAYING=3,STATE_BUFFERING=6,STATE_CONNECTING=8;private final int s;public PlaybackState(int s){this.s=s;}public int getState(){return s;}public long getLastPositionUpdateTime(){return 0L;}}',
    'android/media/session/MediaController.java': 'package android.media.session; public class MediaController {public String getPackageName(){return "p";}public MediaSession.Token getSessionToken(){return new MediaSession.Token();}public PlaybackState getPlaybackState(){return new PlaybackState(0);}public void registerCallback(Callback c,android.os.Handler h){}public void unregisterCallback(Callback c){}public TransportControls getTransportControls(){return new TransportControls();}public static class Callback{public void onPlaybackStateChanged(PlaybackState s){}}public static class TransportControls{public void pause(){}public void play(){}}}',
    'android/media/session/MediaSessionManager.java': 'package android.media.session; import java.util.*; public class MediaSessionManager {public List<MediaController> getActiveSessions(android.content.ComponentName c){return Collections.emptyList();}public void addOnActiveSessionsChangedListener(OnActiveSessionsChangedListener l,android.content.ComponentName c,android.os.Handler h){}public void removeOnActiveSessionsChangedListener(OnActiveSessionsChangedListener l){}public interface OnActiveSessionsChangedListener{void onActiveSessionsChanged(List<MediaController> l);}}',
    'android/media/AudioManager.java': '''package android.media;
import java.util.*;
public class AudioManager {
 public static final int GET_DEVICES_OUTPUTS=2,MODE_NORMAL=0,MODE_IN_CALL=2,MODE_IN_COMMUNICATION=3;
 public interface OnModeChangedListener{void onModeChanged(int m);}
 public interface OnCommunicationDeviceChangedListener{void onCommunicationDeviceChanged(AudioDeviceInfo d);}
 public static abstract class AudioPlaybackCallback{public void onPlaybackConfigChanged(List<AudioPlaybackConfiguration> c){}}
 public AudioDeviceInfo[] getDevices(int f){return new AudioDeviceInfo[0];}
 public int getMode(){return MODE_NORMAL;}
 public boolean isMusicActive(){return true;}
 public AudioDeviceInfo getCommunicationDevice(){return null;}
 public List<AudioPlaybackConfiguration> getActivePlaybackConfigurations(){return Collections.emptyList();}
 public List<AudioDeviceInfo> getAudioDevicesForAttributes(AudioAttributes a){return Collections.emptyList();}
 public void registerAudioDeviceCallback(AudioDeviceCallback c,android.os.Handler h){}
 public void unregisterAudioDeviceCallback(AudioDeviceCallback c){}
 public void registerAudioPlaybackCallback(AudioPlaybackCallback c,android.os.Handler h){}
 public void unregisterAudioPlaybackCallback(AudioPlaybackCallback c){}
 public void addOnModeChangedListener(java.util.concurrent.Executor e,OnModeChangedListener l){}
 public void removeOnModeChangedListener(OnModeChangedListener l){}
 public void addOnCommunicationDeviceChangedListener(java.util.concurrent.Executor e,OnCommunicationDeviceChangedListener l){}
 public void removeOnCommunicationDeviceChangedListener(OnCommunicationDeviceChangedListener l){}
}''',
    'android/media/MediaMetadata.java': 'package android.media; public class MediaMetadata {}',
    'android/media/AudioAttributes.java': '''package android.media;
public class AudioAttributes {
 public static final int USAGE_UNKNOWN=0,USAGE_MEDIA=1,USAGE_GAME=14,CONTENT_TYPE_MUSIC=2;
 public int getUsage(){return USAGE_MEDIA;}
 public static class Builder{public Builder setUsage(int u){return this;}public Builder setContentType(int c){return this;}public AudioAttributes build(){return new AudioAttributes();}}
}''',
    'android/media/AudioDeviceInfo.java': '''package android.media;
public class AudioDeviceInfo {
 public static final int TYPE_BUILTIN_EARPIECE=1,TYPE_BUILTIN_SPEAKER=2,TYPE_WIRED_HEADSET=3,TYPE_WIRED_HEADPHONES=4,TYPE_BLUETOOTH_SCO=7,TYPE_BLUETOOTH_A2DP=8,TYPE_USB_DEVICE=11,TYPE_USB_HEADSET=22,TYPE_HEARING_AID=23,TYPE_BLE_HEADSET=26,TYPE_BLE_SPEAKER=27,TYPE_BLE_BROADCAST=30;
 public int getType(){return TYPE_UNKNOWN;} public static final int TYPE_UNKNOWN=0;
 public String getAddress(){return "";} public CharSequence getProductName(){return "";}
}''',
    'android/media/AudioDeviceCallback.java': 'package android.media; public abstract class AudioDeviceCallback {public void onAudioDevicesAdded(AudioDeviceInfo[] a){}public void onAudioDevicesRemoved(AudioDeviceInfo[] r){}}',
    'android/media/AudioPlaybackConfiguration.java': 'package android.media; public class AudioPlaybackConfiguration {public AudioAttributes getAudioAttributes(){return null;}public AudioDeviceInfo getAudioDeviceInfo(){return null;}}',
    'android/view/KeyEvent.java': 'package android.view; public class KeyEvent {}',
    'org/lsposed/hiddenapibypass/HiddenApiBypass.java': 'package org.lsposed.hiddenapibypass; public class HiddenApiBypass {public static boolean addHiddenApiExemptions(String... s){return true;}}',
    PACKAGE + 'LinkPodsUi.java': '''package local.airpods.handoffprobe;
import android.app.Activity;import android.widget.*;
final class LinkPodsUi {
 static final String HOME="home",EARBUD="earbud",SETTINGS="settings",DEVELOPER="developer";
 static final class DeviceOption {
  final String name,subtitle,address;final boolean isAirPods;
  DeviceOption(String name,String subtitle,String address,boolean isAirPods){
   this.name=name;this.subtitle=subtitle;this.address=address;this.isAirPods=isAirPods;
  }
 }
 interface Actions {
  void openBluetooth();void requestNearby();void openMediaAccess();void requestNotifications();
  void refreshDevices();void connectEarbuds();void enableHandoff();void disableHandoff();void manualHandoff();
  void stopConnection();void setRootlessSimulation(boolean enabled);void stopHandoff();void checkEnvironment();void prepareBridge();
  boolean setSetting(int id,int value);String deviceName();String connectionStatus();
  void runPrimaryAction(StatusSummary.PrimaryAction action);
  default void manualYield(){}
  default boolean isBleBatteryEnabled(){return false;}
  default void setBleBatteryEnabled(boolean enabled){}
  default java.util.List<DeviceOption> bondedDevices(){return java.util.Collections.emptyList();}
  default int selectedDeviceIndex(){return -1;}
  default void selectDevice(int index){}
 }
 final TextView environmentStatus,logOutput;
 final Actions actions;
 boolean lastNotifGranted;
 String lastNotice;
 LinkPodsUi(Activity a,Spinner p,Actions actions,String page){
  this.actions=actions;this.environmentStatus=new TextView(a);this.logOutput=new TextView(a);
 }
 String page(){return HOME;}
 void show(String page){}
 void openDevicePicker(){}
 void openDeveloperBridge(){}
 void showNotice(String text){this.lastNotice=text;}
 boolean back(){return false;}
 ArrayAdapter<String> deviceAdapter(java.util.List<String> labels){return new ArrayAdapter<>(null,0,labels);}
 void bind(EarbudSnapshot s,String a,SessionStatus st){}
 void bindAudio(SamsungAudioSnapshot s){}
 void bindCapabilities(ConnectionPolicy.Snapshot c,boolean m){}
 void bindSummary(StatusSummary s){}
 void bindBleBattery(BleBatteryPolicy.Snapshot s){}
 void bindRuntimeFlags(boolean bt,boolean media,boolean notif,boolean autoStart,boolean autoStartSuppressed){this.lastNotifGranted=notif;}
}''',
    PACKAGE + 'RootEnvironment.java': '''package local.airpods.handoffprobe;
class RootEnvironment {
 static final java.util.concurrent.ExecutorService WORK=new java.util.concurrent.AbstractExecutorService(){
  public void shutdown(){}public java.util.List<Runnable> shutdownNow(){return java.util.Collections.emptyList();}
  public boolean isShutdown(){return false;}public boolean isTerminated(){return false;}
  public boolean awaitTermination(long t,java.util.concurrent.TimeUnit u){return true;}
  public void execute(Runnable r){r.run();}
 };
 static int preparations;
 static boolean nextUsable=true,nextTempSupported=false;
 static RootAccess.Status nextStatus=RootAccess.Status.EXISTING_ROOT;
 static class Lease {boolean sameInstance(Lease l){return this==l;}}
 static class Prepared {
  boolean bridgeOwned,temporarySupported,temporaryAttempted;RootAccess.Result access;
  String targetAddress="",local="",adapterId="",missing="",diagnostic="";Lease lease=new Lease();
 }
 static boolean bridgeUsable(Prepared p){return nextUsable&&p!=null;}
 static boolean acceptBridge(Prepared p){return nextUsable&&p!=null;}
 static void queueBridgeStop(Prepared p){}
 static void markBridgeStopping(Prepared p){}
 static boolean stopOwnedBridge(Prepared p){return true;}
 static Prepared prepare(android.content.Context c,String a,boolean enable,boolean allowTemp){
  preparations++;
  Prepared p=new Prepared();
  p.targetAddress=a==null?"":a;p.local="AA:BB:CC:DD:EE:02";p.adapterId="sm-x810";
  p.bridgeOwned=nextUsable;p.temporarySupported=nextTempSupported;
  p.access=new RootAccess.Result(nextStatus);
  return p;
 }
}''',
    PACKAGE + 'BleBatteryScanner.java': '''package local.airpods.handoffprobe;
final class BleBatteryScanner {
 interface Listener { void onBleBatteryUpdated(BleBatteryPolicy.Snapshot snapshot); }
 private final BleBatteryPolicy policy=new BleBatteryPolicy();
 BleBatteryScanner(android.content.Context c,Listener l){}
 void setEnabled(boolean e){policy.setEnabled(e);}
 void setTarget(String a,AirPodsModels.Model m){policy.setTarget(a,BleBatteryParser.productIdForModel(m));}
 boolean hasPermission(){return false;}
 BleBatteryPolicy.Snapshot snapshot(String a){return policy.snapshot(a,0L);}
 void start(){}
 void stop(){}
}''',
    PACKAGE + 'AapProbe.java': '''package local.airpods.handoffprobe;
class AapProbe {
 interface Logger {void write(String m);}enum Failure {COMPATIBILITY_REQUIRED,OTHER}
 interface Listener {void ready();void packet(byte[] b);void ended();default void failure(Failure f){} default void diagnostic(String detail,boolean transientIo){}}
 AapProbe(android.bluetooth.BluetoothDevice d,Logger l,Listener x){}
 void sendPacketAsync(byte[] b,java.util.function.Consumer<Boolean> done){done.accept(true);}
 void sendPacketAsync(byte[] b,java.util.function.BooleanSupplier g,java.util.function.Consumer<Boolean> done){done.accept(true);}
 void requestState(){}void start(){}void stop(){}
}''',
    PACKAGE + 'MainActivityTest.java': '''package local.airpods.handoffprobe;
import android.Manifest;import android.app.*;import android.bluetooth.*;import android.content.*;import android.content.pm.*;import android.media.*;import android.media.session.*;import android.os.*;import android.provider.Settings;import android.widget.Toast;import java.lang.reflect.*;
public class MainActivityTest {
 static final String TARGET="AA:BB:CC:DD:EE:01",OTHER="AA:BB:CC:DD:EE:09",SELF="AA:BB:CC:DD:EE:02",PEER="AA:BB:CC:DD:EE:03";
 static void expect(boolean ok,String why){if(!ok)throw new AssertionError(why);}
 static Object get(Object o,String n)throws Exception{Field f=o.getClass().getDeclaredField(n);f.setAccessible(true);return f.get(o);}
 static void set(Object o,String n,Object v)throws Exception{Field f=o.getClass().getDeclaredField(n);f.setAccessible(true);f.set(o,v);}
 static MainActivity createActivity(Bundle state)throws Exception{
  return createActivity(new MainActivity(),state);
 }
 static MainActivity createActivity(MainActivity a,Bundle state)throws Exception{
  a.services.putIfAbsent(BluetoothManager.class,new BluetoothManager());
  a.services.putIfAbsent(NotificationManager.class,new NotificationManager());
  a.services.putIfAbsent(AudioManager.class,new AudioManager());
  a.serviceStarter=i->{if(HandoffService.current!=null)HandoffService.current.onStartCommand(i,0,1);};
  a.onCreate(state);
  return a;
 }
 static HandoffService runningService(String target,SessionMode mode)throws Exception{
  HandoffService s=new HandoffService();HandoffService.current=s;
  s.services.put(MediaSessionManager.class,new MediaSessionManager());
  s.services.put(NotificationManager.class,new NotificationManager());
  set(s,"adapter",new BluetoothAdapter());
  set(s,"audio",new AudioManager());
  set(s,"deviceConfig",DeviceConfig.create(target,SELF,PEER));
  set(s,"target",new BluetoothDevice(target));
  set(s,"mode",mode);
  return s;
 }
 public static void main(String[] args)throws Exception{
  BluetoothAdapter.bonded.clear();
  BluetoothAdapter.bonded.add(new BluetoothDevice(TARGET,"AirPods Pro"));
  BluetoothAdapter.bonded.add(new BluetoothDevice(OTHER,"Other Pods"));

  MainActivity simulation=createActivity(null);
  simulation.getSharedPreferences("devices",0).edit().putString("target",TARGET).putString("local",SELF).putString("peer",PEER).apply();
  LinkPodsUi.Actions simulationActions=((LinkPodsUi)get(simulation,"ui")).actions;
  simulationActions.setRootlessSimulation(true);
  simulationActions.checkEnvironment();simulationActions.prepareBridge();
  expect(RootEnvironment.preparations==0,"simulation blocks explicit Root checks and preparation");
  simulationActions.connectEarbuds();
  expect(simulation.startedServices.get(0).getStringExtra("local_mac").isEmpty(),"simulation hides cached identity");
  expect(BluetoothAutoStartReceiver.loadSavedConfig(simulation).peer.isEmpty(),"auto-start uses simulated identity");
  simulationActions.setRootlessSimulation(false);
  simulationActions.connectEarbuds();
  expect(SELF.equals(simulation.startedServices.get(1).getStringExtra("local_mac")),"restores local identity");
  simulation.onDestroy();
  // Scenario 1: AUTO_HANDOFF running -> reopen Activity fresh (null Bundle) -> prepareBridge preserves AUTO_HANDOFF.
  runningService(TARGET,SessionMode.AUTO_HANDOFF);
  RootEnvironment.nextUsable=true;RootEnvironment.nextTempSupported=false;RootEnvironment.nextStatus=RootAccess.Status.EXISTING_ROOT;
  MainActivity reopened=createActivity(null);
  ((LinkPodsUi)get(reopened,"ui")).actions.prepareBridge();
  expect(reopened.startedServices.size()==1,"prepareBridge starts service once");
  expect("AUTO_HANDOFF".equals(reopened.startedServices.get(0).getStringExtra(HandoffService.EXTRA_SESSION_MODE)),
   "reopened activity must preserve running AUTO_HANDOFF when preparing bridge");
  reopened.onDestroy();

  // Scenario 2: Temp root prompt path preserves fixed AUTO_HANDOFF for both positive and negative buttons.
  RootEnvironment.nextUsable=false;RootEnvironment.nextTempSupported=true;RootEnvironment.nextStatus=RootAccess.Status.UNSUPPORTED;
  MainActivity tempPrompt=createActivity(null);
  ((LinkPodsUi)get(tempPrompt,"ui")).actions.prepareBridge();
  expect(tempPrompt.startedServices.isEmpty(),"temporary root prompt pauses before starting service");
  expect(AlertDialog.lastPositive!=null&&AlertDialog.lastNegative!=null,"temporary root dialog exposes both actions");
  AlertDialog.lastNegative.onClick(null,0);
  expect(tempPrompt.startedServices.size()==1&&"AUTO_HANDOFF".equals(tempPrompt.startedServices.get(0).getStringExtra(HandoffService.EXTRA_SESSION_MODE)),
   "negative button ('仅连接耳机') keeps active AUTO_HANDOFF mode");
  RootEnvironment.nextUsable=true;RootEnvironment.nextStatus=RootAccess.Status.TEMPORARY_ROOT;
  AlertDialog.lastPositive.onClick(null,0);
  expect(tempPrompt.startedServices.size()==2&&"AUTO_HANDOFF".equals(tempPrompt.startedServices.get(1).getStringExtra(HandoffService.EXTRA_SESSION_MODE)),
   "positive button ('继续') keeps active AUTO_HANDOFF mode");
  tempPrompt.onDestroy();

  // Scenario 3: Foreign target selected (no active session for it) defaults bridge preparation to CONTROL_ONLY.
  MainActivity otherSelected=createActivity(null);
  ((LinkPodsUi)get(otherSelected,"ui")).actions.selectDevice(1);
  ((LinkPodsUi)get(otherSelected,"ui")).actions.prepareBridge();
  expect(otherSelected.startedServices.size()==1&&"CONTROL_ONLY".equals(otherSelected.startedServices.get(0).getStringExtra(HandoffService.EXTRA_SESSION_MODE)),
   "inactive target defaults bridge preparation to CONTROL_ONLY");
  otherSelected.onDestroy();

  // Scenario 4: No active service at all defaults bridge preparation to CONTROL_ONLY.
  HandoffService.current=null;
  MainActivity idle=createActivity(null);
  ((LinkPodsUi)get(idle,"ui")).actions.prepareBridge();
  expect(idle.startedServices.size()==1&&"CONTROL_ONLY".equals(idle.startedServices.get(0).getStringExtra(HandoffService.EXTRA_SESSION_MODE)),
   "idle service defaults bridge preparation to CONTROL_ONLY");

  // Scenario 5: onSaveInstanceState persists requested_mode across rotation.
  set(idle,"requestedMode",SessionMode.AUTO_HANDOFF);
  Bundle saved=new Bundle();
  idle.onSaveInstanceState(saved);
  expect("AUTO_HANDOFF".equals(saved.getString("requested_mode")),"onSaveInstanceState saves requested_mode");
  MainActivity rotated=createActivity(saved);
  expect(get(rotated,"requestedMode")==SessionMode.AUTO_HANDOFF,"onCreate restores requested_mode from savedInstanceState");
  idle.onDestroy();rotated.onDestroy();

  // Scenario 6: Fresh Activity recreation while service is running for OTHER device restores target & mode without restarting service or duplicating monitor.
  runningService(OTHER,SessionMode.AUTO_HANDOFF);
  MainActivity recovered=createActivity(null);
  expect(recovered.startedServices.isEmpty(),"reopening activity never calls startForegroundService");
  expect(get(recovered,"requestedMode")==SessionMode.AUTO_HANDOFF,"fresh reopen syncs AUTO_HANDOFF from running service");
  expect(((LinkPodsUi)get(recovered,"ui")).actions.selectedDeviceIndex()==1,
   "fresh reopen selects active service target OTHER in picker");
  SamsungAudioMonitor recoveredMonitor=(SamsungAudioMonitor)get(recovered,"localAudioMonitor");
  expect(!recoveredMonitor.isStarted(),"localAudioMonitor stays stopped while HandoffService monitor is active");
  recovered.onDestroy();

  // Scenario 7: When service is stopped, onStart starts localAudioMonitor and onStop releases it without starting service.
  HandoffService.current=null;
  MainActivity backgrounded=createActivity(null);
  SamsungAudioMonitor bgMonitor=(SamsungAudioMonitor)get(backgrounded,"localAudioMonitor");
  expect(bgMonitor.isStarted(),"idle activity starts localAudioMonitor while active");
  backgrounded.onStop();
  expect(!bgMonitor.isStarted(),"onStop stops localAudioMonitor when screen locks or app goes to background");
  backgrounded.onStart();
  expect(bgMonitor.isStarted()&&backgrounded.startedServices.isEmpty(),
   "onStart resumes localAudioMonitor without starting foreground service");
  backgrounded.onDestroy();
  expect(!bgMonitor.isStarted(),"onDestroy stops localAudioMonitor cleanly");

  MainActivity launcher=createActivity(null);
  launcher.onNewIntent(new Intent().putExtra(HandoffService.EXTRA_PENDING_ACTION,"ENABLE_HANDOFF"));
  expect(launcher.startedServices.isEmpty(),"exported launcher ignores notification commands");
  ((LinkPodsUi)get(launcher,"ui")).actions.runPrimaryAction(StatusSummary.PrimaryAction.MANUAL_HANDOFF);
  expect(((LinkPodsUi)get(launcher,"ui")).logOutput.getText().contains("控制服务未运行"),
   "MANUAL_HANDOFF primary action uses unified validation and feedback");
  ((LinkPodsUi)get(launcher,"ui")).actions.runPrimaryAction(StatusSummary.PrimaryAction.START_CONTROL);
  expect(launcher.startedServices.size()==1&&"CONTROL_ONLY".equals(
   launcher.startedServices.get(0).getStringExtra(HandoffService.EXTRA_SESSION_MODE)),
   "connect-earbuds summary action starts CONTROL_ONLY");
  launcher.onDestroy();

  HandoffService yieldedSvc=runningService(TARGET,SessionMode.AUTO_HANDOFF);
  Method watchMethod=HandoffService.class.getDeclaredMethod("watch");
  watchMethod.setAccessible(true);
  ((PlaybackWatch)watchMethod.invoke(yieldedSvc)).start();
  ((AudioLinkPolicy)get(yieldedSvc,"audioLink")).want(false,BluetoothProfile.STATE_DISCONNECTED);
  SessionStatus yieldedStatus=HandoffService.sessionStatus(TARGET);
  expect(yieldedStatus.audioYielded,"sessionStatus exposes audioYielded in AUTO_HANDOFF");
  expect(yieldedStatus.handoffDescription.contains("已让出"),"yielded handoffDescription mentions yielded state");
  HandoffService.current=null;

  MainActivity notification=createActivity(new MainActivity.NotificationEntry(),null);
  notification.onNewIntent(new Intent().putExtra(HandoffService.EXTRA_PENDING_ACTION,"ENABLE_HANDOFF"));
  expect(notification.startedServices.size()==1&&"AUTO_HANDOFF".equals(
   notification.startedServices.get(0).getStringExtra(HandoffService.EXTRA_SESSION_MODE)),
   "private notification entry executes the explicit Enable Handoff action");
  notification.onDestroy();

  MainActivity restored=new MainActivity.NotificationEntry();
  restored.setIntent(new Intent().putExtra(HandoffService.EXTRA_PENDING_ACTION,"ENABLE_HANDOFF"));
  createActivity(restored,new Bundle());
  restored.onStart();
  expect(restored.startedServices.isEmpty(),"restoring the notification activity does not rerun its action");
  restored.onDestroy();

  int savedSdk=Build.VERSION.SDK_INT;
  try {
   // API 32 (SDK_INT < 33) with system notifications disabled: reports false and opens app notification settings.
   Build.VERSION.SDK_INT=32;
   NotificationManager api32Nm=new NotificationManager();
   api32Nm.notificationsEnabled=false;
   MainActivity api32Disabled=new MainActivity();
   api32Disabled.services.put(NotificationManager.class,api32Nm);
   createActivity(api32Disabled,null);
   LinkPodsUi api32Ui=(LinkPodsUi)get(api32Disabled,"ui");
   expect(!api32Ui.lastNotifGranted,"API 32 must report notifications ungranted when areNotificationsEnabled is false");
   api32Ui.lastNotice=null;
   api32Ui.actions.requestNotifications();
   expect(api32Disabled.requestedPermissions.isEmpty(),"API 32 does not request POST_NOTIFICATIONS");
   expect(api32Disabled.startedActivities.size()==1
    && Settings.ACTION_APP_NOTIFICATION_SETTINGS.equals(api32Disabled.startedActivities.get(0).getAction())
    && "lp.pods".equals(api32Disabled.startedActivities.get(0).getStringExtra(Settings.EXTRA_APP_PACKAGE)),
    "API 32 with disabled notifications opens app notification settings");
   expect(api32Ui.lastNotice==null,"API 32 with disabled notifications does not show allowed notice");
   api32Nm.notificationsEnabled=true;
   api32Disabled.onStart();
   expect(api32Ui.lastNotifGranted,"API 32 reports notifications granted once areNotificationsEnabled is true");
   api32Ui.actions.requestNotifications();
   expect("通知权限已开启".equals(api32Ui.lastNotice)&&api32Disabled.startedActivities.size()==1,
    "API 32 with enabled notifications shows allowed notice without relaunching settings");
   api32Disabled.onDestroy();

   // API 33+ with POST_NOTIFICATIONS granted yet system notifications disabled: reports false and opens settings.
   Build.VERSION.SDK_INT=36;
   NotificationManager api36Nm=new NotificationManager();
   api36Nm.notificationsEnabled=false;
   MainActivity api36SysDisabled=new MainActivity();
   api36SysDisabled.services.put(NotificationManager.class,api36Nm);
   createActivity(api36SysDisabled,null);
   LinkPodsUi api36Ui=(LinkPodsUi)get(api36SysDisabled,"ui");
   expect(!api36Ui.lastNotifGranted,"API 33+ must report ungranted when areNotificationsEnabled is false");
   api36Ui.lastNotice=null;
   api36Ui.actions.requestNotifications();
   expect(api36SysDisabled.requestedPermissions.isEmpty(),"API 33+ skips runtime prompt when POST_NOTIFICATIONS is already granted");
   expect(api36SysDisabled.startedActivities.size()==1
    && Settings.ACTION_APP_NOTIFICATION_SETTINGS.equals(api36SysDisabled.startedActivities.get(0).getAction())
    && "lp.pods".equals(api36SysDisabled.startedActivities.get(0).getStringExtra(Settings.EXTRA_APP_PACKAGE)),
    "API 33+ with system-disabled notifications opens app notification settings");
   expect(api36Ui.lastNotice==null,"API 33+ with system-disabled notifications does not show allowed notice");
   api36SysDisabled.onDestroy();

   // API 33+ with POST_NOTIFICATIONS ungranted still requests runtime permission first.
   MainActivity api36RuntimeDenied=new MainActivity();
   api36RuntimeDenied.permissions.put(Manifest.permission.POST_NOTIFICATIONS,PackageManager.PERMISSION_DENIED);
   createActivity(api36RuntimeDenied,null);
   LinkPodsUi api36DeniedUi=(LinkPodsUi)get(api36RuntimeDenied,"ui");
   expect(!api36DeniedUi.lastNotifGranted,"API 33+ reports ungranted when POST_NOTIFICATIONS is denied");
   api36DeniedUi.lastNotice=null;
   api36DeniedUi.actions.requestNotifications();
   expect(api36RuntimeDenied.requestedPermissions.size()==1
    && Manifest.permission.POST_NOTIFICATIONS.equals(api36RuntimeDenied.requestedPermissions.get(0)[0]),
    "API 33+ requests POST_NOTIFICATIONS when runtime permission is ungranted");
   expect(api36RuntimeDenied.startedActivities.isEmpty()&&api36DeniedUi.lastNotice==null,
    "API 33+ runtime request does not fall back to settings or allowed notice");
   api36RuntimeDenied.onDestroy();
  } finally {
   Build.VERSION.SDK_INT=savedSdk;
  }

  // Renamed AirPods identified by Apple AAP SDP UUID must be preferred over name-only match.
  MainActivity uuidPicker=new MainActivity();
  java.util.List<BluetoothDevice> savedBonded=new java.util.ArrayList<>(BluetoothAdapter.bonded);
  try {
   BluetoothAdapter.bonded.clear();
   BluetoothAdapter.bonded.add(new BluetoothDevice("AA:BB:CC:DD:EE:11","Fake AirPod Speaker"));
   BluetoothAdapter.bonded.add(new BluetoothDevice("AA:BB:CC:DD:EE:22","我的耳机",new Object[]{AapPackets.AAP_UUID}));
   uuidPicker.services.put(BluetoothManager.class,new BluetoothManager());
   uuidPicker.services.put(NotificationManager.class,new NotificationManager());
   createActivity(uuidPicker,null);
   LinkPodsUi uuidUi=(LinkPodsUi)get(uuidPicker,"ui");
   expect(uuidUi.actions.selectedDeviceIndex()==1,
    "AAP SDP UUID auto-selects renamed AirPods ahead of name-only device");
   uuidPicker.onDestroy();
  } finally {
   BluetoothAdapter.bonded.clear();
   BluetoothAdapter.bonded.addAll(savedBonded);
  }

  System.out.println("PASS: main activity bridge preparation and session lifecycle recovery");
 }
}''',
}


class MainActivityBridgeTests(unittest.TestCase):
    def test_bridge_preparation_preserves_active_handoff_after_activity_recreation(self):
        jdk = Path(os.environ['JAVA_HOME']) / 'bin' if os.environ.get('JAVA_HOME') else None
        javac = shutil.which('javac', path=str(jdk) if jdk else None)
        java = shutil.which('java', path=str(jdk) if jdk else None)
        if not javac or not java:
            self.skipTest('JDK required')
        with tempfile.TemporaryDirectory(prefix='linkpods-activity-') as directory:
            output = Path(directory)
            files = []
            for name, content in STUBS.items():
                target = output / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding='utf-8')
                files.append(str(target))
            package = ROOT / 'apps/android/src' / PACKAGE
            names = ('RootlessPolicy', 'MainActivity', 'HandoffService', 'PlaybackListener', 'PlaybackWatch', 'ControlSession', 'SessionMode',
                     'SessionStatus', 'StatusSummary', 'StatusSummaryPolicy', 'AutoStartPolicy', 'BluetoothAutoStartReceiver', 'NotificationActionReceiver', 'ShortcutActionPolicy', 'WidgetStatePolicy',
                     'SamsungAudioMonitor', 'SamsungAudioSnapshot',
                     'SamsungAudioPolicy', 'RoutingPolicy', 'AudioLinkPolicy',
                     'PeerRoutingPolicy', 'DeviceConfig', 'ConnectionPolicy', 'RequestGate',
                     'RootAccess', 'RoutingPackets', 'AapPackets', 'SmartRouting',
                     'EarbudCommands', 'EarbudSnapshot', 'EarDetectionPolicy', 'AirPodsModels',
                     'AirPodsInformation', 'BackendPolicy', 'BleBatteryParser', 'BleBatteryPolicy')
            files += [str(package / (name + '.java')) for name in names]
            compiled = subprocess.run([javac, '-encoding', 'UTF-8', '-d', str(output), *files],
                                      capture_output=True, text=True, timeout=30)
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            result = subprocess.run([java, '-cp', str(output),
                                     'local.airpods.handoffprobe.MainActivityTest'],
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
