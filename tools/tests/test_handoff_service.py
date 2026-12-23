"""Run the production service lifecycle against host-only Android boundaries."""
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
 static boolean profileOnlyValue=true;
 static boolean profileOnly(){return profileOnlyValue;}
 static boolean optIn; static boolean enabled(android.content.Context c,String mac){return optIn;}
 static long idleDelayMs=5000L; static long idleReleaseDelayMs(android.content.Context c){return idleDelayMs;}
 static String submit(android.content.Context c,android.bluetooth.BluetoothDevice d,boolean connect){return "disabled";}
}''',
    PACKAGE + 'LinkPodsWidgetProvider.java': '''package local.airpods.handoffprobe;
public final class LinkPodsWidgetProvider {
 public static void requestUpdate(android.content.Context c){}
}''',
    'android/Manifest.java': '''package android;
public class Manifest { public static class permission {
 public static final String BLUETOOTH_CONNECT="android.permission.BLUETOOTH_CONNECT";
}}''',
    'android/content/pm/PackageManager.java': 'package android.content.pm; public class PackageManager {public static final int PERMISSION_GRANTED=0;}',
    'android/content/Context.java': '''package android.content;
import java.io.*; import java.util.*;
public class Context {
 public String getPackageName(){return "lp.pods";}
 public Context getResources(){return this;}
 public int getIdentifier(String name,String type,String pkg){return "notification_handoff".equals(name)?1:0;}
 public static final int MODE_PRIVATE=0,MODE_APPEND=32768,RECEIVER_EXPORTED=2;
 public final Map<Class<?>,Object> services=new HashMap<>();
 public int registeredReceivers,unregisteredReceivers;
 public BroadcastReceiver lastReceiver;
 public boolean bluetoothPermissionGranted=true,baseAttached=false;
 public final List<Intent> startedForegroundServices=new ArrayList<>();
 public final SharedPreferences prefs=new SharedPreferences();
 public <T>T getSystemService(Class<T> type){return type.cast(services.get(type));}
 public Context getApplicationContext(){return this;}
 public java.util.concurrent.Executor getMainExecutor(){return Runnable::run;}
 public int checkSelfPermission(String p){return bluetoothPermissionGranted?android.content.pm.PackageManager.PERMISSION_GRANTED:-1;}
 public void registerReceiver(BroadcastReceiver r,IntentFilter f){registeredReceivers++;lastReceiver=r;}
 public void registerReceiver(BroadcastReceiver r,IntentFilter f,int flags){registeredReceivers++;lastReceiver=r;}
 public void unregisterReceiver(BroadcastReceiver r){unregisteredReceivers++;}
 public FileOutputStream openFileOutput(String name,int mode)throws IOException{throw new IOException("host logging disabled");}
 public SharedPreferences getSharedPreferences(String name,int mode){return prefs;}
 public ComponentName startForegroundService(Intent i){startedForegroundServices.add(i);return null;}
 public ComponentName startService(Intent i){return null;}
 public boolean stopService(Intent i){return true;}
 public void startActivity(Intent i){}
}''',
    'android/content/SharedPreferences.java': '''package android.content;
import java.util.*;
public class SharedPreferences {
 public final Map<String,String> values=new HashMap<>();
 public final Map<String,Boolean> booleans=new HashMap<>();
 public String getString(String k,String d){return values.containsKey(k)?values.get(k):d;}
 public boolean getBoolean(String k,boolean d){return booleans.containsKey(k)?booleans.get(k):d;}
 public Editor edit(){return new Editor(this);}
 public static class Editor {
  private final SharedPreferences owner;
  Editor(SharedPreferences o){owner=o;}
  public Editor putString(String k,String v){owner.values.put(k,v);return this;}
  public Editor putBoolean(String k,boolean v){owner.booleans.put(k,v);return this;}
  public void apply(){}
 }}''',
    'android/content/Intent.java': '''package android.content;
import java.util.*;
public class Intent {
 public static final int FLAG_ACTIVITY_NEW_TASK=0x10000000,FLAG_ACTIVITY_CLEAR_TOP=0x04000000,FLAG_ACTIVITY_SINGLE_TOP=0x20000000;
 public Class<?> component;
 private String action;
 private final Map<String,Object> extras=new HashMap<>();
 public Intent(){}
 public Intent(String a){action=a;}
 public Intent(Context c,Class<?> cls){component=cls;}
 public String getAction(){return action;}
 public Intent setAction(String a){action=a;return this;}
 public Intent addFlags(int f){return this;}
 public Intent putExtra(String k,String v){extras.put(k,v);return this;}
 public Intent putExtra(String k,boolean v){extras.put(k,v);return this;}
 public Intent putExtra(String k,int v){extras.put(k,v);return this;}
 public Intent putExtra(String k,Object v){extras.put(k,v);return this;}
 public boolean hasExtra(String k){return extras.containsKey(k);}
 public void removeExtra(String k){extras.remove(k);}
 public String getStringExtra(String k){return (String)extras.get(k);}
 public boolean getBooleanExtra(String k,boolean d){return extras.containsKey(k)?(Boolean)extras.get(k):d;}
 public int getIntExtra(String k,int d){return extras.containsKey(k)?(Integer)extras.get(k):d;}
 public <T>T getParcelableExtra(String k){return (T)extras.get(k);}
 public <T>T getParcelableExtra(String k,Class<T> t){return t.cast(extras.get(k));}
}''',
    'android/content/ComponentName.java': 'package android.content; public class ComponentName {public ComponentName(Context c,Class<?> t){if(!c.baseAttached)throw new NullPointerException("base context not attached");}}',
    'android/content/IntentFilter.java': 'package android.content; public class IntentFilter {public IntentFilter(){}public IntentFilter(String a){}public void addAction(String a){}}',
    'android/content/BroadcastReceiver.java': 'package android.content; public abstract class BroadcastReceiver {public abstract void onReceive(Context c,Intent i); public final PendingResult goAsync(){return new PendingResult();} public static class PendingResult {public void finish(){}}}',
    'android/service/notification/NotificationListenerService.java': '''package android.service.notification;
public class NotificationListenerService {
 public void onListenerConnected(){}
 public void onListenerDisconnected(){}
}''',
    'android/app/Service.java': '''package android.app;
public class Service extends android.content.Context {
 public static final int START_NOT_STICKY=2;
 public boolean stopRequested;
 public void onCreate(){} public void onDestroy(){} public void stopSelf(){stopRequested=true;}
 public void startForeground(int id,Notification n){}
 public int onStartCommand(android.content.Intent i,int flags,int id){return 2;}
 public android.os.IBinder onBind(android.content.Intent i){return null;}
}''',
    'android/graphics/drawable/Icon.java': 'package android.graphics.drawable; public class Icon {}',
    'android/app/PendingIntent.java': '''package android.app;
public class PendingIntent {
 public static final int FLAG_UPDATE_CURRENT=134217728,FLAG_IMMUTABLE=67108864,FLAG_MUTABLE=33554432;
 public final android.content.Intent intent;
 public final boolean activity;
 private PendingIntent(android.content.Intent i,boolean a){intent=i;activity=a;}
 public static PendingIntent getActivity(android.content.Context c,int r,android.content.Intent i,int f){return new PendingIntent(i,true);}
 public static PendingIntent getBroadcast(android.content.Context c,int r,android.content.Intent i,int f){return new PendingIntent(i,false);}
}''',
    'local/airpods/handoffprobe/MainActivity.java': 'package local.airpods.handoffprobe; public class MainActivity {public static final class NotificationEntry extends MainActivity {}}',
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
import java.util.*;
public class Notification {
 public String title="",text="";
 public PendingIntent contentIntent;
 public final List<String> actionTitles=new ArrayList<>();
 public final List<PendingIntent> actionIntents=new ArrayList<>();
 public static class Style {}
 public static class DecoratedCustomViewStyle extends Style {}
 public android.widget.RemoteViews big;
 public static class BigTextStyle extends Style {public BigTextStyle bigText(CharSequence cs){return this;}}
 public static class Action {
  public final String title;
  public final PendingIntent intent;
  Action(String t,PendingIntent p){title=t;intent=p;}
  public static class Builder {
   private final String title;
   private final PendingIntent intent;
   public Builder(android.graphics.drawable.Icon i,CharSequence t,PendingIntent p){title=t==null?"":t.toString();intent=p;}
   public Action build(){return new Action(title,intent);}
  }
 }
 public static class Builder {
  private final Notification n=new Notification();
  public Builder(android.content.Context c,String id){}
  public Builder setSmallIcon(int i){return this;}
  public Builder setContentTitle(String s){n.title=s==null?"":s;return this;}
  public Builder setContentText(String s){n.text=s==null?"":s;return this;}
  public Builder setOngoing(boolean b){return this;}
  public Builder setAutoCancel(boolean b){return this;}
  public Builder setContentIntent(PendingIntent p){n.contentIntent=p;return this;}
  public Builder setStyle(Style s){return this;}
  public Builder setCustomBigContentView(android.widget.RemoteViews view){n.big=view;return this;}
  public Builder addAction(Action a){if(a!=null){n.actionTitles.add(a.title);n.actionIntents.add(a.intent);}return this;}
  public Notification build(){return n;}}}''',
    'android/app/NotificationChannel.java': 'package android.app; public class NotificationChannel {public NotificationChannel(String a,String b,int c){}}',
    'android/app/NotificationManager.java': '''package android.app;
public class NotificationManager {
 public static final int IMPORTANCE_LOW=2;
 public boolean notificationAccessGranted=true;
 public int lastNotifyId=-1;
 public Notification lastNotification;
 public void createNotificationChannel(NotificationChannel c){}
 public void notify(int i,Notification n){lastNotifyId=i;lastNotification=n;}
 public boolean isNotificationListenerAccessGranted(android.content.ComponentName c){return notificationAccessGranted;}
}''',
    'android/R.java': 'package android; public class R {public static class id {public static final int title=1,text1=2,button1=3,button2=4;}public static class drawable {public static final int stat_sys_data_bluetooth=1;}}',
    'android/bluetooth/BluetoothAdapter.java': '''package android.bluetooth;
import java.util.*;
public class BluetoothAdapter {
 public static final String ACTION_STATE_CHANGED="android.bluetooth.adapter.action.STATE_CHANGED";
 public int proxyRequests;
 public boolean enabled=true;
 public BluetoothProfile.ServiceListener lastA2dpListener,lastHeadsetListener;
 public final List<BluetoothProfile> closedProxies=new ArrayList<>();
 public static boolean checkBluetoothAddress(String s){return s!=null&&s.matches("[0-9A-F]{2}(:[0-9A-F]{2}){5}");}
 public BluetoothDevice getRemoteDevice(String a){return new BluetoothDevice(a);}
 public void closeProfileProxy(int k,BluetoothProfile p){if(p!=null)closedProxies.add(p);}
 public boolean getProfileProxy(android.content.Context c,BluetoothProfile.ServiceListener l,int k){
  proxyRequests++;
  if(k==BluetoothProfile.A2DP)lastA2dpListener=l;
  if(k==BluetoothProfile.HEADSET)lastHeadsetListener=l;
  return true;
 }
 public boolean isEnabled(){return enabled;}
}''',
    'android/bluetooth/BluetoothDevice.java': '''package android.bluetooth;
public class BluetoothDevice {
 public static final String EXTRA_DEVICE="device";
 public static final String EXTRA_TRANSPORT="transport";
 public static final int TRANSPORT_BREDR=1,TRANSPORT_LE=2;
 public static final String ACTION_ACL_CONNECTED="android.bluetooth.device.action.ACL_CONNECTED";
 public static final String ACTION_ACL_DISCONNECTED="android.bluetooth.device.action.ACL_DISCONNECTED";
 public final String address;public BluetoothDevice(String a){address=a;}public String getAddress(){return address;}}''',
    'android/bluetooth/BluetoothA2dp.java': 'package android.bluetooth; public class BluetoothA2dp {public static final String ACTION_CONNECTION_STATE_CHANGED="android.bluetooth.a2dp.profile.action.CONNECTION_STATE_CHANGED";}',
    'android/bluetooth/BluetoothHeadset.java': 'package android.bluetooth; public class BluetoothHeadset {public static final String ACTION_CONNECTION_STATE_CHANGED="android.bluetooth.headset.profile.action.CONNECTION_STATE_CHANGED",ACTION_AUDIO_STATE_CHANGED="android.bluetooth.headset.profile.action.AUDIO_STATE_CHANGED";}',
    'android/bluetooth/BluetoothManager.java': '''package android.bluetooth;
import java.util.*;
public class BluetoothManager {
 public final BluetoothAdapter adapter=new BluetoothAdapter();
 public BluetoothAdapter getAdapter(){return adapter;}
 public List<BluetoothDevice> getConnectedDevices(int profile){return Collections.emptyList();}
}''',
    'android/bluetooth/BluetoothProfile.java': '''package android.bluetooth;
public interface BluetoothProfile {
 int A2DP=2,HEADSET=1,GATT=7,STATE_DISCONNECTED=0,STATE_CONNECTING=1,STATE_CONNECTED=2,STATE_DISCONNECTING=3;
 String EXTRA_STATE="state";
 int getConnectionState(BluetoothDevice d);
 interface ServiceListener {void onServiceConnected(int k,BluetoothProfile p);void onServiceDisconnected(int k);}
}''',
    'android/media/session/MediaSession.java': 'package android.media.session; public class MediaSession {public static class Token {}}',
    'android/media/session/PlaybackState.java': '''package android.media.session;
public class PlaybackState {public static final int STATE_PAUSED=2,STATE_PLAYING=3,STATE_BUFFERING=6,STATE_CONNECTING=8;
 private final int state;private final long updateTime;
 public PlaybackState(int s){this(s,0L);}
 public PlaybackState(int s,long t){state=s;updateTime=t;}
 public int getState(){return state;}
 public long getLastPositionUpdateTime(){return updateTime;}}''',
    'android/media/session/MediaController.java': '''package android.media.session;
import java.util.*;
public class MediaController {
 public final Set<Callback> callbacks=new HashSet<>(); public int registered,unregistered,paused,played;
 private int playbackState=3;
 private String pkg="host.player";
 private final MediaSession.Token token=new MediaSession.Token();
 public MediaController(){}
 public MediaController(int state){playbackState=state;}
 public MediaController(String pkg,int state){this.pkg=pkg;this.playbackState=state;}
 public String getPackageName(){return pkg;}
 public MediaSession.Token getSessionToken(){return token;}
 public PlaybackState getPlaybackState(){return new PlaybackState(playbackState);}
 public void setPlaybackState(int state){playbackState=state;}
 public void registerCallback(Callback c,android.os.Handler h){callbacks.add(c);registered++;}
 public void unregisterCallback(Callback c){callbacks.remove(c);unregistered++;}
 public TransportControls getTransportControls(){return new TransportControls(this);}
 public static class Callback {public void onPlaybackStateChanged(PlaybackState s){}}
 public static class TransportControls {
  private final MediaController owner;
  TransportControls(MediaController o){owner=o;}
  public void pause(){owner.paused++;}
  public void play(){owner.played++;}
 }
}''',
    'android/media/session/MediaSessionManager.java': '''package android.media.session;
import java.util.*;
public class MediaSessionManager {
 public List<MediaController> active=new ArrayList<>();public boolean rejectRegistration;public int added,removed;
 public OnActiveSessionsChangedListener lastListener;
 public List<MediaController> getActiveSessions(android.content.ComponentName c){return active;}
 public void addOnActiveSessionsChangedListener(OnActiveSessionsChangedListener l,android.content.ComponentName c,android.os.Handler h){
  if(rejectRegistration)throw new SecurityException("permission revoked");
  added++;lastListener=l;
 }
 public void removeOnActiveSessionsChangedListener(OnActiveSessionsChangedListener l){removed++;}
 public interface OnActiveSessionsChangedListener {void onActiveSessionsChanged(List<MediaController> l);}
}''',
    'android/media/AudioManager.java': '''package android.media;
import java.util.*;
public class AudioManager {
 public static final int GET_DEVICES_OUTPUTS=2,MODE_NORMAL=0,MODE_IN_CALL=2,MODE_IN_COMMUNICATION=3;
 public interface OnModeChangedListener {void onModeChanged(int mode);}
 public interface OnCommunicationDeviceChangedListener {void onCommunicationDeviceChanged(AudioDeviceInfo device);}
 public static abstract class AudioPlaybackCallback {public void onPlaybackConfigChanged(List<AudioPlaybackConfiguration> configs){}}
 public AudioDeviceInfo[] outputs=new AudioDeviceInfo[0];
 public AudioDeviceInfo communicationDevice;
 public List<AudioPlaybackConfiguration> playbacks=Collections.emptyList();
 public List<AudioDeviceInfo> attributesDevices=Collections.emptyList();
 public int mode=MODE_NORMAL,deviceCallbacks,playbackCallbacks,modeListeners,commListeners;
 public boolean musicActive=true;
 public AudioDeviceInfo[] getDevices(int f){return outputs;}
 public int getMode(){return mode;}
 public boolean isMusicActive(){return musicActive;}
 public AudioDeviceInfo getCommunicationDevice(){return communicationDevice;}
 public List<AudioPlaybackConfiguration> getActivePlaybackConfigurations(){return playbacks;}
 public List<AudioDeviceInfo> getAudioDevicesForAttributes(AudioAttributes a){return attributesDevices;}
 public void registerAudioDeviceCallback(AudioDeviceCallback c,android.os.Handler h){deviceCallbacks++;}
 public void unregisterAudioDeviceCallback(AudioDeviceCallback c){deviceCallbacks--;}
 public void registerAudioPlaybackCallback(AudioPlaybackCallback c,android.os.Handler h){playbackCallbacks++;}
 public void unregisterAudioPlaybackCallback(AudioPlaybackCallback c){playbackCallbacks--;}
 public void addOnModeChangedListener(java.util.concurrent.Executor e,OnModeChangedListener l){modeListeners++;}
 public void removeOnModeChangedListener(OnModeChangedListener l){modeListeners--;}
 public void addOnCommunicationDeviceChangedListener(java.util.concurrent.Executor e,OnCommunicationDeviceChangedListener l){commListeners++;}
 public void removeOnCommunicationDeviceChangedListener(OnCommunicationDeviceChangedListener l){commListeners--;}
}''',
    'android/media/MediaMetadata.java': 'package android.media; public class MediaMetadata {}',
    'android/media/AudioAttributes.java': '''package android.media;
public class AudioAttributes {
 public static final int USAGE_UNKNOWN=0,USAGE_MEDIA=1,USAGE_GAME=14,CONTENT_TYPE_MUSIC=2;
 private final int usage;
 public AudioAttributes(){this(USAGE_MEDIA);}
 public AudioAttributes(int u){usage=u;}
 public int getUsage(){return usage;}
 public static class Builder {
  private int usage=USAGE_MEDIA;
  public Builder setUsage(int u){usage=u;return this;}
  public Builder setContentType(int c){return this;}
  public AudioAttributes build(){return new AudioAttributes(usage);}
 }
}''',
    'android/media/AudioDeviceInfo.java': '''package android.media;
public class AudioDeviceInfo {
 public static final int TYPE_BUILTIN_EARPIECE=1,TYPE_BUILTIN_SPEAKER=2,TYPE_WIRED_HEADSET=3,TYPE_WIRED_HEADPHONES=4,TYPE_BLUETOOTH_SCO=7,TYPE_BLUETOOTH_A2DP=8,TYPE_USB_DEVICE=11,TYPE_USB_HEADSET=22,TYPE_HEARING_AID=23,TYPE_BLE_HEADSET=26,TYPE_BLE_SPEAKER=27,TYPE_BLE_BROADCAST=30;
 public final int type; public final String address,name;
 public AudioDeviceInfo(int t,String a,String n){type=t;address=a;name=n;}
 public int getType(){return type;}
 public String getAddress(){return address;}
 public CharSequence getProductName(){return name;}
}''',
    'android/media/AudioDeviceCallback.java': 'package android.media; public abstract class AudioDeviceCallback {public void onAudioDevicesAdded(AudioDeviceInfo[] a){}public void onAudioDevicesRemoved(AudioDeviceInfo[] r){}}',
    'android/media/AudioPlaybackConfiguration.java': '''package android.media;
public class AudioPlaybackConfiguration {
 public AudioAttributes attrs; public AudioDeviceInfo device;
 public AudioAttributes getAudioAttributes(){return attrs;}
 public AudioDeviceInfo getAudioDeviceInfo(){return device;}
}''',
    'android/view/KeyEvent.java': 'package android.view; public class KeyEvent {}',
    'android/os/IBinder.java': 'package android.os; public interface IBinder {}',
    'android/os/Build.java': 'package android.os; public class Build {public static class VERSION {public static final int SDK_INT=36;}}',
    'android/os/Looper.java': 'package android.os; public class Looper {public static Looper getMainLooper(){return new Looper();}}',
    'android/os/SystemClock.java': '''package android.os;
public class SystemClock {
 public static long now;
 public static long elapsedRealtime(){return now;}
}''',
    'android/os/Handler.java': '''package android.os;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
public class Handler {
 public boolean hasCallbacks(Runnable r){return false;}
 private static class Scheduled {
  final Runnable runnable;
  final long dueAt;
  Scheduled(Runnable runnable,long dueAt){this.runnable=runnable;this.dueAt=dueAt;}
 }
 private final List<Scheduled> delayed=new ArrayList<>();
 private long now;
 public Handler(Looper l){}public boolean post(Runnable r){r.run();return true;}
 public boolean postDelayed(Runnable r,long d){delayed.add(new Scheduled(r,now+d));return true;}
 public void removeCallbacks(Runnable r){delayed.removeIf(task->task.runnable==r);}
 public void advanceBy(long ms){
  long until=now+ms;
  while(!delayed.isEmpty()){
   Scheduled next=delayed.stream().min(Comparator.comparingLong(task->task.dueAt)).get();
   if(next.dueAt>until)break;
   delayed.remove(next);
   now=next.dueAt;
   next.runnable.run();
  }
  now=until;
 }
 public void flushDelayed(){
  long lastDue=delayed.stream().mapToLong(task->task.dueAt).max().orElse(now);
  advanceBy(lastDue-now);
 }
 public void removeCallbacksAndMessages(Object t){delayed.clear();}
}''',
    'android/util/Log.java': 'package android.util; public class Log {public static int i(String t,String m){return 0;}public static int e(String t,String m,Throwable e){return 0;}}',
    'org/lsposed/hiddenapibypass/HiddenApiBypass.java': 'package org.lsposed.hiddenapibypass; public class HiddenApiBypass {public static boolean addHiddenApiExemptions(String... s){return true;}}',
    PACKAGE + 'RootEnvironment.java': '''package local.airpods.handoffprobe;
class RootEnvironment {
 static final java.util.concurrent.ExecutorService WORK=java.util.concurrent.Executors.newSingleThreadExecutor();
 static final java.util.List<Prepared> stoppedBridges=new java.util.ArrayList<>();
 static boolean nextBridgeUsable=false,nextAcceptBridge=false;
 static class Lease {boolean sameInstance(Lease l){return this==l;}}
 static class Prepared {boolean bridgeOwned;String targetAddress="",local="",adapterId="",missing="",diagnostic="";Lease lease=new Lease();}
 static boolean bridgeUsable(Prepared p){return nextBridgeUsable&&p!=null;}
 static boolean acceptBridge(Prepared p){return nextAcceptBridge&&p!=null;}
 static void queueBridgeStop(Prepared p){if(p!=null&&p.bridgeOwned)stoppedBridges.add(p);}
 static void markBridgeStopping(Prepared p){}
 static boolean stopOwnedBridge(Prepared p){if(p!=null&&p.bridgeOwned)stoppedBridges.add(p);return true;}
 static Prepared prepare(android.content.Context c,String a,boolean r,boolean t){throw new AssertionError("unexpected Root request");}
}''',
    PACKAGE + 'AapProbe.java': '''package local.airpods.handoffprobe;
class AapProbe {
 interface Logger {void write(String m);}enum Failure {COMPATIBILITY_REQUIRED,OTHER}
 interface Listener {void ready();void packet(byte[] b);void ended();default void failure(Failure f){} default void diagnostic(String detail,boolean transientIo){}}
 static final java.util.List<AapProbe> created=new java.util.ArrayList<>();
 static boolean failStart=false;
 final Listener listener;
 final java.util.List<byte[]> packets=new java.util.ArrayList<>();
 final java.util.List<Runnable> queued=new java.util.ArrayList<>();boolean holdWrites;
 int started,stopped;
 AapProbe(android.bluetooth.BluetoothDevice d,Logger l,Listener x){listener=x;created.add(this);}
 void sendPacketAsync(byte[] b,java.util.function.Consumer<Boolean> done){sendPacketAsync(b,()->true,done);}
 void sendPacketAsync(byte[] b,java.util.function.BooleanSupplier guard,java.util.function.Consumer<Boolean> done){
  Runnable task=()->{boolean ok=guard.getAsBoolean();if(ok)packets.add(b);done.accept(ok);};
  if(holdWrites)queued.add(task);else task.run();
 }
 void flush(){for(Runnable task:new java.util.ArrayList<>(queued))task.run();queued.clear();}
 void requestState(){}
 void start(){started++;if(failStart)throw new AssertionError("ready connection must be reused");}
 void stop(){stopped++;}
}''',
    PACKAGE + 'HandoffLifecycleTest.java': '''package local.airpods.handoffprobe;
import android.app.*;import android.bluetooth.*;import android.content.*;import android.media.*;import android.media.session.*;import android.os.*;import java.lang.reflect.*;import java.util.*;
public class HandoffLifecycleTest {
 static final String TARGET="AA:BB:CC:DD:EE:01",SELF="AA:BB:CC:DD:EE:02",PEER="AA:BB:CC:DD:EE:03";
 static void expect(boolean b,String why){if(!b)throw new AssertionError(why);}
 static void playback(MediaController player,int state){
  player.setPlaybackState(state);
  player.callbacks.iterator().next().onPlaybackStateChanged(new PlaybackState(state));
 }
 static Object get(Object o,String n)throws Exception{Field f=o.getClass().getDeclaredField(n);f.setAccessible(true);return f.get(o);}
 static void set(Object o,String n,Object v)throws Exception{Field f=o.getClass().getDeclaredField(n);f.setAccessible(true);f.set(o,v);}
 static HandoffService service(MediaSessionManager manager)throws Exception{
  HandoffService s=new HandoffService();s.baseAttached=true;HandoffService.current=s;s.services.put(MediaSessionManager.class,manager);
  AudioManager audio=new AudioManager();
  s.services.put(AudioManager.class,audio);
  s.services.put(BluetoothManager.class,new BluetoothManager());
  s.services.put(NotificationManager.class,new NotificationManager());
  set(s,"adapter",new BluetoothAdapter());
  set(s,"audio",audio);
  return s;
 }
 static void enableTargetOutputRoute(HandoffService s)throws Exception{
  AudioManager audio=(AudioManager)get(s,"audio");
  audio.attributesDevices=Collections.singletonList(new AudioDeviceInfo(AudioDeviceInfo.TYPE_BLUETOOTH_A2DP,TARGET,"AirPods"));
  SamsungAudioMonitor monitor=(SamsungAudioMonitor)get(s,"audioMonitor");
  if(monitor==null){
   SamsungAudioMonitor.Listener l=(SamsungAudioMonitor.Listener)get(s,"audioMonitorListener");
   monitor=new SamsungAudioMonitor(s,(Handler)get(s,"handler"),l);
   set(s,"audioMonitor",monitor);
   monitor.start();
   monitor.setTargetAddress(TARGET);
  }
 }
 static void upgradeWithLocalIdentity(boolean initiallyKnown)throws Exception{
  AapProbe.failStart=false;AapProbe.created.clear();
  HandoffService s=service(new MediaSessionManager());
  enableTargetOutputRoute(s);
  Intent initial=new Intent().putExtra("address",TARGET)
   .putExtra("local_mac",initiallyKnown?SELF:"").putExtra("peer_address",PEER)
   .putExtra(HandoffService.EXTRA_SESSION_MODE,"CONTROL_ONLY");
  s.onStartCommand(initial,0,1);
  expect(AapProbe.created.size()==1,"initial start creates one probe");
  AapProbe probe=AapProbe.created.get(0);
  probe.listener.ready();
  AapProbe.failStart=true;
  ((Set<String>)get(s,"peers")).add(PEER);
  ((RoutingPolicy)get(s,"policy")).onPlayback("pending.player",3);
  Intent request=new Intent().putExtra("address",TARGET).putExtra("local_mac",SELF).putExtra("peer_address",PEER)
   .putExtra(HandoffService.EXTRA_SESSION_MODE,"AUTO_HANDOFF");
  s.onStartCommand(request,0,2);
  expect(AapProbe.created.size()==1&&probe.stopped==0,"mode upgrade must reuse ready control session");
  boolean announced=false,media=false,take=false,autoHijack=false,manualRoute=false;
  byte[] expected=RoutingPackets.announce(SELF,PEER);
  for(byte[] packet:probe.packets){
   if(Arrays.equals(packet,expected))announced=true;
   if(Arrays.equals(packet,RoutingPackets.mediaInformation(SELF,PEER,true)))media=true;
   if(Arrays.equals(packet,RoutingPackets.ownership(true)))take=true;
   if(Arrays.equals(packet,RoutingPackets.hijack(PEER,"Hijackv2")))autoHijack=true;
   if(Arrays.equals(packet,RoutingPackets.hijack(PEER,"ManualRoute")))manualRoute=true;
  }
  expect(announced,"upgrade must announce known peer using current local address");
  expect(media,"upgrade must send current media state after announcing peer");
  expect(take,"upgrade must finish pending take without a fresh peer list");
  expect(autoHijack&&!manualRoute,"automatic take must stay reclaimable by the peer (Hijackv2, not ManualRoute)");
 }
 static void modeRoundTripInvalidatesQueuedRouting()throws Exception{
  AapProbe.failStart=false;AapProbe.created.clear();
  HandoffService s=service(new MediaSessionManager());
  s.onStartCommand(new Intent().putExtra("address",TARGET).putExtra("local_mac",SELF).putExtra("peer_address",PEER)
   .putExtra(HandoffService.EXTRA_SESSION_MODE,"AUTO_HANDOFF"),0,1);
  AapProbe probe=AapProbe.created.get(0);
  probe.listener.ready();
  AapProbe.failStart=true;
  probe.holdWrites=true;
  byte[] packet=RoutingPackets.ownership(true);
  expect(HandoffService.manualHandoff(TARGET),"ready handoff queues routing");
  Intent request=new Intent().putExtra("address",TARGET).putExtra("local_mac",SELF).putExtra("peer_address",PEER);
  s.onStartCommand(request.putExtra(HandoffService.EXTRA_SESSION_MODE,"CONTROL_ONLY"),0,2);
  s.onStartCommand(request.putExtra(HandoffService.EXTRA_SESSION_MODE,"AUTO_HANDOFF"),0,3);
  probe.flush();
  expect(probe.packets.isEmpty(),"service mode round trip must invalidate routing already queued on the reused session");
  expect(HandoffService.manualHandoff(TARGET),"round trip leaves handoff ready");
  probe.flush();
  expect(probe.packets.size()==1&&Arrays.equals(probe.packets.get(0),packet),"fresh routing after mode round trip must work");
 }
 static void permissionRevokeAndRestoreResumesHandoff()throws Exception{
  AapProbe.failStart=false;AapProbe.created.clear();
  MediaSessionManager manager=new MediaSessionManager();
  NotificationManager nm=new NotificationManager();
  nm.notificationAccessGranted=false;
  HandoffService s=service(manager);s.services.put(NotificationManager.class,nm);
  enableTargetOutputRoute(s);
  s.onStartCommand(new Intent().putExtra("address",TARGET).putExtra("local_mac",SELF).putExtra("peer_address",PEER)
   .putExtra(HandoffService.EXTRA_SESSION_MODE,"AUTO_HANDOFF"),0,1);
  AapProbe probe=AapProbe.created.get(0);
  probe.listener.ready();
  AapProbe.failStart=true;
  ((Set<String>)get(s,"peers")).add(PEER);

  nm.notificationAccessGranted=true;
  PlaybackListener listener=new PlaybackListener();
  listener.onListenerConnected();
  expect(manager.added==1,"initial grant registers media listener once");
  expect(HandoffService.sessionStatus(TARGET).handoffDescription.contains("运行中"),"UI reports handoff running when watch active");
  expect(!nm.lastNotification.title.contains("需要媒体监听权限"),"grant updates the notification immediately");

  // Path 1: Android revokes access -> removes server listener and emits empty list.
  nm.notificationAccessGranted=false;
  manager.lastListener.onActiveSessionsChanged(Collections.emptyList());
  expect(manager.removed==1,"revoked empty-list callback removes old listener registration");
  expect(HandoffService.sessionStatus(TARGET).handoffDescription.contains("等待媒体权限"),"UI reports waiting for media access after revocation");

  // Re-grant -> onListenerConnected must register a fresh listener.
  nm.notificationAccessGranted=true;
  listener.onListenerConnected();
  expect(manager.added==2,"re-grant registers a fresh media listener");
  expect(HandoffService.sessionStatus(TARGET).handoffDescription.contains("运行中"),"UI reports running again after re-grant");

  // Path 2: onListenerDisconnected revokes access while playing -> sends mediaInformation(false) too.
  MediaController playingBeforeDisconnect=new MediaController(PlaybackState.STATE_PLAYING);
  manager.active.clear();manager.active.add(playingBeforeDisconnect);
  manager.lastListener.onActiveSessionsChanged(Collections.singletonList(playingBeforeDisconnect));
  probe.packets.clear();
  nm.notificationAccessGranted=false;
  listener.onListenerDisconnected();
  expect(manager.removed==2,"onListenerDisconnected removes active listener registration");
  expect(HandoffService.sessionStatus(TARGET).handoffDescription.contains("等待媒体权限"),"UI reports waiting for media access after disconnect");
  expect(nm.lastNotification.title.contains("需要媒体监听权限"),"revocation updates the ongoing notification immediately");
  expect(nm.lastNotification.contentIntent.activity
          && nm.lastNotification.contentIntent.intent.component==MainActivity.class
          && !nm.lastNotification.contentIntent.intent.hasExtra(HandoffService.EXTRA_PENDING_ACTION),
   "notification body opens the launcher without executing any action");
  PendingIntent permission=nm.lastNotification.actionIntents.get(nm.lastNotification.actionTitles.indexOf("授予媒体监听权限"));
  expect(permission.activity && permission.intent.component==MainActivity.NotificationEntry.class,
   "notification repair uses a direct PendingIntent to the private activity");
  byte[] mediaFalse=RoutingPackets.mediaInformation(SELF,PEER,false);
  boolean sentFalseOnDisconnect=false;
  for(byte[] p:probe.packets) if(Arrays.equals(p,mediaFalse)) sentFalseOnDisconnect=true;
  expect(sentFalseOnDisconnect,"onListenerDisconnected while playing sends mediaInformation(false)");
  manager.active.clear();

  nm.notificationAccessGranted=true;
  listener.onListenerConnected();
  expect(manager.added==3,"second re-grant registers media listener again");

  // Path 3: Even if watching stayed true during a race, onListenerConnected removes stale registration and re-registers.
  listener.onListenerConnected();
  expect(manager.removed==3&&manager.added==4,"onListenerConnected replaces existing registration cleanly");

  // Path 4: Revoke while playing sends media-state false; restoring while still playing resends media-state true without TAKE.
  MediaController activeBeforeRevoke=new MediaController(PlaybackState.STATE_PLAYING);
  manager.active.clear();manager.active.add(activeBeforeRevoke);
  manager.lastListener.onActiveSessionsChanged(Collections.singletonList(activeBeforeRevoke));
  probe.packets.clear();
  nm.notificationAccessGranted=false;
  manager.active.clear();
  manager.lastListener.onActiveSessionsChanged(Collections.emptyList());
  byte[] mediaTrue=RoutingPackets.mediaInformation(SELF,PEER,true);
  byte[] ownershipTrue=RoutingPackets.ownership(true);
  boolean sentFalseOnRevoke=false;
  for(byte[] p:probe.packets) if(Arrays.equals(p,mediaFalse)) sentFalseOnRevoke=true;
  expect(sentFalseOnRevoke,"revocation while playing sends mediaInformation(false)");
  probe.packets.clear();
  nm.notificationAccessGranted=true;
  manager.active.add(activeBeforeRevoke);
  listener.onListenerConnected();
  boolean sentTrueOnRestore=false,tookOnRestore=false;
  for(byte[] p:probe.packets){
   if(Arrays.equals(p,mediaTrue)) sentTrueOnRestore=true;
   if(Arrays.equals(p,ownershipTrue)) tookOnRestore=true;
  }
  expect(sentTrueOnRestore,"re-grant while playing resyncs mediaInformation(true)");
  expect(!tookOnRestore,"media state resync on restore must not trigger TAKE");
  expect(activeBeforeRevoke.paused==0,"media state resync must not pause media");

  // Fresh playback edge after recovery still triggers TAKE.
  probe.packets.clear();
  MediaController newPlayer=new MediaController(PlaybackState.STATE_PLAYING);
  manager.active.add(newPlayer);
  manager.lastListener.onActiveSessionsChanged(Arrays.asList(activeBeforeRevoke,newPlayer));
  expect(activeBeforeRevoke.callbacks.size()==1&&newPlayer.callbacks.size()==1,
   "both existing and new players are tracked after permission recovery");
  boolean took=false;
  for(byte[] p:probe.packets) if(Arrays.equals(p,ownershipTrue)) took=true;
  expect(took,"new player playback after permission recovery triggers handoff TAKE");
 }
 static void restartPreservesPendingTakeUntilReady()throws Exception{
  AapProbe.failStart=false;AapProbe.created.clear();
  MediaSessionManager manager=new MediaSessionManager();
  NotificationManager nm=new NotificationManager();
  HandoffService s=service(manager);s.services.put(NotificationManager.class,nm);
  s.onCreate();
  enableTargetOutputRoute(s);
  Intent start=new Intent().putExtra("address",TARGET).putExtra("local_mac",SELF).putExtra("peer_address",PEER)
   .putExtra(HandoffService.EXTRA_SESSION_MODE,"AUTO_HANDOFF");
  s.onStartCommand(start,0,1);
  expect(AapProbe.created.size()==1,"initial start creates one probe");
  AapProbe probe=AapProbe.created.get(0);
  // Control channel is not ready yet; peer discovered and player starts playing -> pending TAKE queued.
  ((Set<String>)get(s,"peers")).add(PEER);
  MediaController playing=new MediaController(PlaybackState.STATE_PLAYING);
  manager.active.add(playing);
  manager.lastListener.onActiveSessionsChanged(Collections.singletonList(playing));
  expect(((RoutingPolicy)get(s,"policy")).isPending(),"playback while unready queues pending TAKE");

  // Rebuilding listener registration while watching=true must preserve pending TAKE for active playback.
  PlaybackListener listener=new PlaybackListener();
  listener.onListenerConnected();
  expect(manager.removed==1&&manager.added==2,"restartSessionWatch replaces registration");
  expect(((RoutingPolicy)get(s,"policy")).isPending(),"restartSessionWatch preserves pending TAKE when player still playing");

  // Once control channel becomes ready, the preserved pending TAKE completes handoff.
  probe.listener.ready();
  boolean took=false;
  byte[] ownershipTrue=RoutingPackets.ownership(true);
  for(byte[] p:probe.packets) if(Arrays.equals(p,ownershipTrue)) took=true;
  expect(took,"ready() after listener restart completes preserved pending TAKE");

  // Recoverable rebind failure on a fresh, initially unready control session:
  // 1) Build pending TAKE via real player callback (never calling RoutingPolicy.onPlayback directly).
  // 2) Fail rebind registration and verify no TAKE is sent.
  // 3) Fire first-ever probe.listener.ready() while unwatched during failed rebind:
  //    - must NOT execute pending TAKE;
  //    - must NOT advertise stale playback as mediaInformation(true);
  //    - call audio mode transitions still advertise true and false independently of stale playback.
  // 4) Recover rebind with the same player still playing -> sends mediaInformation(true) and exactly one TAKE.
  s.onDestroy();
  AapProbe.created.clear();
  MediaSessionManager rebindManager=new MediaSessionManager();
  NotificationManager rebindNm=new NotificationManager();
  HandoffService s2=service(rebindManager);s2.services.put(NotificationManager.class,rebindNm);
  s2.onCreate();
  enableTargetOutputRoute(s2);
  s2.onStartCommand(start,0,2);
  expect(AapProbe.created.size()==1,"fresh session creates one probe");
  AapProbe probe2=AapProbe.created.get(0);
  ((Set<String>)get(s2,"peers")).add(PEER);
  MediaController realPlayer=new MediaController(PlaybackState.STATE_PLAYING);
  rebindManager.active.add(realPlayer);
  rebindManager.lastListener.onActiveSessionsChanged(Collections.singletonList(realPlayer));
  expect(((RoutingPolicy)get(s2,"policy")).isPending(),"real player callback while unready queues pending TAKE");

  probe2.packets.clear();
  rebindManager.rejectRegistration=true;
  listener.onListenerConnected();
  for(byte[] p:probe2.packets) expect(!Arrays.equals(p,ownershipTrue),"failed rebind must not execute preserved pending TAKE");

  // First-ever ready() during failed rebind must wait until rebind completes and must not announce stale playback as YES.
  byte[] mediaTrue=RoutingPackets.mediaInformation(SELF,PEER,true);
  byte[] mediaFalse=RoutingPackets.mediaInformation(SELF,PEER,false);
  probe2.listener.ready();
  for(byte[] p:probe2.packets){
   expect(!Arrays.equals(p,ownershipTrue),"first ready() while unwatched after failed rebind must not execute stale TAKE");
   expect(!Arrays.equals(p,mediaTrue),"unwatched failed rebind must not advertise stale playback as mediaInformation(true)");
  }

  // Ending a call while unwatched must NOT send mediaInformation(false) when playback is unobservable.
  AudioManager s2Audio=(AudioManager)get(s2,"audio");
  SamsungAudioMonitor.Listener s2Monitor=(SamsungAudioMonitor.Listener)get(s2,"audioMonitorListener");
  probe2.packets.clear();
  s2Audio.mode=AudioManager.MODE_IN_CALL;
  s2Monitor.onAudioModeChanged(AudioManager.MODE_IN_CALL);
  boolean sentCallTrueWhileUnwatched=false;
  for(byte[] p:probe2.packets) if(Arrays.equals(p,mediaTrue)) sentCallTrueWhileUnwatched=true;
  expect(sentCallTrueWhileUnwatched,"live call audio mode still advertises mediaInformation(true) while unwatched");
  probe2.packets.clear();
  s2Audio.mode=AudioManager.MODE_NORMAL;
  s2Monitor.onAudioModeChanged(AudioManager.MODE_NORMAL);
  for(byte[] p:probe2.packets) expect(!Arrays.equals(p,mediaFalse),"ending call while unwatched must not send mediaInformation(false)");

  // Recover rebind with the same player still playing -> keeps YES without NO->YES flip and sends TAKE exactly once.
  probe2.packets.clear();
  rebindManager.rejectRegistration=false;
  listener.onListenerConnected();
  int takeCount=0;
  for(byte[] p:probe2.packets){
   if(Arrays.equals(p,ownershipTrue)) takeCount++;
   expect(!Arrays.equals(p,mediaFalse),"rebind recovery with player still playing must not send mediaInformation(false)");
  }
  expect(Boolean.TRUE.equals(get(s2,"lastMediaState")),"rebind recovery with player still playing keeps media state active");
  expect(takeCount==1,"successful rebind recovery executes preserved TAKE exactly once when player is still playing");

  // If player stopped during unwatched call end, NO is deferred until rebind recovery confirms no playback.
  probe2.packets.clear();
  rebindManager.rejectRegistration=true;
  listener.onListenerConnected();
  s2Audio.mode=AudioManager.MODE_IN_CALL;
  s2Monitor.onAudioModeChanged(AudioManager.MODE_IN_CALL);
  realPlayer.setPlaybackState(PlaybackState.STATE_PAUSED);
  probe2.packets.clear();
  s2Audio.mode=AudioManager.MODE_NORMAL;
  s2Monitor.onAudioModeChanged(AudioManager.MODE_NORMAL);
  for(byte[] p:probe2.packets) expect(!Arrays.equals(p,mediaFalse),"call end while unwatched does not emit NO before watch confirms");
  rebindManager.rejectRegistration=false;
  listener.onListenerConnected();
  boolean sentFalseAfterConfirmedStop=false;
  for(byte[] p:probe2.packets) if(Arrays.equals(p,mediaFalse)) sentFalseAfterConfirmedStop=true;
  expect(sentFalseAfterConfirmedStop,"rebind recovery sends mediaInformation(false) once watch confirms player stopped");
  realPlayer.setPlaybackState(PlaybackState.STATE_PLAYING);
  rebindManager.active.clear();
  rebindManager.active.add(realPlayer);
  rebindManager.lastListener.onActiveSessionsChanged(Collections.singletonList(realPlayer));

  // If player paused before rebind recovery, preserved pending TAKE must NOT execute on recovery and must be cleared.
  realPlayer.setPlaybackState(PlaybackState.STATE_PAUSED);
  realPlayer.callbacks.iterator().next().onPlaybackStateChanged(new PlaybackState(PlaybackState.STATE_PAUSED));
  ((Set<String>)get(s2,"peers")).clear();
  realPlayer.setPlaybackState(PlaybackState.STATE_PLAYING);
  realPlayer.callbacks.iterator().next().onPlaybackStateChanged(new PlaybackState(PlaybackState.STATE_PLAYING));
  expect(((RoutingPolicy)get(s2,"policy")).isPending(),"fresh pending TAKE queued before second rebind failure");
  probe2.packets.clear();
  rebindManager.rejectRegistration=true;
  listener.onListenerConnected();
  ((Set<String>)get(s2,"peers")).add(PEER);
  realPlayer.setPlaybackState(PlaybackState.STATE_PAUSED);
  rebindManager.rejectRegistration=false;
  listener.onListenerConnected();
  expect(!((RoutingPolicy)get(s2,"policy")).isPending(),"rebind recovery when player already paused clears pending TAKE");
  for(byte[] p:probe2.packets) expect(!Arrays.equals(p,ownershipTrue),"rebind recovery when player already paused clears TAKE without executing");

  // Revoked notification access before onAccessLost runs must block finishPendingTake() on first ready().
  s2.onDestroy();
  AapProbe.created.clear();
  MediaSessionManager revokeManager=new MediaSessionManager();
  NotificationManager revokeNm=new NotificationManager();
  HandoffService s3=service(revokeManager);s3.services.put(NotificationManager.class,revokeNm);
  s3.onCreate();
  s3.onStartCommand(start,0,3);
  AapProbe probe3=AapProbe.created.get(0);
  ((Set<String>)get(s3,"peers")).add(PEER);
  MediaController revokePlayer=new MediaController(PlaybackState.STATE_PLAYING);
  revokeManager.active.add(revokePlayer);
  revokeManager.lastListener.onActiveSessionsChanged(Collections.singletonList(revokePlayer));
  expect(((RoutingPolicy)get(s3,"policy")).isPending(),"pending TAKE queued before access revocation");
  probe3.packets.clear();
  revokeNm.notificationAccessGranted=false;
  probe3.listener.ready();
  for(byte[] p:probe3.packets){
   expect(!Arrays.equals(p,ownershipTrue),"revoked media access blocks finishPendingTake before access-lost callback");
   expect(!Arrays.equals(p,mediaTrue),"revoked media access blocks advertising stale playback on ready()");
  }
  s3.onDestroy();
 }
 static void downgradeReusesSessionWithoutAudioDisruption()throws Exception{
  AapProbe.failStart=false;AapProbe.created.clear();
  MediaSessionManager manager=new MediaSessionManager();
  MediaController activePlayer=new MediaController(PlaybackState.STATE_PLAYING);
  manager.active.add(activePlayer);
  HandoffService s=service(manager);
  enableTargetOutputRoute(s);
  s.onStartCommand(new Intent().putExtra("address",TARGET).putExtra("local_mac",SELF).putExtra("peer_address",PEER)
   .putExtra(HandoffService.EXTRA_SESSION_MODE,"AUTO_HANDOFF"),0,1);
  AapProbe probe=AapProbe.created.get(0);
  probe.listener.ready();
  AapProbe.failStart=true;
  ((Set<String>)get(s,"peers")).add(PEER);
  expect(activePlayer.callbacks.size()==1&&HandoffService.sessionStatus(TARGET).handoffDescription.contains("运行中"),"AUTO_HANDOFF starts with active watch");
  MediaController.Callback staleCallback=activePlayer.callbacks.iterator().next();

  Intent downgrade=new Intent().putExtra("address",TARGET).putExtra("local_mac",SELF).putExtra("peer_address",PEER)
   .putExtra(HandoffService.EXTRA_SESSION_MODE,"CONTROL_ONLY");
  s.onStartCommand(downgrade,0,2);
  expect(AapProbe.created.size()==1&&probe.stopped==0,"downgrade reuses existing AACP probe without stopping it");
  expect(manager.removed==1,"downgrade stops media session watch");
  expect(activePlayer.callbacks.isEmpty(),"downgrade unregisters player callbacks");
  expect(activePlayer.paused==0,"downgrade never pauses playing media");
  byte[] ownershipFalse=RoutingPackets.ownership(false);
  for(byte[] p:probe.packets) expect(!Arrays.equals(p,ownershipFalse),"downgrade must not send release ownership packet");
  expect(HandoffService.sessionStatus(TARGET).handoffDescription.contains("关闭"),"UI reports handoff closed after downgrade");

  // Re-upgrade with the same controller paused and verify stale callback from prior AUTO_HANDOFF batch cannot trigger TAKE,
  // while the fresh callback for the same controller does trigger TAKE.
  activePlayer.setPlaybackState(0);
  probe.packets.clear();
  Intent reupgrade=new Intent().putExtra("address",TARGET).putExtra("local_mac",SELF).putExtra("peer_address",PEER)
   .putExtra(HandoffService.EXTRA_SESSION_MODE,"AUTO_HANDOFF");
  s.onStartCommand(reupgrade,0,3);
  expect(activePlayer.callbacks.size()==1,"re-upgrade registers one fresh callback on same controller");
  MediaController.Callback freshCallback=activePlayer.callbacks.iterator().next();
  expect(freshCallback!=staleCallback,"re-upgrade creates a distinct callback instance");
  activePlayer.setPlaybackState(PlaybackState.STATE_PLAYING);
  staleCallback.onPlaybackStateChanged(new PlaybackState(PlaybackState.STATE_PLAYING));
  byte[] ownershipTrue=RoutingPackets.ownership(true);
  for(byte[] p:probe.packets) expect(!Arrays.equals(p,ownershipTrue),"stale playback callback from pre-downgrade batch cannot trigger TAKE");
  freshCallback.onPlaybackStateChanged(new PlaybackState(PlaybackState.STATE_PLAYING));
  boolean freshTook=false;
  for(byte[] p:probe.packets) if(Arrays.equals(p,ownershipTrue)) freshTook=true;
  expect(freshTook,"fresh callback after re-upgrade triggers TAKE for same controller");

  // Telecom-only session update must NOT send mediaInformation(false) while still in MODE_IN_CALL,
  // and MUST send mediaInformation(false) once the call ends with no media playback.
  probe.packets.clear();
  manager.active.clear();
  manager.lastListener.onActiveSessionsChanged(Collections.emptyList());
  MediaController telecom=new MediaController("com.android.server.telecom",PlaybackState.STATE_PLAYING);
  AudioManager serviceAudio=(AudioManager)get(s,"audio");
  serviceAudio.mode=AudioManager.MODE_IN_CALL;
  SamsungAudioMonitor.Listener monitorListener=(SamsungAudioMonitor.Listener)get(s,"audioMonitorListener");
  monitorListener.onAudioModeChanged(AudioManager.MODE_IN_CALL);
  probe.packets.clear();
  manager.active.clear();
  manager.active.add(telecom);
  manager.lastListener.onActiveSessionsChanged(Collections.singletonList(telecom));
  byte[] mediaFalse=RoutingPackets.mediaInformation(SELF,PEER,false);
  for(byte[] p:probe.packets) expect(!Arrays.equals(p,mediaFalse),"telecom-only list during MODE_IN_CALL must not send mediaInformation(false)");
  // Stale queued MODE_NORMAL callback when a new call is already in MODE_IN_CALL must NOT send mediaInformation(false).
  probe.packets.clear();
  serviceAudio.mode=AudioManager.MODE_IN_CALL;
  monitorListener.onAudioModeChanged(AudioManager.MODE_NORMAL);
  for(byte[] p:probe.packets) expect(!Arrays.equals(p,mediaFalse),"stale MODE_NORMAL callback during active MODE_IN_CALL must not send mediaInformation(false)");
  serviceAudio.mode=AudioManager.MODE_NORMAL;
  monitorListener.onAudioModeChanged(AudioManager.MODE_NORMAL);
  boolean sentNoAfterCall=false;
  for(byte[] p:probe.packets) if(Arrays.equals(p,mediaFalse)) sentNoAfterCall=true;
  expect(sentNoAfterCall,"ending call with no media playback sends mediaInformation(false)");
  // Also verify telecom-only list after call ends syncs mediaInformation(false) when lastMediaState was still true.
  set(s,"lastMediaState",Boolean.TRUE);
  probe.packets.clear();
  manager.active.clear();
  manager.active.add(telecom);
  manager.lastListener.onActiveSessionsChanged(Collections.singletonList(telecom));
  boolean sentNoOnTelecomAfterCall=false;
  for(byte[] p:probe.packets) if(Arrays.equals(p,mediaFalse)) sentNoOnTelecomAfterCall=true;
  expect(sentNoOnTelecomAfterCall,"telecom-only session list after call ends syncs mediaInformation(false)");
 }
 static void bridgeLifecycle(String modeName)throws Exception{
  AapProbe.failStart=false;AapProbe.created.clear();RootEnvironment.stoppedBridges.clear();
  MediaSessionManager manager=new MediaSessionManager();
  HandoffService s=service(manager);
  s.onCreate();
  RootEnvironment.Prepared prepared=new RootEnvironment.Prepared();
  prepared.bridgeOwned=true;prepared.targetAddress=TARGET;prepared.local=SELF;prepared.adapterId="sm-x810";
  RootEnvironment.nextBridgeUsable=true;RootEnvironment.nextAcceptBridge=true;
  expect(HandoffService.adoptPreparedBridge(prepared),"bridge adoption succeeds for valid prepared instance");

  Intent start=new Intent().putExtra("address",TARGET).putExtra("local_mac",SELF).putExtra("peer_address",PEER)
   .putExtra(HandoffService.EXTRA_SESSION_MODE,modeName).putExtra("native_backend_ready",true);
  s.onStartCommand(start,0,1);
  expect(AapProbe.created.size()==1,"bridge start creates one AapProbe");
  AapProbe first=AapProbe.created.get(0);
  first.listener.ready();
  SessionStatus st=HandoffService.sessionStatus(TARGET);
  expect(st.channelReady&&st.controlDescription.contains("桥接"),modeName+" bridge ready reflected in sessionStatus");
  boolean expectWatch="AUTO_HANDOFF".equals(modeName);
  expect(st.handoffDescription.contains("运行中")==expectWatch,modeName+" watch state matches session mode after bridge start");

  // Bridge failure after one reconnect attempt must clean up owned bridge.
  first.listener.ended();
  ((Handler)get(s,"handler")).flushDelayed();
  expect(AapProbe.created.size()==2,"bridge retries once before failing");
  AapProbe retry=AapProbe.created.get(1);
  retry.listener.ended();
  expect(RootEnvironment.stoppedBridges.contains(prepared),modeName+" failed bridge cleans up owned bridge");
  expect(!HandoffService.bridgePrepared(),modeName+" clears nativeBackendReady on failure");

  // Second bridge session stopped via onDestroy must also clean up owned bridge and watch.
  RootEnvironment.stoppedBridges.clear();
  RootEnvironment.Prepared second=new RootEnvironment.Prepared();
  second.bridgeOwned=true;second.targetAddress=TARGET;second.local=SELF;second.adapterId="sm-x810";
  HandoffService.adoptPreparedBridge(second);
  s.onStartCommand(start,0,2);
  AapProbe active=AapProbe.created.get(AapProbe.created.size()-1);
  active.listener.ready();
  s.onDestroy();
  expect(RootEnvironment.stoppedBridges.contains(second),modeName+" onDestroy cleans up owned bridge");
  expect(active.stopped>=1,modeName+" onDestroy stops active probe");
  expect(!HandoffService.isRunning()&&(!expectWatch||manager.removed==1),modeName+" onDestroy stops watching");
 }
 static void audioSnapshotObservation()throws Exception{
  AapProbe.failStart=false;AapProbe.created.clear();
  AudioManager audio=new AudioManager();
  audio.outputs=new AudioDeviceInfo[]{new AudioDeviceInfo(AudioDeviceInfo.TYPE_BLUETOOTH_A2DP,TARGET,"AirPods Pro")};
  BluetoothManager btManager=new BluetoothManager();
  HandoffService s=service(new MediaSessionManager());
  s.services.put(AudioManager.class,audio);
  s.services.put(BluetoothManager.class,btManager);
  s.bluetoothPermissionGranted=false;
  s.onCreate();
  expect(btManager.adapter.proxyRequests==0,"no profile proxies requested before BLUETOOTH_CONNECT grant");
  expect(audio.deviceCallbacks==1&&audio.playbackCallbacks==1&&audio.modeListeners==1&&audio.commListeners==1,
   "onCreate registers SamsungAudioMonitor listeners once");
  expect(s.registeredReceivers==1,"onCreate registers Bluetooth audio receiver once");
  s.bluetoothPermissionGranted=true;
  Intent start=new Intent().putExtra("address",TARGET).putExtra("local_mac",SELF).putExtra("peer_address",PEER)
   .putExtra(HandoffService.EXTRA_SESSION_MODE,"CONTROL_ONLY");
  s.onStartCommand(start,0,1);
  expect(btManager.adapter.proxyRequests==2,"setTargetAddress requests A2DP and HEADSET proxies once permitted");
  s.onStartCommand(start,0,2);
  expect(btManager.adapter.proxyRequests==2,"repeated start does not re-request profile proxies");
  BluetoothProfile.ServiceListener oldA2dpListener=btManager.adapter.lastA2dpListener;
  BluetoothProfile p1=d->2;
  oldA2dpListener.onServiceConnected(BluetoothProfile.A2DP,p1);
  expect(HandoffService.audioSnapshot(TARGET).a2dpState==SamsungAudioSnapshot.ConnectionState.CONNECTED,
   "connected P1 reports A2DP state");
  oldA2dpListener.onServiceDisconnected(BluetoothProfile.A2DP);
  expect(btManager.adapter.closedProxies.contains(p1),
   "onServiceDisconnected closes disconnected proxy P1 before retry");
  expect(btManager.adapter.proxyRequests==3,
   "onServiceDisconnected automatically re-requests replacement A2DP proxy P2 when started, enabled, and permitted");
  expect(HandoffService.audioSnapshot(TARGET).a2dpState==SamsungAudioSnapshot.ConnectionState.UNKNOWN,
   "disconnected proxy reports A2DP state as UNKNOWN until P2 connects");
  BluetoothProfile p2=d->2;
  BluetoothProfile.ServiceListener secondA2dpListener=btManager.adapter.lastA2dpListener;
  secondA2dpListener.onServiceConnected(BluetoothProfile.A2DP,p2);
  int closedBeforeStale=btManager.adapter.closedProxies.size();
  oldA2dpListener.onServiceConnected(BluetoothProfile.A2DP,p1);
  expect(btManager.adapter.closedProxies.size()==closedBeforeStale+1,
   "stale onServiceConnected for P1 is immediately closed and cannot replace P2");
  oldA2dpListener.onServiceDisconnected(BluetoothProfile.A2DP);
  expect(HandoffService.audioSnapshot(TARGET).a2dpState==SamsungAudioSnapshot.ConnectionState.CONNECTED,
   "stale onServiceDisconnected from P1 cannot clear active P2");
  btManager.adapter.enabled=false;
  secondA2dpListener.onServiceDisconnected(BluetoothProfile.A2DP);
  expect(btManager.adapter.proxyRequests==3,
   "onServiceDisconnected does not re-request proxy while adapter is disabled");
  btManager.adapter.enabled=true;
  s.lastReceiver.onReceive(s,new Intent(BluetoothAdapter.ACTION_STATE_CHANGED));
  expect(btManager.adapter.proxyRequests==4,
   "ACTION_STATE_CHANGED when adapter re-enables requests replacement A2DP proxy P3");
  BluetoothProfile p3=d->2;
  btManager.adapter.lastA2dpListener.onServiceConnected(BluetoothProfile.A2DP,p3);
  SamsungAudioSnapshot initial=HandoffService.audioSnapshot(TARGET);
  expect(initial.mediaOutputAvailable,"service audio snapshot sees available A2DP output device");
  expect(initial.routeEvidenceSupported,"SDK 36 supports media attributes route evidence");
  expect(initial.routeState==SamsungAudioSnapshot.RouteState.UNKNOWN,
   "service audio snapshot does not infer ROUTE_OBSERVED from getDevices alone");
  audio.attributesDevices=Collections.singletonList(new AudioDeviceInfo(AudioDeviceInfo.TYPE_BLUETOOTH_A2DP,TARGET,"AirPods Pro"));
  SamsungAudioSnapshot routed=HandoffService.audioSnapshot(TARGET);
  expect(routed.routeState==SamsungAudioSnapshot.RouteState.ROUTE_OBSERVED,
   "service audio snapshot sees ROUTE_OBSERVED when media attributes route matches target");
  s.onDestroy();
  expect(btManager.adapter.closedProxies.contains(p3),
   "onDestroy closes replacement proxy P3");
  expect(audio.deviceCallbacks==0&&audio.playbackCallbacks==0&&audio.modeListeners==0&&audio.commListeners==0,
   "onDestroy unregisters all SamsungAudioMonitor listeners");
  expect(s.unregisteredReceivers==1,"onDestroy unregisters Bluetooth receiver");
  expect(HandoffService.audioSnapshot(TARGET).routeState==SamsungAudioSnapshot.RouteState.UNKNOWN,
   "stopped service returns unavailable audio snapshot");
 }
 static void sessionLifecycleStability()throws Exception{
  AapProbe.failStart=false;AapProbe.created.clear();
  MediaSessionManager manager=new MediaSessionManager();
  AudioManager audio=new AudioManager();
  HandoffService s=service(manager);
  s.services.put(AudioManager.class,audio);
  s.onCreate();
  SamsungAudioMonitor monitor=(SamsungAudioMonitor)get(s,"audioMonitor");
  monitor.start();
  expect(monitor.isStarted()&&audio.deviceCallbacks==1&&s.registeredReceivers==1,
   "repeated SamsungAudioMonitor.start() is idempotent");
  Intent start=new Intent().putExtra("address",TARGET).putExtra("local_mac",SELF).putExtra("peer_address",PEER)
   .putExtra(HandoffService.EXTRA_SESSION_MODE,"AUTO_HANDOFF");
  s.onStartCommand(start,0,1);
  s.onStartCommand(start,0,2);
  expect(AapProbe.created.size()==1,"repeated onStartCommand while connecting creates one probe");
  expect(manager.added==1,"repeated onStartCommand registers media watch once");
  AapProbe first=AapProbe.created.get(0);
  first.listener.ready();
  s.onStartCommand(start,0,3);
  expect(AapProbe.created.size()==1,"repeated onStartCommand while ready reuses existing probe");
  expect(manager.added==1,"repeated onStartCommand while ready keeps single media watch");
  first.listener.ended();
  s.onStartCommand(start,0,4);
  expect(AapProbe.created.size()==1,"repeated onStartCommand while reconnecting avoids duplicate session");
  s.onDestroy();
  expect(!HandoffService.isRunning()&&!HandoffService.sessionStatus(TARGET).serviceRunning
   &&!HandoffService.earbudSnapshot(TARGET).ready&&get(s,"target")==null,
   "onDestroy marks service stopped and clears session/target references");
  ((Handler)get(s,"handler")).flushDelayed();
  expect(AapProbe.created.size()==1,"onDestroy cancels pending reconnect callbacks");
  PlaybackListener listener=new PlaybackListener();
  listener.onListenerConnected();
  expect(AapProbe.created.size()==1&&manager.added==1,
   "PlaybackListener after service stop does not restart service or media watch");
  monitor.stop();
  expect(!monitor.isStarted()&&audio.deviceCallbacks==0&&s.unregisteredReceivers==1,
   "repeated SamsungAudioMonitor.stop() is idempotent");
  monitor.start();
  expect(monitor.isStarted()&&audio.deviceCallbacks==1&&s.registeredReceivers==2,
   "SamsungAudioMonitor can cleanly restart after idempotent stop");
  monitor.stop();
  expect(!monitor.isStarted()&&audio.deviceCallbacks==0&&s.unregisteredReceivers==2,
   "second lifecycle stop cleans all listeners");
 }
 public static void main(String[] args)throws Exception{
  switch(args[0]){
   case "identity":upgradeWithLocalIdentity(false);break;
   case "known-peer":upgradeWithLocalIdentity(true);break;
   case "mode-round-trip":modeRoundTripInvalidatesQueuedRouting();break;
   case "permission-recovery":permissionRevokeAndRestoreResumesHandoff();break;
   case "restart-pending-take":restartPreservesPendingTakeUntilReady();break;
   case "mode-downgrade":downgradeReusesSessionWithoutAudioDisruption();break;
   case "bridge-control-only":bridgeLifecycle("CONTROL_ONLY");break;
   case "bridge-auto-handoff":bridgeLifecycle("AUTO_HANDOFF");break;
   case "audio-snapshot":audioSnapshotObservation();break;
   case "session-lifecycle":sessionLifecycleStability();break;
   case "rootless":rootless();break;
   case "smart-recovery":smartRecovery();break;
   case "smart-cooldown":smartCooldown();break;
   case "simulate-rootless":simulateRootless();break;
   case "smart-source":smartSource();break;
   case "smart-ready":smartRouterReady();break;
   case "smart-pin":smartPin();break;
   case "smart-pause":smartPause();break;
   case "pin-no-confirm":case "pin-call-during":case "pin-device-wide":
   case "pin-cycle":case "pin-unlock":case "pin-local":case "pin-idle":case "pin-call":case "pin-stop":
    pinRetry(args[0]);break;
   case "pin-short-notification":pinShortNotification();break;
   case "pin-manual-early-play":pinManualEarlyPlay();break;
   case "pin-idle-reset-and-repeat":pinIdleResetAndRepeat();break;
   case "pin-connecting-pause-and-delayed-route":pinConnectingPauseAndDelayedRoute();break;
   case "pin-buffering-call-and-restore-reset":pinBufferingCallAndRestoreReset();break;
   case "smart-sync":smartSync();break;
   case "rootless-loop":rootlessLoop();break;
   case "target-output-gate":speakerRouteSkipsHandoffAndManualTakeWorks();break;
   case "auto-start-and-notification":autoStartAndNotificationActions();break;
   case "notification-routing":notificationRouting();break;
   case "keep-local-pending":keepLocalPending();break;
   case "keep-local":keepLocal();break;
   case "keep-local-Speaker":keepLocalSpeaker();break;
   case "keep-local-Idle":keepLocalIdle();break;
   case "keep-local-PeerFirst":keepLocalPeerFirst();break;
   case "keep-local-Queue":keepLocalQueue();break;
   case "remote-audio-source-release":remoteAudioSourceReleasesStaleA2dp();break;
   case "remote-audio-source-takeover":remoteAudioSourceYieldsActivePlayback();break;
   case "takeover-grace-reclaim":takeoverGraceReclaimsOnce();break;
   case "takeover-grace-remote-source":takeoverGraceDefersRemoteSource();break;
   case "takeover-grace-idle-source":takeoverGraceExpiresAfterIdleSource();break;
   case "takeover-grace-manual-reverse":takeoverGraceHonorsManualReverse();break;
   case "takeover-grace-stopped":takeoverGraceReleasesStoppedPlayback();break;
   case "takeover-grace-recovered":takeoverGraceKeepsRecoveredAudio();break;
   case "takeover-retry-peer-source":takeoverRetryYieldsToRepeatedPeerSource();break;
   case "takeover-retry-local-source":takeoverRetryClearsOnLocalSource();break;
   case "yielded-connected-take":yieldedConnectedKeepsPendingTake();break;
   case "bridge-cancels-remote-release":bridgeReplacementCancelsRemoteRelease();break;
   case "peer-switch":peerSwitch();break;
   case "unrelated-audio-source":unrelatedSourcePreservesLocalTakeover();break;
   case "remote-release-while-connecting":remoteReleaseWaitsForConnected();break;
   case "remote-release-access-lost":remoteReleaseRequiresKnownIdle();break;
   case "yielded-truth-and-disconnect-failure":yieldedTruthAndDisconnectFailure();break;
   case "unknown-local-identity-audio-source":unknownLocalIdentitySkipsPeerLearning();break;
   case "ear-detection-pause-resume":earDetectionPauseAndResume();break;
   case "yielded-standby-and-wakeup":yieldedStandbyAndWakeup();break;
   default:throw new AssertionError("unknown scenario");
  }
  System.out.println("PASS: service lifecycle "+args[0]);
 }
 static void smartSync()throws Exception{
  HandoffFixture f=new HandoffFixture();
  enableTargetOutputRoute(f.service);
  f.audioSource(f.probe,3);
  f.probe.holdWrites=true;
  MediaController player=new MediaController(PlaybackState.STATE_PLAYING);
  f.manager.active.add(player);
  f.manager.lastListener.onActiveSessionsChanged(f.manager.active);
  expect(!f.probe.queued.isEmpty(),"take queued before mode switch");
  f.probe.packets.clear();
  CompanionLink.optIn=true;
  HandoffService.onSmartRouterChanged(TARGET,true);
  f.probe.flush();
  f.probe.holdWrites=false;
  expect(HandoffService.sessionStatus(TARGET).smartRouter,"changed on live service");
  expect(!HandoffService.keepLocalEnabled(f.service,TARGET),"Smart Router defaults to unlocked");
  f.service.onStartCommand(f.start,0,2);
  f.audioSource(f.probe,2);
  f.audioSource(f.probe,3);
  f.probe.listener.packet(RoutingPackets.ownership(false));
  f.handler.advanceBy(6000);
  expect(HandoffService.sessionStatus(TARGET).audioSource==SessionStatus.AudioSource.REMOTE,"active peer beats Android route");
  f.audioSource(f.probe,2);
  playback(player,PlaybackState.STATE_PAUSED);
  playback(player,PlaybackState.STATE_PLAYING);
  f.handler.advanceBy(6000);
  boolean active=false,idle=false;
  for(byte[] packet:f.probe.packets){
   if(Arrays.equals(packet,RoutingPackets.mediaInformation(SELF,PEER,true)))active=true;
   else if(Arrays.equals(packet,RoutingPackets.mediaInformation(SELF,PEER,false)))idle=true;
   else expect(Arrays.equals(packet,RoutingPackets.announce(SELF,PEER)),"only status and announcement allowed");
  }
  expect(active && idle,"publishes both states");
  f.probe.packets.clear();
  AudioManager audio=(AudioManager)get(f.service,"audio");
  audio.attributesDevices=Collections.singletonList(new AudioDeviceInfo(AudioDeviceInfo.TYPE_BUILTIN_SPEAKER,"","Speaker"));
  SamsungAudioMonitor monitor=(SamsungAudioMonitor)get(f.service,"audioMonitor");
  monitor.refresh();
  monitor.refresh();
  expect(f.probe.packets.size()==1 && Arrays.equals(f.probe.packets.get(0),RoutingPackets.mediaInformation(SELF,PEER,false)),
    "leaving headset output publishes idle once");
  enableTargetOutputRoute(f.service);
  monitor.refresh();
  expect(f.probe.packets.size()==2 && Arrays.equals(f.probe.packets.get(1),RoutingPackets.mediaInformation(SELF,PEER,true)),
    "return to headset output publishes active without claim");
  expect(player.paused==0 && f.connects==0 && f.disconnects==0,"no local audio intervention");
  playback(player,2);
  f.handler.advanceBy(5100);
  expect(f.disconnects==1,"idle release after confirmed playback on an existing link");
  CompanionLink.optIn=false;
  HandoffService.onSmartRouterChanged(TARGET,false);
  expect(HandoffService.manualHandoff(TARGET) && f.claims()==1,"normal actions restored");
  f.service.onDestroy();
 }
 static void simulateRootless()throws Exception{
  HandoffService s=service(new MediaSessionManager());
  s.prefs.edit().putBoolean("simulateRootless",true).putString("local",SELF).putString("peer",PEER).apply();
  s.onCreate();
  s.onStartCommand(new Intent().putExtra("address",TARGET).putExtra("local_mac",SELF)
    .putExtra("peer_address",PEER).putExtra("native_backend_ready",true),0,1);
  DeviceConfig config=(DeviceConfig)get(s,"deviceConfig");
  expect(config.local.isEmpty() && config.peer.isEmpty() && SELF.equals(s.prefs.getString("local","")),
    "ignore saved identity and extras without erasing normal config");
  AapProbe probe=AapProbe.created.get(0);
  probe.listener.failure(AapProbe.Failure.COMPATIBILITY_REQUIRED);
  probe.listener.ended();
  expect(HandoffService.capabilities(TARGET).phase==ConnectionPolicy.Phase.FAILED,
    "even explicit compatibility failure cannot prepare root while simulating");
  s.onDestroy();
 }
 static void smartRecovery()throws Exception{
  HandoffFixture f=new HandoffFixture();
  enableTargetOutputRoute(f.service);
  CompanionLink.optIn=true;
  HandoffService.onSmartRouterChanged(TARGET,true);
  f.audioSource(f.probe,3);
  expect(HandoffService.manualHandoff(TARGET),"manual switch requested");
  expect(!HandoffService.manualHandoff(TARGET),"no duplicate while waiting");
  f.handler.advanceBy(1999);
  expect(f.disconnects==0,"allow time for source confirmation");
  f.handler.advanceBy(1);
  expect(f.disconnects==1,"one recovery disconnect");
  f.a2dpStateChanged(BluetoothProfile.STATE_DISCONNECTED);
  f.handler.advanceBy(1999);
  expect(f.connects==0,"wait for link cooldown");
  f.handler.advanceBy(1);
  f.handler.advanceBy(15000);
  expect(f.connects==1 && f.disconnects==1 && f.claims()==0,"one reconnect only");
  f.a2dpStateChanged(BluetoothProfile.STATE_CONNECTED);
  expect(HandoffService.manualHandoff(TARGET),"next manual request");
  f.audioSource(f.probe,2);
  f.handler.advanceBy(3000);
  expect(f.disconnects==1,"confirmed takeover skips recovery");
  f.audioSource(f.probe,3);
  expect(HandoffService.manualHandoff(TARGET),"request before call");
  f.listener.onAudioModeChanged(AudioManager.MODE_IN_COMMUNICATION);
  f.handler.advanceBy(3000);
  expect(f.disconnects==1,"call cancels recovery");
  expect(HandoffService.manualHandoff(TARGET),"request before mode change");
  CompanionLink.optIn=false;
  HandoffService.onSmartRouterChanged(TARGET,false);
  f.handler.advanceBy(4000);
  expect(f.disconnects==1,"mode change cancels recovery");
  f.service.onDestroy();
 }
 static void smartCooldown()throws Exception{
  CompanionLink.optIn=true;
  HandoffFixture f=new HandoffFixture();
  MediaController player=new MediaController(2);
  f.manager.active.add(player);
  f.manager.lastListener.onActiveSessionsChanged(f.manager.active);
  f.a2dpStateChanged(BluetoothProfile.STATE_DISCONNECTED);
  android.os.SystemClock.now+=1000;
  playback(player,3);
  android.os.SystemClock.now+=150;
  f.handler.advanceBy(150);
  expect(f.connects==0,"still cooling down");
  android.os.SystemClock.now+=850;
  f.handler.advanceBy(850);
  expect(f.connects==1,"one recheck accepts sustained playback");
  f.service.onDestroy();
 }
 static void smartSource()throws Exception{
  HandoffFixture f=new HandoffFixture();
  enableTargetOutputRoute(f.service);
  CompanionLink.optIn=true;
  HandoffService.onSmartRouterChanged(TARGET,true);
  expect(HandoffService.sessionStatus(TARGET).audioSource==SessionStatus.AudioSource.UNKNOWN,
    "Android output alone cannot confirm the AirPods source");
  f.audioSource(f.probe,3);
  SessionStatus remote=HandoffService.sessionStatus(TARGET);
  expect(remote.audioSource==SessionStatus.AudioSource.REMOTE && remote.canRequestManualRoute,"peer audio enables takeover");
  StatusSummary summary=StatusSummaryPolicy.evaluate(true,true,true,remote,null,
    ((SamsungAudioMonitor)get(f.service,"audioMonitor")).snapshot(TARGET),false);
  expect(summary.headline.contains("其他设备") && summary.primaryAction==StatusSummary.PrimaryAction.MANUAL_HANDOFF,
    "notification shows peer despite connected local A2DP");
  f.probe.packets.clear();
  expect(HandoffService.executeShortcutAction(ShortcutActionPolicy.Action.MANUAL_HANDOFF).accepted,"connected sidebar take");
  expect(f.probe.packets.size()==1 && Arrays.equals(f.probe.packets.get(0),RoutingPackets.hijack(PEER,"ManualRoute")),
    "one explicit manual route request");
  expect(HandoffService.sessionStatus(TARGET).audioSource==SessionStatus.AudioSource.REMOTE,"request is not confirmation");
  f.audioSource(f.probe,2);
  expect(HandoffService.sessionStatus(TARGET).audioSource==SessionStatus.AudioSource.LOCAL && !HandoffService.manualHandoff(TARGET),
    "only a local report confirms takeover");
  f.audioSource(f.probe,2,0);
  expect(HandoffService.sessionStatus(TARGET).audioSource==SessionStatus.AudioSource.UNKNOWN,"idle clears ownership display");
  f.audioSource(f.probe,4);
  expect(HandoffService.sessionStatus(TARGET).audioSource==SessionStatus.AudioSource.UNKNOWN,"unrecognized host is not local");
  f.audioSource(f.probe,2);
  f.a2dpStateChanged(BluetoothProfile.STATE_DISCONNECTED);
  expect(HandoffService.sessionStatus(TARGET).audioSource==SessionStatus.AudioSource.UNKNOWN,"disconnect clears stale local source");
  expect(f.connects==0 && f.disconnects==0 && f.claims()==0,"no profile cycling or automatic claim");
  f.service.onDestroy();
 }
 static void pinRetry(String scenario)throws Exception{
  HandoffFixture f=new HandoffFixture("");
  enableTargetOutputRoute(f.service);
  CompanionLink.optIn=true;
  HandoffService.onSmartRouterChanged(TARGET,true);
  set(f.service,"selfMac","");
  set(f.service,"deviceConfig",DeviceConfig.create(TARGET,"",""));
  MediaController player=new MediaController(2);
  f.manager.active.add(player);
  f.manager.lastListener.onActiveSessionsChanged(f.manager.active);
  HandoffService.setKeepLocal(f.service,TARGET,true);
  f.probe.listener.packet(hosts(2,3,4));
  f.probe.packets.clear();
  playback(player,3);
  f.audioSource(f.probe,2);
  f.audioSource(f.probe,0,0);
  SystemClock.now+=69;
  playback(player,2);
  SystemClock.now+=222;
  f.audioSource(f.probe,3);
  f.handler.advanceBy(3599);
  expect(player.played==0 && f.probe.packets.isEmpty(),"wait past AudioFlinger standby before resuming");
  SystemClock.now+=3378;
  f.handler.advanceBy(1);
  expect(player.played==1 && f.probe.packets.size()==1,"initial resume and switch");
  f.audioSource(f.probe,0,0);
  playback(player,3);
  f.handler.advanceBy(3900);
  expect(f.probe.packets.size()==1 && f.disconnects==0,"idle gap is not proof of continued takeover");
  if(scenario.equals("pin-unlock"))HandoffService.setKeepLocal(f.service,TARGET,false);
  if(scenario.equals("pin-local"))f.audioSource(f.probe,2);
  if(scenario.equals("pin-call"))f.listener.onAudioModeChanged(AudioManager.MODE_IN_CALL);
  if(scenario.equals("pin-stop"))playback(player,2);
  if(!scenario.equals("pin-idle"))f.audioSource(f.probe,3);
  if(scenario.equals("pin-device-wide")){
   CompanionLink.profileOnlyValue=false;
   f.handler.advanceBy(15000);
   expect(f.disconnects==0 && f.connects==0,"no device-wide cycle");
  }else if(scenario.equals("pin-idle")){
   // Persistent sourceType==0 while playing (AVDTP REMOTE_SUSPEND silent stall) recovers via one A2DP cycle
   // without sending pointless extra ManualRoute retries.
   f.handler.advanceBy(3199);
   expect(f.disconnects==0 && f.probe.packets.size()==1,"wait full idle window before silent-stall recovery");
   f.handler.advanceBy(1);
   expect(f.disconnects==1 && f.connects==0 && f.probe.packets.size()==1,"silent stall triggers one A2DP disconnect");
   f.a2dpStateChanged(BluetoothProfile.STATE_DISCONNECTED);
   f.handler.advanceBy(2000);
   expect(f.connects==1 && f.disconnects==1,"silent stall completes reconnect");
  }else if(scenario.equals("pin-no-confirm") || scenario.equals("pin-call-during")){
   f.handler.advanceBy(4200);
   expect(f.disconnects==1,"disconnect request");
   if(scenario.equals("pin-call-during")){
    f.a2dpStateChanged(BluetoothProfile.STATE_DISCONNECTED);
    f.listener.onAudioModeChanged(AudioManager.MODE_IN_CALL);
   }
   f.handler.advanceBy(15000);
   expect(f.connects==0 && f.disconnects==1 && player.played==1,"no reconnect after call or missing confirmation");
  }else if(!scenario.equals("pin-cycle")){
   f.handler.advanceBy(15000);
   expect(f.disconnects==0 && f.probe.packets.size()==1,"cancelled: "+scenario);
  }else{
   f.handler.advanceBy(4199);
   expect(f.disconnects==0 && f.probe.packets.size()==3,"exactly two retries");
   for(byte[] pkt:f.probe.packets)expect(Arrays.equals(pkt,RoutingPackets.hijack(PEER,"ManualRoute")),"only current source");
   f.handler.advanceBy(1);
   expect(f.disconnects==1 && f.connects==0,"one media disconnect");
   f.a2dpStateChanged(BluetoothProfile.STATE_DISCONNECTING);
   playback(player,2);
   f.a2dpStateChanged(BluetoothProfile.STATE_DISCONNECTED);
   f.handler.advanceBy(1999);
   expect(f.connects==0,"wait after actual disconnect");
   f.handler.advanceBy(1);
   expect(f.connects==1,"one reconnect");
   f.a2dpStateChanged(BluetoothProfile.STATE_CONNECTING);
   f.a2dpStateChanged(BluetoothProfile.STATE_CONNECTED);
   f.handler.advanceBy(600);
   expect(player.played==2,"restore interrupted session on target only");
   playback(player,3);
   f.audioSource(f.probe,3);
   f.handler.advanceBy(60000);
   expect(f.connects==1 && f.disconnects==1 && f.probe.packets.size()==3,"bounded recovery");
  }
  f.service.onDestroy();
 }
 static void pinShortNotification()throws Exception{
  HandoffFixture f=new HandoffFixture("");
  enableTargetOutputRoute(f.service);
  CompanionLink.optIn=true;
  HandoffService.onSmartRouterChanged(TARGET,true);
  set(f.service,"selfMac","");
  set(f.service,"deviceConfig",DeviceConfig.create(TARGET,"",""));
  MediaController player=new MediaController(2);
  f.manager.active.add(player);
  f.manager.lastListener.onActiveSessionsChanged(f.manager.active);
  HandoffService.setKeepLocal(f.service,TARGET,true);
  f.probe.listener.packet(hosts(2,3,4));
  f.probe.packets.clear();
  // Case 1: Short iPhone notification ends (P -> 0) before the 3.6s standby timer fires.
  SystemClock.now+=10000;
  playback(player,3);
  f.audioSource(f.probe,2);
  f.audioSource(f.probe,0,0);
  SystemClock.now+=70;
  playback(player,2);
  SystemClock.now+=180;
  f.audioSource(f.probe,3);
  SystemClock.now+=650;
  f.audioSource(f.probe,0,0);
  SystemClock.now+=2770;
  f.handler.advanceBy(3600);
  expect(player.played==1,"short notification ending before standby timer still resumes tablet");
  expect(f.probe.packets.isEmpty(),"no redundant ManualRoute when notification already ended");
  // Local source confirms after resume -> PinnedRecovery cancels cleanly without A2DP cycling.
  playback(player,3);
  f.audioSource(f.probe,2);
  f.handler.advanceBy(15000);
  expect(f.disconnects==0,"confirmed local source after short notification skips A2DP cycle");
  // Case 2: Ultra-short notification finishes before PLAYER state=2 arrives, then stalls at type=0.
  SystemClock.now+=10000;
  f.audioSource(f.probe,0,0);
  SystemClock.now+=60;
  f.audioSource(f.probe,3);
  SystemClock.now+=120;
  f.audioSource(f.probe,0,0);
  SystemClock.now+=30;
  playback(player,2);
  SystemClock.now+=3600;
  f.handler.advanceBy(3600);
  expect(player.played==2,"ultra-short notification finishing before pause still resumes tablet");
  playback(player,3);
  f.handler.advanceBy(7100);
  expect(f.disconnects==1 && f.probe.packets.isEmpty(),"stalled silent recovery after short notification cycles A2DP once");
  f.service.onDestroy();
 }
 static void pinManualEarlyPlay()throws Exception{
  HandoffFixture f=new HandoffFixture("");
  enableTargetOutputRoute(f.service);
  CompanionLink.optIn=true;
  HandoffService.onSmartRouterChanged(TARGET,true);
  set(f.service,"selfMac","");
  set(f.service,"deviceConfig",DeviceConfig.create(TARGET,"",""));
  MediaController player=new MediaController(2);
  f.manager.active.add(player);
  f.manager.lastListener.onActiveSessionsChanged(f.manager.active);
  HandoffService.setKeepLocal(f.service,TARGET,true);
  f.probe.listener.packet(hosts(2,3,4));
  f.probe.packets.clear();
  SystemClock.now+=10000;
  playback(player,3);
  f.audioSource(f.probe,2);
  f.audioSource(f.probe,0,0);
  SystemClock.now+=70;
  playback(player,2);
  SystemClock.now+=180;
  f.audioSource(f.probe,3);
  // User manually taps Play at +1s (inside 3s REMOTE_SUSPEND window).
  SystemClock.now+=820;
  f.handler.advanceBy(1000);
  playback(player,3);
  expect(player.played==0,"manual early play cancels automatic resume without double play");
  expect(f.probe.packets.size()==1 && Arrays.equals(f.probe.packets.get(0),RoutingPackets.hijack(PEER,"ManualRoute")),
   "manual early play still reclaims active remote source");
  // AirPods kicks iPhone off -> AUDIO_SOURCE stays type=0 due to REMOTE_SUSPEND.
  f.audioSource(f.probe,0,0);
  f.handler.advanceBy(7099);
  expect(f.disconnects==0,"wait idle window before cycling A2DP after early manual play");
  f.handler.advanceBy(1);
  expect(f.disconnects==1,"early manual play REMOTE_SUSPEND deadlock recovers via A2DP cycle");
  f.a2dpStateChanged(BluetoothProfile.STATE_DISCONNECTING);
  playback(player,2);
  f.a2dpStateChanged(BluetoothProfile.STATE_DISCONNECTED);
  f.handler.advanceBy(2000);
  expect(f.connects==1,"reconnect submitted after disconnect");
  f.a2dpStateChanged(BluetoothProfile.STATE_CONNECTED);
  f.handler.advanceBy(500);
  expect(player.played==1,"restores player paused by A2DP recovery cycle");
  f.service.onDestroy();
 }
 static void pinIdleResetAndRepeat()throws Exception{
  HandoffFixture f=new HandoffFixture("");
  enableTargetOutputRoute(f.service);
  CompanionLink.optIn=true;
  HandoffService.onSmartRouterChanged(TARGET,true);
  set(f.service,"selfMac","");
  set(f.service,"deviceConfig",DeviceConfig.create(TARGET,"",""));
  MediaController player=new MediaController(2);
  f.manager.active.add(player);
  f.manager.lastListener.onActiveSessionsChanged(f.manager.active);
  HandoffService.setKeepLocal(f.service,TARGET,true);
  f.probe.listener.packet(hosts(2,3,4));
  f.probe.packets.clear();
  SystemClock.now+=10000;
  playback(player,3);
  f.audioSource(f.probe,2);
  f.audioSource(f.probe,0,0);
  SystemClock.now+=70;
  playback(player,2);
  SystemClock.now+=180;
  f.audioSource(f.probe,3);
  SystemClock.now+=3420;
  f.handler.advanceBy(3600);
  expect(player.played==1 && f.probe.packets.size()==1,"initial resume and switch");
  playback(player,3);
  // 5 idle checks (2600 + 4*750 = 5600ms), then peer returns -> pin-retry-1 must reset idleChecks.
  f.audioSource(f.probe,0,0);
  f.handler.advanceBy(5600);
  expect(f.disconnects==0 && f.probe.packets.size()==1,"five idle checks stay in VERIFY");
  f.audioSource(f.probe,3);
  f.handler.advanceBy(750);
  expect(f.probe.packets.size()==2 && f.disconnects==0,"pin-retry-1 sent after peer returns");
  // Now 5 more idle checks (2000 + 4*750 = 5000ms) must NOT trigger premature silent-stall disconnect.
  f.audioSource(f.probe,0,0);
  f.handler.advanceBy(5000);
  expect(f.disconnects==0,"idleChecks reset after pin-retry-1 avoids premature disconnect");
  // Local source confirms -> cancels PinnedRecovery and resets localRetryUsed for future takeovers.
  f.audioSource(f.probe,2);
  f.handler.advanceBy(15000);
  expect(f.disconnects==0 && f.probe.packets.size()==2,"local confirmation cancels recovery");
  // With known local/peer identity, another remote takeover during the same continuous playback
  // session (without pausing) must be able to reclaim again because localRetryUsed was reset.
  set(f.service,"selfMac",SELF);
  set(f.service,"deviceConfig",DeviceConfig.create(TARGET,SELF,PEER));
  set(f.service,"peerMac",PEER);
  ((Set<String>)get(f.service,"peers")).add(PEER);
  f.probe.packets.clear();
  f.audioSource(f.probe,3);
  expect(f.probe.packets.stream().anyMatch(p->Arrays.equals(p,RoutingPackets.hijack(PEER,"ManualRoute"))),
   "localRetryUsed reset allows subsequent reclaim during same playback session");
  f.audioSource(f.probe,2);
  f.probe.packets.clear();
  f.audioSource(f.probe,3);
  expect(f.probe.packets.stream().anyMatch(p->Arrays.equals(p,RoutingPackets.hijack(PEER,"ManualRoute"))),
   "repeated local confirmation keeps resetting localRetryUsed");
  f.service.onDestroy();
 }
 static void pinConnectingPauseAndDelayedRoute()throws Exception{
  HandoffFixture f=new HandoffFixture("");
  enableTargetOutputRoute(f.service);
  CompanionLink.optIn=true;
  HandoffService.onSmartRouterChanged(TARGET,true);
  set(f.service,"selfMac","");
  set(f.service,"deviceConfig",DeviceConfig.create(TARGET,"",""));
  MediaController player=new MediaController(2);
  f.manager.active.add(player);
  f.manager.lastListener.onActiveSessionsChanged(f.manager.active);
  HandoffService.setKeepLocal(f.service,TARGET,true);
  f.probe.listener.packet(hosts(2,3,4));
  f.probe.packets.clear();
  SystemClock.now+=10000;
  playback(player,3);
  f.audioSource(f.probe,2);
  f.audioSource(f.probe,0,0);
  SystemClock.now+=70;
  playback(player,2);
  SystemClock.now+=180;
  f.audioSource(f.probe,3);
  SystemClock.now+=3420;
  f.handler.advanceBy(3600);
  playback(player,3);
  // Persistent remote source exhausts 2 retries and disconnects A2DP (2600 + 2000 + 2000 = 6600ms).
  f.handler.advanceBy(6600);
  expect(f.disconnects==1,"disconnect initiated");
  f.a2dpStateChanged(BluetoothProfile.STATE_DISCONNECTED);
  f.handler.advanceBy(2000);
  expect(f.connects==1,"reconnect submitted");
  // Late pause arrives during CONNECTING: must mark pausedByDisconnect instead of cancelling.
  f.a2dpStateChanged(BluetoothProfile.STATE_CONNECTING);
  playback(player,2);
  // Output route is not yet switched back to AirPods when CONNECTED arrives.
  AudioManager audio=(AudioManager)get(f.service,"audio");
  audio.attributesDevices=Collections.emptyList();
  f.a2dpStateChanged(BluetoothProfile.STATE_CONNECTED);
  f.handler.advanceBy(1500);
  expect(player.played==1,"RESTORE waits while output route is not yet confirmed");
  // Target output stabilizes before retry budget expires -> restores paused player.
  enableTargetOutputRoute(f.service);
  f.handler.advanceBy(500);
  expect(player.played==2,"RESTORE resumes player paused during CONNECTING once target output confirms");
  f.service.onDestroy();
 }
 static void pinBufferingCallAndRestoreReset()throws Exception{
  HandoffFixture f=new HandoffFixture("");
  enableTargetOutputRoute(f.service);
  CompanionLink.optIn=true;
  HandoffService.onSmartRouterChanged(TARGET,true);
  set(f.service,"selfMac","");
  set(f.service,"deviceConfig",DeviceConfig.create(TARGET,"",""));
  MediaController player=new MediaController(2);
  f.manager.active.add(player);
  f.manager.lastListener.onActiveSessionsChanged(f.manager.active);
  HandoffService.setKeepLocal(f.service,TARGET,true);
  f.probe.listener.packet(hosts(2,3,4));
  f.probe.packets.clear();
  // 1) Manual early play going through STATE_BUFFERING (6) -> STATE_PLAYING (3) must NOT
  // cancel pinnedPausedPlayer/pinnedSwitchRemote and must still reclaim + start PinnedRecovery.
  SystemClock.now+=10000;
  playback(player,3);
  f.audioSource(f.probe,2);
  f.audioSource(f.probe,0,0);
  SystemClock.now+=70;
  playback(player,2);
  SystemClock.now+=180;
  f.audioSource(f.probe,3);
  SystemClock.now+=700;
  f.handler.advanceBy(880);
  playback(player,PlaybackState.STATE_BUFFERING);
  SystemClock.now+=120;
  f.handler.advanceBy(120);
  playback(player,3);
  expect(player.played==0,"manual early play through BUFFERING does not double-play");
  expect(f.probe.packets.size()==1 && Arrays.equals(f.probe.packets.get(0),RoutingPackets.hijack(PEER,"ManualRoute")),
   "manual early play through BUFFERING still reclaims active remote source");
  // Persistent sourceType==0 recovers via A2DP cycle even when player does NOT pause during cycling,
  // and confirming localSource during RESTORE must reset localRetryUsed under simulate-rootless.
  f.audioSource(f.probe,0,0);
  f.handler.advanceBy(7100);
  expect(f.disconnects==1,"silent stall after buffering early play cycles A2DP once");
  f.a2dpStateChanged(BluetoothProfile.STATE_DISCONNECTED);
  f.handler.advanceBy(2000);
  expect(f.connects==1,"reconnect submitted");
  f.a2dpStateChanged(BluetoothProfile.STATE_CONNECTED);
  // Local source confirms while PinnedRecovery is in RESTORE (player never paused).
  f.audioSource(f.probe,2);
  expect(Boolean.FALSE.equals(get(f.service,"localRetryUsed")),
   "local source confirmation during RESTORE resets localRetryUsed even when selfMac is empty");
  f.handler.advanceBy(500);
  // 2) Remote call (type=1) arriving after P(type=2) BEFORE PLAYER state=2 must clear the
  // latched switch even if the call ends before 3.6s.
  f.probe.packets.clear();
  SystemClock.now+=10000;
  f.audioSource(f.probe,2);
  f.audioSource(f.probe,0,0);
  SystemClock.now+=80;
  f.audioSource(f.probe,3,2);
  SystemClock.now+=50;
  f.audioSource(f.probe,3,1);
  SystemClock.now+=40;
  playback(player,2);
  SystemClock.now+=1000;
  f.audioSource(f.probe,0,0);
  SystemClock.now+=2600;
  f.handler.advanceBy(3600);
  expect(player.played==0,"remote call before pause must cancel latched switch even if call ends before 3.6s");
  // 3) Returning to local source (0 -> T) without pausing must clear latched switch so a
  // subsequent manual pause within 350ms does not falsely auto-resume.
  SystemClock.now+=10000;
  playback(player,3);
  f.audioSource(f.probe,2);
  f.audioSource(f.probe,0,0);
  SystemClock.now+=80;
  f.audioSource(f.probe,3,2);
  SystemClock.now+=80;
  f.audioSource(f.probe,0,0);
  SystemClock.now+=60;
  f.audioSource(f.probe,2,2);
  SystemClock.now+=60;
  playback(player,2);
  SystemClock.now+=3600;
  f.handler.advanceBy(3600);
  expect(player.played==0,"returning to local source before pause clears latched switch and blocks false resume");
  // 4) Scheduler jitter past 4500ms (up to 5000ms) still resumes a valid switch.
  SystemClock.now+=10000;
  playback(player,3);
  f.audioSource(f.probe,2);
  f.audioSource(f.probe,0,0);
  SystemClock.now+=70;
  playback(player,2);
  SystemClock.now+=180;
  f.audioSource(f.probe,3);
  SystemClock.now+=4600;
  f.handler.advanceBy(3600);
  expect(player.played==1,"moderate scheduler jitter past 4.5s still resumes valid switch");
  f.service.onDestroy();
 }
 static void smartPause()throws Exception{
  HandoffFixture f=new HandoffFixture("");
  enableTargetOutputRoute(f.service);
  CompanionLink.optIn=true;
  HandoffService.onSmartRouterChanged(TARGET,true);
  set(f.service,"selfMac","");
  set(f.service,"deviceConfig",DeviceConfig.create(TARGET,"",""));
  MediaController player=new MediaController(2), other=new MediaController(2);
  f.manager.active.add(player);
  f.manager.active.add(other);
  f.manager.lastListener.onActiveSessionsChanged(f.manager.active);
  HandoffService.setKeepLocal(f.service,TARGET,true);
  f.probe.listener.packet(new byte[]{4,0,4,0,6,0,1,1});
  f.probe.listener.packet(hosts(2,3,4));
  f.probe.packets.clear();
  SystemClock.now+=10000;
  playback(player,3);
  f.audioSource(f.probe,2);
  f.audioSource(f.probe,0,0);
  SystemClock.now+=72;
  playback(player,2);
  SystemClock.now+=274;
  f.audioSource(f.probe,3);
  f.handler.advanceBy(3599);
  expect(player.played==0,"do not resume before standby delay");
  SystemClock.now+=3326;
  f.handler.advanceBy(1);
  expect(player.played==1 && other.played==0 && f.disconnects==0,"rootless source change resumes only paused player");
  expect(f.probe.packets.size()==1 && Arrays.equals(f.probe.packets.get(0),RoutingPackets.hijack(PEER,"ManualRoute")),
    "after stale wear baseline request only the observed new source");
  expect("".equals(get(f.service,"peerMac")) && "".equals(get(f.service,"selfMac")),"no guessed identity saved");
  f.probe.packets.clear();
  for(String scenario:new String[]{"cooldown","pause-only","same","late","late-switch","remote-call","call","ear","speaker","unlock","removed"}){
   if(!scenario.equals("cooldown"))SystemClock.now+=6000;
   playback(player,3);
   f.audioSource(f.probe,2);
   f.audioSource(f.probe,0,0);
   SystemClock.now+=scenario.equals("late")?1000:30;
   playback(player,2);
   if(scenario.equals("late-switch")){
    SystemClock.now+=1500;
    f.audioSource(f.probe,3);
   }else if(scenario.equals("remote-call")){
    f.audioSource(f.probe,3,1);
   }else if(!scenario.equals("pause-only")){
    f.audioSource(f.probe,scenario.equals("same")?2:3);
   }
   AudioManager audio=(AudioManager)get(f.service,"audio");
   if(scenario.equals("call"))audio.mode=AudioManager.MODE_IN_CALL;
   if(scenario.equals("ear"))f.probe.listener.packet(new byte[]{4,0,4,0,6,0,1,1});
   if(scenario.equals("speaker"))audio.attributesDevices=Collections.singletonList(new AudioDeviceInfo(AudioDeviceInfo.TYPE_BUILTIN_SPEAKER,"","Speaker"));
   if(scenario.equals("unlock"))HandoffService.setKeepLocal(f.service,TARGET,false);
   if(scenario.equals("removed")){f.manager.active.remove(player);f.manager.lastListener.onActiveSessionsChanged(f.manager.active);}
   f.handler.advanceBy(3700);
   expect(player.played==1 && other.played==0,"no accidental resume: "+scenario);
   audio.mode=AudioManager.MODE_NORMAL;
   if(scenario.equals("ear"))f.probe.listener.packet(new byte[]{4,0,4,0,6,0,0,0});
   if(scenario.equals("speaker"))enableTargetOutputRoute(f.service);
   if(scenario.equals("unlock"))HandoffService.setKeepLocal(f.service,TARGET,true);
  }
  expect(f.probe.packets.isEmpty(),"no route for unrelated pauses");
  f.probe.listener.packet(hosts(2,4));
  SystemClock.now+=6000;
  playback(other,3);
  f.audioSource(f.probe,2);
  f.audioSource(f.probe,0,0);
  playback(other,2);
  f.audioSource(f.probe,3);
  f.handler.advanceBy(3600);
  expect(f.probe.packets.isEmpty() && other.played==1,"never address an unlisted source");
  f.probe.listener.packet(hosts(2,3));
  set(f.service,"selfMac",SELF);
  set(f.service,"deviceConfig",DeviceConfig.create(TARGET,SELF,PEER));
  SystemClock.now+=6000;
  playback(other,3);
  f.audioSource(f.probe,2);
  playback(other,2);
  SystemClock.now+=20;
  f.audioSource(f.probe,0,0);
  SystemClock.now+=230;
  f.audioSource(f.probe,3);
  f.handler.advanceBy(3600);
  expect(other.played==2 && player.played==1,"known peer and pause before idle report");
  f.service.onDestroy();
 }
 static void smartPin()throws Exception{
  CompanionLink.optIn=true;
  HandoffFixture f=new HandoffFixture();
  MediaController player=new MediaController(2);
  f.manager.active.add(player);
  f.manager.lastListener.onActiveSessionsChanged(f.manager.active);
  playback(player,3);
  f.handler.advanceBy(200);
  f.a2dpStateChanged(BluetoothProfile.STATE_CONNECTED);
  enableTargetOutputRoute(f.service);
  playback(player,2);
  f.handler.advanceBy(1000);
  expect(HandoffService.executeShortcutAction(ShortcutActionPolicy.Action.TOGGLE_KEEP_LOCAL).accepted,"pin shortcut");
  f.handler.advanceBy(6000);
  expect(f.disconnects==0 && HandoffService.keepLocalEnabled(f.service,TARGET),"pin cancels scheduled release without AACP");
  f.probe.listener.ready();
  playback(player,3);
  f.handler.advanceBy(200);
  f.probe.packets.clear();
  f.audioSource(f.probe,3);
  f.audioSource(f.probe,3);
  f.handler.advanceBy(2500);
  int requests=0;
  for(byte[] packet:f.probe.packets) if(Arrays.equals(packet,RoutingPackets.hijack(PEER,"ManualRoute")))requests++;
  expect(requests==1 && f.disconnects==0,"one pinned request without profile cycling");
  playback(player,2);
  f.handler.advanceBy(6000);
  expect(f.disconnects==0,"new idle period also protected");
  HandoffService.setKeepLocalFromNotification(TARGET,false);
  f.handler.advanceBy(5100);
  expect(f.disconnects==1,"unlock restarts idle delay");
  f.a2dpStateChanged(BluetoothProfile.STATE_DISCONNECTED);
  HandoffService.setKeepLocal(f.service,TARGET,true);
  expect(f.connects==2,"pin requests reconnect");
  f.a2dpStateChanged(BluetoothProfile.STATE_CONNECTED);
  expect(HandoffService.manualYield(TARGET) && !HandoffService.keepLocalEnabled(f.service,TARGET),"manual yield unlocks");
  f.service.onDestroy();
 }
 static void smartRouterReady()throws Exception{
  CompanionLink.optIn=true;
  HandoffFixture f=new HandoffFixture();
  MediaController player=new MediaController(2);
  f.manager.active.add(player);
  f.manager.lastListener.onActiveSessionsChanged(f.manager.active);
  playback(player,3);
  f.probe.listener.ready();
  f.handler.advanceBy(200);
  expect(f.connects==1 && f.claims()==0,"AACP ready preserves pending profile connect");
  f.a2dpStateChanged(BluetoothProfile.STATE_CONNECTED);
  enableTargetOutputRoute(f.service);
  playback(player,2);
  f.handler.advanceBy(5100);
  expect(f.disconnects==1,"idle release while AACP ready");
  f.a2dpStateChanged(BluetoothProfile.STATE_DISCONNECTED);
  expect(HandoffService.executeShortcutAction(ShortcutActionPolicy.Action.MANUAL_HANDOFF).accepted,"sidebar take");
  f.a2dpStateChanged(BluetoothProfile.STATE_CONNECTED);
  expect(HandoffService.executeShortcutAction(ShortcutActionPolicy.Action.MANUAL_YIELD).accepted,"sidebar yield");
  expect(f.connects==2 && f.disconnects==2 && f.claims()==0,"profile controls only");
  f.service.onDestroy();
 }
 static void rootlessLoop()throws Exception{
  CompanionLink.optIn=true;
  HandoffFixture f=new HandoffFixture();
  MediaController player=new MediaController(2);
  f.manager.active.add(player);
  f.manager.lastListener.onActiveSessionsChanged(Collections.singletonList(player));
  for(int i=0;i<100;i++){
   android.os.SystemClock.now += 3000;
   playback(player,3);
   playback(player,3);
   f.handler.advanceBy(150);
   expect(f.connects==i+1,"one connect per edge "+i);
   android.os.SystemClock.now += 500;
   f.a2dpStateChanged(BluetoothProfile.STATE_CONNECTED);
   enableTargetOutputRoute(f.service);
   if(i%2==0){
    playback(player,2);
    f.handler.advanceBy(4000);
    playback(player,3);
    f.handler.advanceBy(2000);
    expect(f.disconnects==i,"no stale idle action "+i);
   }
   playback(player,2);
   f.handler.advanceBy(5100);
   expect(f.disconnects==i+1,"single idle release "+i);
   f.a2dpStateChanged(BluetoothProfile.STATE_DISCONNECTED);
   playback(player,3);
   f.handler.advanceBy(150);
   expect(f.connects==i+1,"no cooldown bounce "+i);
   playback(player,2);
   f.handler.advanceBy(3000);
  }
  f.service.onDestroy();
 }
 static void rootless()throws Exception{
  CompanionLink.optIn=true;
  HandoffFixture f=new HandoffFixture();
  final int[] headsetDisconnects={0};
  BluetoothProfile headset=new BluetoothProfile(){
   @Override public int getConnectionState(BluetoothDevice d){return BluetoothProfile.STATE_CONNECTED;}
   public boolean disconnect(BluetoothDevice d){headsetDisconnects[0]++;return true;}
  };
  f.adapter.lastHeadsetListener.onServiceConnected(BluetoothProfile.HEADSET,headset);
  MediaController player=new MediaController(PlaybackState.STATE_PAUSED);
  f.manager.active.add(player);
  f.manager.lastListener.onActiveSessionsChanged(Collections.singletonList(player));
  AudioManager audio=(AudioManager)get(f.service,"audio");
  // Silent/ghost MediaSession state=3 must not hijack A2DP.
  audio.musicActive=false;
  playback(player,PlaybackState.STATE_PLAYING);
  f.handler.advanceBy(500);
  expect(f.connects==0,"silent ghost session must not trigger rootless connect");
  // Transient <150ms play burst must not hijack A2DP.
  audio.musicActive=true;
  playback(player,PlaybackState.STATE_PAUSED);
  playback(player,PlaybackState.STATE_PLAYING);
  f.handler.advanceBy(80);
  playback(player,PlaybackState.STATE_PAUSED);
  f.handler.advanceBy(200);
  expect(f.connects==0,"transient play burst must not trigger rootless connect");
  // Real sustained playback triggers exactly one connect after 150ms debounce.
  playback(player,PlaybackState.STATE_PLAYING);
  f.handler.advanceBy(149);
  expect(f.connects==0,"debounce waits 150ms");
  f.handler.advanceBy(1);
  expect(f.connects==1,"one connect without AAP");
  f.a2dpStateChanged(BluetoothProfile.STATE_CONNECTED);
  enableTargetOutputRoute(f.service);
  playback(player,2);
  f.handler.advanceBy(4999);
  expect(f.disconnects==0 && headsetDisconnects[0]==0,"no early release");
  playback(player,3);
  f.handler.advanceBy(1000);
  expect(f.disconnects==0 && headsetDisconnects[0]==0,"resume cancels idle release");
  playback(player,2);
  audio.mode=AudioManager.MODE_IN_COMMUNICATION;
  f.listener.onAudioModeChanged(audio.mode);
  f.handler.advanceBy(6000);
  expect(f.disconnects==0 && headsetDisconnects[0]==0,"protect call");
  audio.mode=AudioManager.MODE_NORMAL;
  f.listener.onAudioModeChanged(audio.mode);
  f.handler.advanceBy(4999);
  expect(f.disconnects==0 && headsetDisconnects[0]==0,"post-call grace");
  f.handler.advanceBy(1);
  expect(f.disconnects==1,"release acquired profile");
  expect(headsetDisconnects[0]==1,"idle release also disconnects auto-attached HFP");
  f.a2dpStateChanged(BluetoothProfile.STATE_DISCONNECTED);
  expect(HandoffService.manualHandoff(TARGET),"manual request overrides cooldown");
  expect(f.connects==2,"exactly one explicit connect");
  f.a2dpStateChanged(BluetoothProfile.STATE_CONNECTED);
  f.handler.advanceBy(10000);
  expect(f.disconnects==1,"leave manual selection alone");
  playback(player,3);
  expect(HandoffService.manualYield(TARGET),"manual yield pauses active player and releases A2DP+HFP");
  expect(player.paused==1 && f.disconnects==2 && headsetDisconnects[0]==2,"manual yield disconnects both profiles");
  f.a2dpStateChanged(BluetoothProfile.STATE_DISCONNECTED);
  // Wait beyond the manual yield guard before starting a new playback.
  f.probe.listener.ready();
  android.os.SystemClock.now += 4100;
  f.handler.advanceBy(4100);
  playback(player,2);
  playback(player,3);
  f.handler.advanceBy(200);
  expect(f.connects==3 && f.claims()==0,"AACP ready keeps Smart Router active");
  f.service.onDestroy();
 }
 static void speakerRouteSkipsHandoffAndManualTakeWorks()throws Exception{
  AapProbe.failStart=false;AapProbe.created.clear();
  MediaSessionManager manager=new MediaSessionManager();
  HandoffService s=service(manager);
  s.onCreate();
  AudioManager audio=(AudioManager)get(s,"audio");
  audio.outputs=new AudioDeviceInfo[]{
   new AudioDeviceInfo(AudioDeviceInfo.TYPE_BUILTIN_SPEAKER,"","Speaker"),
   new AudioDeviceInfo(AudioDeviceInfo.TYPE_BLUETOOTH_A2DP,TARGET,"AirPods")
  };
  audio.attributesDevices=Collections.singletonList(new AudioDeviceInfo(AudioDeviceInfo.TYPE_BUILTIN_SPEAKER,"","Speaker"));
  s.onStartCommand(new Intent().putExtra("address",TARGET).putExtra("local_mac",SELF).putExtra("peer_address",PEER)
   .putExtra(HandoffService.EXTRA_SESSION_MODE,"AUTO_HANDOFF"),0,1);
  AapProbe probe=AapProbe.created.get(0);
  probe.listener.ready();
  ((Set<String>)get(s,"peers")).add(PEER);
  probe.packets.clear();
  MediaController player=new MediaController(PlaybackState.STATE_PLAYING);
  manager.active.add(player);
  manager.lastListener.onActiveSessionsChanged(Collections.singletonList(player));
  byte[] ownershipTrue=RoutingPackets.ownership(true);
  for(byte[] p:probe.packets){
   expect(!Arrays.equals(p,ownershipTrue),"speaker route must skip automatic handoff TAKE");
  }
  expect(HandoffService.sessionStatus(TARGET).handoffDescription.contains("保留当前播放"),
   "skipped handoff explains current playback is kept and manual switch is available");
  expect(HandoffService.manualHandoff(TARGET),"manualHandoff succeeds when AUTO_HANDOFF session is ready");
  boolean manualTook=false,manualRoute=false;
  for(byte[] p:probe.packets){
   if(Arrays.equals(p,ownershipTrue)) manualTook=true;
   if(Arrays.equals(p,RoutingPackets.hijack(PEER,"ManualRoute"))) manualRoute=true;
  }
  expect(manualTook,"manualHandoff sends ownership(true)");
  expect(manualRoute,"only an explicit manual handoff sends ManualRoute");
  expect(probe.packets.stream().anyMatch(p->Arrays.equals(p,RoutingPackets.showNearbyUi(PEER,"ManualRoute")))
      && get(s,"takeoverGracePending")==null,"manual handoff sends the nearby UI with no takeover grace");
  audio.attributesDevices=Collections.singletonList(new AudioDeviceInfo(AudioDeviceInfo.TYPE_BLUETOOTH_A2DP,TARGET,"AirPods"));
  player.setPlaybackState(PlaybackState.STATE_PAUSED);
  player.callbacks.iterator().next().onPlaybackStateChanged(new PlaybackState(PlaybackState.STATE_PAUSED));
  player.setPlaybackState(PlaybackState.STATE_PLAYING);
  player.callbacks.iterator().next().onPlaybackStateChanged(new PlaybackState(PlaybackState.STATE_PLAYING));
  probe.listener.packet(RoutingPackets.ownership(true));
  probe.listener.packet(RoutingPackets.ownership(false));
  player.setPlaybackState(PlaybackState.STATE_PAUSED);
  player.callbacks.iterator().next().onPlaybackStateChanged(new PlaybackState(PlaybackState.STATE_PAUSED));
  ((Handler)get(s,"handler")).flushDelayed();
  expect(!HandoffService.sessionStatus(TARGET).handoffDescription.contains("未成功"),
   "normal ownership release invalidates pending handoff check");
  s.onDestroy();
 }
 static void autoStartAndNotificationActions()throws Exception{
  AapProbe.failStart=false;AapProbe.created.clear();
  Context ctx=new Context();
  NotificationManager nm=new NotificationManager();
  ctx.services.put(NotificationManager.class,nm);
  ctx.prefs.values.put("target",TARGET);
  ctx.prefs.values.put("local",SELF);
  ctx.prefs.values.put("peer",PEER);
  BluetoothAutoStartReceiver receiver=new BluetoothAutoStartReceiver();
  ctx.bluetoothPermissionGranted=false;
  Intent connectIntent=new Intent(BluetoothDevice.ACTION_ACL_CONNECTED).putExtra(BluetoothDevice.EXTRA_DEVICE,(Object)new BluetoothDevice(TARGET));
  receiver.onReceive(ctx,connectIntent);
  expect(ctx.startedForegroundServices.isEmpty(),"missing permission never auto-starts service");

  ctx.bluetoothPermissionGranted=true;
  ctx.prefs.booleans.put(BluetoothAutoStartReceiver.PREF_AUTO_START_OPT_IN,false);
  receiver.onReceive(ctx,connectIntent);
  expect(ctx.startedForegroundServices.isEmpty(),"remembered target without opt-in never auto-starts AUTO_HANDOFF");

  ctx.prefs.booleans.put(BluetoothAutoStartReceiver.PREF_AUTO_START_OPT_IN,true);
  receiver.onReceive(ctx,connectIntent);
  expect(ctx.startedForegroundServices.size()==1,"opted-in target ACL connect auto-starts service");
  Intent launched=ctx.startedForegroundServices.get(0);
  expect("AUTO_HANDOFF".equals(launched.getStringExtra(HandoffService.EXTRA_SESSION_MODE)),"auto-start requests AUTO_HANDOFF");
  expect(launched.getBooleanExtra(HandoffService.EXTRA_AUTO_STARTED,false),"auto-start marks EXTRA_AUTO_STARTED");

  MediaSessionManager manager=new MediaSessionManager();
  HandoffService s=service(manager);
  s.onCreate();
  s.onStartCommand(launched,0,1);
  AapProbe probe=AapProbe.created.get(0);
  probe.listener.ready();
  ((Set<String>)get(s,"peers")).add(PEER);
  probe.packets.clear();
  NotificationActionReceiver actionReceiver=new NotificationActionReceiver();
  actionReceiver.onReceive(ctx,new Intent(HandoffService.ACTION_MANUAL_HANDOFF).putExtra("address",TARGET));
  boolean manualTook=false;
  for(byte[] p:probe.packets){
   if(Arrays.equals(p,RoutingPackets.ownership(true))) manualTook=true;
  }
  expect(manualTook,"NotificationActionReceiver ACTION_MANUAL_HANDOFF executes manual take");
  s.onDestroy();

  BluetoothAutoStartReceiver.onUserStoppedOrDowngraded();
  ctx.services.put(BluetoothManager.class,new BluetoothManager());
  Field receiverHandler=BluetoothAutoStartReceiver.class.getDeclaredField("HANDLER");
  receiverHandler.setAccessible(true);
  Handler debounce=(Handler)receiverHandler.get(null);
  Intent headset=new Intent(BluetoothHeadset.ACTION_CONNECTION_STATE_CHANGED)
          .putExtra(BluetoothDevice.EXTRA_DEVICE,(Object)new BluetoothDevice(TARGET));
  receiver.onReceive(ctx,headset.putExtra(BluetoothProfile.EXTRA_STATE,BluetoothProfile.STATE_DISCONNECTED));
  debounce.flushDelayed();
  receiver.onReceive(ctx,headset.putExtra(BluetoothProfile.EXTRA_STATE,BluetoothProfile.STATE_CONNECTED));
  expect(ctx.startedForegroundServices.size()==1,"profile-only disconnect preserves suppression with the service stopped");
  Intent leConnect=new Intent(BluetoothDevice.ACTION_ACL_CONNECTED)
          .putExtra(BluetoothDevice.EXTRA_DEVICE,(Object)new BluetoothDevice(TARGET))
          .putExtra(BluetoothDevice.EXTRA_TRANSPORT,BluetoothDevice.TRANSPORT_LE);
  receiver.onReceive(ctx,leConnect);
  Intent aclDisconnect=new Intent(BluetoothDevice.ACTION_ACL_DISCONNECTED)
          .putExtra(BluetoothDevice.EXTRA_DEVICE,(Object)new BluetoothDevice(TARGET));
  receiver.onReceive(ctx,aclDisconnect.putExtra(BluetoothDevice.EXTRA_TRANSPORT,BluetoothDevice.TRANSPORT_BREDR));
  debounce.flushDelayed();
  expect(ctx.startedForegroundServices.size()==1,"classic disconnect preserves suppression while LE remains");
  receiver.onReceive(ctx,aclDisconnect.putExtra(BluetoothDevice.EXTRA_TRANSPORT,BluetoothDevice.TRANSPORT_LE));
  debounce.flushDelayed();
  receiver.onReceive(ctx,connectIntent);
  expect(ctx.startedForegroundServices.size()==2,"full Bluetooth disconnect clears suppression for the next connection");

  HandoffService failed=service(manager);
  failed.onCreate();
  failed.onStartCommand(ctx.startedForegroundServices.get(1),0,1);
  AapProbe incompatible=AapProbe.created.get(AapProbe.created.size()-1);
  incompatible.listener.failure(AapProbe.Failure.COMPATIBILITY_REQUIRED);
  incompatible.listener.ended();
  ConnectionPolicy.Snapshot state=HandoffService.capabilities(TARGET);
  expect(state.phase==ConnectionPolicy.Phase.FAILED && state.compatibilityRequired,
   "automatic compatibility failure offers explicit bridge preparation without preparing one");
  receiver.onReceive(ctx,aclDisconnect.putExtra(BluetoothDevice.EXTRA_TRANSPORT,BluetoothDevice.TRANSPORT_BREDR));
  debounce.flushDelayed();
  expect(failed.stopRequested,"full disconnect stops a target-matched auto-started service");
  failed.onDestroy();
 }
 static void remoteAudioSourceReleasesStaleA2dp()throws Exception{
  HandoffFixture f=new HandoffFixture();
  MediaController player=new MediaController(PlaybackState.STATE_PLAYING);
  f.manager.active.add(player);
  f.manager.lastListener.onActiveSessionsChanged(f.manager.active);
  f.audioSource(f.probe,3);
  expect(f.disconnects==0,"active local playback must not release A2DP on remote AUDIO_SOURCE");

  playback(player,PlaybackState.STATE_PAUSED);
  f.audioSource(f.probe,3);
  expect(f.disconnects==0,"idle remote source does not release A2DP immediately");
  f.handler.advanceBy(1499);
  expect(f.disconnects==0,"A2DP remains connected after 1499 ms");
  f.handler.advanceBy(1);
  expect(f.disconnects==1,"idle remote source releases stale A2DP at 1500 ms");
  f.service.onDestroy();
 }
 static class HandoffFixture implements BluetoothProfile {
  final MediaSessionManager manager=new MediaSessionManager();
  final HandoffService service;
  final AapProbe probe;
  final Handler handler;
  final Intent start=new Intent().putExtra("address",TARGET).putExtra("local_mac",SELF).putExtra("peer_address",PEER)
   .putExtra(HandoffService.EXTRA_SESSION_MODE,"AUTO_HANDOFF");
  final BluetoothAdapter adapter;
  final SamsungAudioMonitor.Listener listener;
  int state=STATE_CONNECTED,connects,disconnects;
  boolean disconnectResult=true;
  RuntimeException disconnectError=null;
  HandoffFixture()throws Exception{this(PEER);}
  HandoffFixture(String peer)throws Exception{
   start.putExtra("peer_address",peer);
   if(CompanionLink.optIn)state=STATE_DISCONNECTED;
   service=service(manager);
   service.onCreate();
   adapter=((BluetoothManager)service.getSystemService(BluetoothManager.class)).adapter;
   adapter.lastA2dpListener.onServiceConnected(A2DP,this);
   service.onStartCommand(start,0,1);
   probe=AapProbe.created.get(0);
   if(!CompanionLink.optIn)probe.listener.ready();
   handler=(Handler)get(service,"handler");
   listener=(SamsungAudioMonitor.Listener)get(service,"audioMonitorListener");
  }
  @Override public int getConnectionState(BluetoothDevice d){return state;}
  public boolean connect(BluetoothDevice d){connects++;return true;}
  public boolean disconnect(BluetoothDevice d){
   disconnects++;
   if(disconnectError!=null) throw disconnectError;
   return disconnectResult;
  }
  void a2dpStateChanged(int newState){
   state=newState;
   listener.onA2dpStateChanged(TARGET,state);
  }
  void audioSource(AapProbe session,int addressSuffix){
   audioSource(session,addressSuffix,2);
  }
  void audioSource(AapProbe session,int addressSuffix,int type){
   session.listener.packet(new byte[]{4,0,4,0,0x0e,0,(byte)addressSuffix,
    (byte)0xEE,(byte)0xDD,(byte)0xCC,(byte)0xBB,(byte)0xAA,(byte)type});
  }
  MediaController autoTake()throws Exception{
   enableTargetOutputRoute(service);
   audioSource(probe,3);
   audioSource(probe,2);
   probe.packets.clear();
   MediaController player=new MediaController(PlaybackState.STATE_PLAYING);
   manager.active.add(player);
   manager.lastListener.onActiveSessionsChanged(manager.active);
   expectClaimAt(0);
   return player;
  }
  long claims(){
   return probe.packets.stream().filter(p->Arrays.equals(p,RoutingPackets.ownership(true))).count();
  }
  void expectClaimAt(int index){
   byte[][] expected={
    RoutingPackets.ownership(true), RoutingPackets.mediaInformation(SELF,PEER,true),
    RoutingPackets.showNearbyUi(PEER,"hijackv2"), RoutingPackets.hijack(PEER)
   };
   expect(probe.packets.size()>=index+expected.length,"automatic claim sends four packets");
   for(int i=0;i<expected.length;i++){
    expect(Arrays.equals(probe.packets.get(index+i),expected[i]),"automatic claim packet order at "+i);
   }
  }
 }
 static void takeoverGraceReclaimsOnce()throws Exception{
  HandoffFixture f=new HandoffFixture();
  MediaController player=f.autoTake();
  f.handler.advanceBy(3500);
  f.probe.listener.packet(RoutingPackets.ownership(false));
  expect(Boolean.FALSE.equals(get(f.service,"owns")) && player.paused==0 && f.disconnects==0,
   "ownership loss at 3500 ms is recorded without pausing or disconnecting A2DP");
  f.handler.advanceBy(1499);
  expect(f.claims()==1,"the first claim keeps its original 5000 ms deadline");
  f.handler.advanceBy(1);
  expect(f.claims()==2 && player.paused==0 && f.disconnects==0,"active playback reclaims once at 5000 ms");
  f.expectClaimAt(4);
  f.probe.listener.packet(RoutingPackets.ownership(false));
  expect(player.paused==1 && f.disconnects==1,"a loss after the reclaim immediately yields");
  f.handler.advanceBy(5000);
  expect(f.claims()==2,"yield never creates a third claim");
  f.service.onDestroy();
 }
 static void takeoverGraceDefersRemoteSource()throws Exception{
  HandoffFixture f=new HandoffFixture();
  MediaController player=f.autoTake();
  f.handler.advanceBy(3500);
  f.audioSource(f.probe,3);
  expect(player.paused==0 && f.disconnects==0 && f.claims()==1,
   "switch to the peer source during grace defers release");
  f.state=BluetoothProfile.STATE_DISCONNECTED;
  f.handler.advanceBy(1500);
  expect(f.claims()==2 && f.connects==1 && player.paused==0,
   "source loss triggers a single reclaim and reconnects A2DP when needed");
  f.expectClaimAt(4);
  f.service.onDestroy();
 }
 static void takeoverGraceHonorsManualReverse()throws Exception{
  HandoffFixture f=new HandoffFixture();
  MediaController player=f.autoTake();
  f.handler.advanceBy(3500);
  f.probe.listener.packet(RoutingPackets.ownership(false));
  byte[] reverse=RoutingPackets.showNearbyUi(PEER,"ReverseBannerTapped");
  reverse[4]=0x11;
  f.probe.listener.packet(reverse);
  expect(player.paused==1 && f.disconnects==1,"explicit peer reverse yields immediately during grace");
  expect(f.probe.packets.stream().anyMatch(p->Arrays.equals(p,RoutingPackets.ownership(false))),
   "explicit peer reverse receives an ownership acknowledgement");
  f.handler.advanceBy(1500);
  expect(f.claims()==1,"explicit reverse cancels the grace timer");
  f.service.onDestroy();
 }
 static void takeoverGraceExpiresAfterIdleSource()throws Exception{
  for(boolean playing:new boolean[]{true,false}){
   AapProbe.created.clear();
   HandoffFixture f=new HandoffFixture();
   MediaController player=f.autoTake();
   f.probe.listener.packet(RoutingPackets.ownership(true));
   f.handler.advanceBy(3500);
   f.audioSource(f.probe,3);
   f.audioSource(f.probe,3,0);
   expect(Boolean.TRUE.equals(get(f.service,"owns")) && Boolean.TRUE.equals(get(f.service,"ownershipLostDuringGrace")),
    "idle source leaves the pre-loss ownership report and deferred loss intact");
   if(!playing) playback(player,PlaybackState.STATE_PAUSED);
   f.handler.advanceBy(1499);
   expect(f.claims()==1 && player.paused==0 && f.disconnects==0,"no reclaim or release before 5000 ms");
   f.handler.advanceBy(1);
   if(playing){
    expect(f.claims()==2 && player.paused==0 && f.disconnects==0,"active playback reclaims at 5000 ms");
    f.expectClaimAt(4);
    f.handler.advanceBy(5000);
    expect(f.claims()==2 && f.disconnects==0,"reclaim does not start another retry");
   }else{
    expect(f.claims()==1 && player.paused==0 && f.disconnects==1,"stopped playback releases A2DP at 5000 ms");
   }
   f.service.onDestroy();
  }
 }
 static void takeoverGraceReleasesStoppedPlayback()throws Exception{
  HandoffFixture f=new HandoffFixture();
  MediaController player=f.autoTake();
  f.handler.advanceBy(3500);
  f.probe.listener.packet(RoutingPackets.ownership(false));
  playback(player,PlaybackState.STATE_PAUSED);
  f.audioSource(f.probe,3);
  f.audioSource(f.probe,3);
  f.handler.advanceBy(1499);
  expect(player.paused==0 && f.disconnects==0 && f.claims()==1,"stopped playback still waits until grace expires");
  f.handler.advanceBy(1);
  expect(player.paused==0 && f.disconnects==1 && f.claims()==1,"grace expiry releases idle A2DP without reclaiming");
  f.service.onDestroy();
 }
 static void takeoverGraceKeepsRecoveredAudio()throws Exception{
  for(int state:new int[]{PlaybackState.STATE_PAUSED,PlaybackState.STATE_PLAYING}){
   expectGraceKeepsRecoveredAudio(state,false);
   expectGraceKeepsRecoveredAudio(state,true);
  }
 }
 static void expectGraceKeepsRecoveredAudio(int state,boolean ownershipRecovery)throws Exception{
  AapProbe.created.clear();
  HandoffFixture f=new HandoffFixture();
  MediaController player=f.autoTake();
  f.handler.advanceBy(3500);
  f.probe.listener.packet(RoutingPackets.ownership(false));
  f.probe.listener.packet(RoutingPackets.ownership(true));
  expect(Boolean.FALSE.equals(get(f.service,"ownershipLostDuringGrace")),
   "ownership recovery clears the deferred loss while the source is local");
  f.audioSource(f.probe,3);
  f.probe.listener.packet(RoutingPackets.ownership(true));
  expect(Boolean.TRUE.equals(get(f.service,"ownershipLostDuringGrace")),
   "ownership alone does not clear the deferred loss while the peer is active");
  if(ownershipRecovery){
   f.audioSource(f.probe,3,0);
   expect(Boolean.TRUE.equals(get(f.service,"ownershipLostDuringGrace")),"idle source alone leaves the deferred loss intact");
   f.probe.listener.packet(RoutingPackets.ownership(true));
  }else{
   f.audioSource(f.probe,2);
  }
  expect(Boolean.FALSE.equals(get(f.service,"ownershipLostDuringGrace")),
   "a fresh ownership report after idle or a local source report clears the deferred loss");
  if(state==PlaybackState.STATE_PAUSED) playback(player,state);
  f.handler.advanceBy(1500);
  expect(f.claims()==1 && player.paused==0 && f.disconnects==0,
   "grace expiry leaves recovered A2DP alone whether playback pauses or continues");
  f.service.onDestroy();
 }
 static void takeoverRetryYieldsToRepeatedPeerSource()throws Exception{
  HandoffFixture f=new HandoffFixture();
  MediaController player=f.autoTake();
  f.handler.advanceBy(3500);
  f.audioSource(f.probe,3);
  f.handler.advanceBy(1500);
  expect(f.claims()==2 && player.paused==0 && f.disconnects==0,"grace expiry reclaims once");
  f.audioSource(f.probe,3);
  expect(player.paused==1 && f.disconnects==1,"repeated peer source after reclaim immediately yields");
  expect(Boolean.FALSE.equals(get(f.service,"takeoverRetryUsed")),"yield clears the retry state");
  f.service.onDestroy();
 }
 static void takeoverRetryClearsOnLocalSource()throws Exception{
  HandoffFixture f=new HandoffFixture();
  MediaController player=f.autoTake();
  f.handler.advanceBy(3500);
  f.audioSource(f.probe,3);
  f.handler.advanceBy(1500);
  expect(f.claims()==2 && Boolean.TRUE.equals(get(f.service,"takeoverRetryUsed")),"reclaim awaits a source report");
  f.audioSource(f.probe,2);
  expect(Boolean.FALSE.equals(get(f.service,"takeoverRetryUsed")) && player.paused==0 && f.disconnects==0,
   "local source confirms recovery and clears the retry state");
  f.audioSource(f.probe,3);
  expect(f.claims()==2 && player.paused==1 && f.disconnects==1,"a later local-to-peer takeover still yields");
  f.service.onDestroy();
 }
 static void yieldedConnectedKeepsPendingTake()throws Exception{
  HandoffFixture f=new HandoffFixture();
  enableTargetOutputRoute(f.service);
  f.probe.listener.packet(RoutingPackets.ownership(false));
  expect(f.disconnects==1,"ownership loss starts yielding while A2DP is still connected");
  MediaController player=new MediaController(PlaybackState.STATE_PLAYING);
  f.manager.active.add(player);
  f.manager.lastListener.onActiveSessionsChanged(f.manager.active);
  f.audioSource(f.probe,3);
  RoutingPolicy policy=(RoutingPolicy)get(f.service,"policy");
  expect(policy.isPending() && f.probe.packets.stream().noneMatch(p->Arrays.equals(p,RoutingPackets.hijack(PEER))),
   "yielded CONNECTED retains pending TAKE even with the target route and peer confirmed");
  f.a2dpStateChanged(BluetoothProfile.STATE_DISCONNECTED);
  expect(!policy.isPending() && f.connects==1
      && f.probe.packets.stream().anyMatch(p->Arrays.equals(p,RoutingPackets.hijack(PEER))),
   "DISCONNECTED completes the pending TAKE");
  f.service.onDestroy();
 }
 static void bridgeReplacementCancelsRemoteRelease()throws Exception{
  HandoffFixture f=new HandoffFixture();
  f.audioSource(f.probe,3);
  RootEnvironment.Prepared prepared=new RootEnvironment.Prepared();
  prepared.bridgeOwned=true;prepared.targetAddress=TARGET;prepared.local=SELF;prepared.adapterId="sm-x810";
  RootEnvironment.nextBridgeUsable=true;RootEnvironment.nextAcceptBridge=true;
  expect(HandoffService.adoptPreparedBridge(prepared),"bridge adoption succeeds");
  f.service.onStartCommand(f.start.putExtra("native_backend_ready",true),0,2);
  expect(f.probe.stopped==1 && AapProbe.created.size()==2,"bridge replaces the direct control session");
  AapProbe bridge=AapProbe.created.get(1);
  bridge.listener.ready();
  f.handler.advanceBy(1500);
  expect(f.disconnects==0,"a replaced session cannot release A2DP on an old source report");
  expect(get(f.service,"sourceMac")==null && (int)get(f.service,"sourceType")==0
      && get(f.service,"lastActiveSourceMac")==null,"bridge starts with no previous source state");
  f.audioSource(bridge,3);
  f.handler.advanceBy(1500);
  expect(f.disconnects==1,"fresh source report on the bridge can release A2DP");
  f.service.onDestroy();
 }
 static byte[] hosts(int... suffixes){
  byte[] list=Arrays.copyOf(new byte[]{4,0,4,0,0x2e,0,0,0,(byte)suffixes.length},9+8*suffixes.length);
  int at=9;
  for(int suffix:suffixes){
   byte[] mac={(byte)0xaa,(byte)0xbb,(byte)0xcc,(byte)0xdd,(byte)0xee,(byte)suffix};
   System.arraycopy(mac,0,list,at,6);
   at+=8;
  }
  return list;
 }
 static void peerSwitch()throws Exception{
  HandoffFixture f=new HandoffFixture("");
  AapProbe probe=f.probe;
  String other="AA:BB:CC:DD:EE:04";
  probe.listener.packet(hosts(2,3,4));
  expect("".equals(get(f.service,"peerMac")),"ambiguous hosts need an active source");
  f.audioSource(probe,3);
  expect(PEER.equals(get(f.service,"peerMac")),"active phone resolves ambiguity");
  probe.listener.packet(hosts(4,3,2));
  probe.listener.packet(Arrays.copyOf(hosts(4,2),17));
  expect(PEER.equals(get(f.service,"peerMac")),"reordering and truncated lists preserve selection");
  probe.packets.clear();
  probe.holdWrites=true;
  expect(HandoffService.manualHandoff(TARGET),"queue phone handoff");
  probe.listener.packet(hosts(2,4));
  probe.flush();
  expect(probe.packets.stream().noneMatch(p->Arrays.equals(p,RoutingPackets.hijack(PEER,"ManualRoute"))),
   "old queued requests must not reach the phone");
  expect(probe.packets.stream().anyMatch(p->Arrays.equals(p,RoutingPackets.announce(SELF,other))),
   "announce to the replacement host");
  probe.holdWrites=false;
  f.audioSource(probe,3);
  expect(other.equals(get(f.service,"peerMac")),"ignore stale phone source");
  probe.listener.packet(hosts(2,4,3));
  f.audioSource(probe,3);
  expect(HandoffService.manualHandoff(TARGET),"manual handoff follows the active source");
  expect(probe.packets.stream().anyMatch(p->Arrays.equals(p,RoutingPackets.hijack(PEER,"ManualRoute"))),
   "phone becomes the target again");
  probe.listener.packet(hosts(2));
  expect("".equals(get(f.service,"peerMac")),"forget departed hosts");
  f.service.onDestroy();
 }
 static void unrelatedSourcePreservesLocalTakeover()throws Exception{
  HandoffFixture f=new HandoffFixture();
  MediaController player=new MediaController(PlaybackState.STATE_PLAYING);
  f.manager.active.add(player);
  f.manager.lastListener.onActiveSessionsChanged(f.manager.active);
  f.probe.listener.packet(hosts(2,4));
  expect(PEER.equals(get(f.service,"peerMac")),"an explicit peer stays selected while absent");
  f.probe.listener.packet(hosts(2,3,4));
  f.audioSource(f.probe,2);
  f.audioSource(f.probe,4);
  expect(SELF.equals(get(f.service,"lastActiveSourceMac")) && f.disconnects==0,
   "a third device does not replace the last accepted local source");
  f.audioSource(f.probe,3);
  expect(player.paused==1 && f.disconnects==1,"the accepted peer still takes over immediately");
  f.service.onDestroy();
 }
 static void remoteReleaseWaitsForConnected()throws Exception{
  HandoffFixture f=new HandoffFixture();
  f.a2dpStateChanged(BluetoothProfile.STATE_CONNECTING);
  f.audioSource(f.probe,3);
  f.handler.advanceBy(1500);
  expect(f.disconnects==0,"idle release waits while A2DP is connecting");
  f.audioSource(f.probe,3);
  f.a2dpStateChanged(BluetoothProfile.STATE_CONNECTED);
  expect(f.disconnects==1,"CONNECTED immediately runs the already due idle release");
  f.service.onDestroy();
 }
 static void remoteReleaseRequiresKnownIdle()throws Exception{
  HandoffFixture f=new HandoffFixture();
  NotificationManager nm=f.service.getSystemService(NotificationManager.class);
  PlaybackListener listener=new PlaybackListener();
  nm.notificationAccessGranted=false;
  listener.onListenerDisconnected();
  f.audioSource(f.probe,3);
  nm.notificationAccessGranted=true;
  listener.onListenerConnected();
  f.handler.advanceBy(1500);
  expect(f.disconnects==0,"a report while access is revoked cannot schedule an idle release");

  f.audioSource(f.probe,3);
  nm.notificationAccessGranted=false;
  f.handler.advanceBy(1500);
  expect(f.disconnects==0,"idle release rechecks access before execution even before the watch is notified");
  listener.onListenerDisconnected();
  nm.notificationAccessGranted=true;
  listener.onListenerConnected();

  f.a2dpStateChanged(BluetoothProfile.STATE_CONNECTING);
  f.audioSource(f.probe,3);
  f.handler.advanceBy(1500);
  nm.notificationAccessGranted=false;
  listener.onListenerDisconnected();
  nm.notificationAccessGranted=true;
  listener.onListenerConnected();
  f.a2dpStateChanged(BluetoothProfile.STATE_CONNECTED);
  expect(f.disconnects==0,"watch access loss cancels a due release even if access returns before CONNECTED");
  f.service.onDestroy();
 }
 static void notificationRouting()throws Exception{
  HandoffFixture f=new HandoffFixture();
  NotificationManager nm=f.service.getSystemService(NotificationManager.class);
  NotificationActionReceiver receiver=new NotificationActionReceiver();
  android.widget.RemoteViews view=nm.lastNotification.big;
  expect(view!=null && !view.checked,"ready notification has an unchecked switch");
  long before=f.claims();
  receiver.onReceive(f.service,view.manual.intent);
  expect(f.claims()==before+1 && !HandoffService.keepLocalEnabled(f.service,TARGET),"one shot does not pin");
  String checked=android.widget.RemoteViews.EXTRA_CHECKED;
  Intent toggle=view.toggle.intent;
  receiver.onReceive(f.service,toggle.putExtra(checked,true));
  expect(nm.lastNotification.big.checked && HandoffService.keepLocalEnabled(f.service,TARGET),"pin persisted and reflected");
  receiver.onReceive(f.service,new Intent(HandoffService.ACTION_KEEP_LOCAL).putExtra("address",PEER).putExtra(checked,true));
  expect(!HandoffService.keepLocalEnabled(f.service,PEER),"stale headset ignored");
  receiver.onReceive(f.service,nm.lastNotification.big.toggle.intent.putExtra(checked,false));
  expect(!nm.lastNotification.big.checked && !HandoffService.keepLocalEnabled(f.service,TARGET),"switch off");
  HandoffService.setKeepLocal(f.service,TARGET,true);
  expect(nm.lastNotification.big.checked,"app changes refresh notification");
  f.service.onStartCommand(f.start.putExtra(HandoffService.EXTRA_SESSION_MODE,"CONTROL_ONLY"),0,2);
  expect(nm.lastNotification.big==null,"control-only hides routing controls");
  receiver.onReceive(f.service,toggle.putExtra(checked,false));
  expect(HandoffService.keepLocalEnabled(f.service,TARGET),"stale toggle ignored after downgrade");
  f.service.onDestroy();
 }
 static void keepLocalPending()throws Exception{
  HandoffFixture f=new HandoffFixture();
  enableTargetOutputRoute(f.service);
  HandoffService.setKeepLocal(f.service,TARGET,true);
  f.manager.active.add(new MediaController(PlaybackState.STATE_PLAYING));
  f.manager.lastListener.onActiveSessionsChanged(f.manager.active);
  long before=f.claims();
  f.audioSource(f.probe,3);
  expect(f.claims()==before+1,"peer discovery starts pending play without immediate double claim");
  f.audioSource(f.probe,3);
  f.audioSource(f.probe,3);
  expect(f.claims()==before+2,"later peer report spends only one retry");
  f.service.onDestroy();
 }
 static void keepLocalSpeaker()throws Exception{
  HandoffFixture f=new HandoffFixture();
  f.autoTake();
  HandoffService.setKeepLocal(f.service,TARGET,true);
  AudioManager audio=(AudioManager)get(f.service,"audio");
  audio.attributesDevices=Collections.singletonList(new AudioDeviceInfo(AudioDeviceInfo.TYPE_BUILTIN_SPEAKER,"","Speaker"));
  long before=f.claims();
  f.probe.listener.packet(RoutingPackets.ownership(false));
  expect(f.claims()==before,"speaker route blocks automatic reclaim");
  enableTargetOutputRoute(f.service);
  f.probe.listener.packet(RoutingPackets.ownership(false));
  expect(f.claims()==before+1,"skipping speaker must not spend retry");
  f.service.onDestroy();
 }
 static void keepLocalIdle()throws Exception{
  HandoffFixture f=new HandoffFixture();
  f.audioSource(f.probe,3);
  f.probe.packets.clear();
  HandoffService.setKeepLocal(f.service,TARGET,true);
  expect(f.claims()==1,"idle pin still requests ownership");
  expect(f.probe.packets.stream().noneMatch(p->Arrays.equals(p,RoutingPackets.mediaInformation(SELF,PEER,true))),"idle pin must not report playing");
  expect(f.probe.packets.stream().anyMatch(p->Arrays.equals(p,RoutingPackets.mediaInformation(SELF,PEER,false))),"report idle");
  f.service.onDestroy();
 }
 static void keepLocalPeerFirst()throws Exception{
  HandoffFixture f=new HandoffFixture();
  enableTargetOutputRoute(f.service);
  f.manager.active.add(new MediaController(PlaybackState.STATE_PLAYING));
  f.manager.lastListener.onActiveSessionsChanged(f.manager.active);
  HandoffService.setKeepLocal(f.service,TARGET,true);
  long before=f.claims();
  f.audioSource(f.probe,3);
  f.audioSource(f.probe,3);
  expect(f.claims()==before+1,"first peer source without local history triggers exactly one retry");
  expect(f.probe.packets.stream().anyMatch(p->Arrays.equals(p,RoutingPackets.hijack(PEER))),"new peer receives retry");
  f.service.onDestroy();
 }
 static void keepLocalQueue()throws Exception{
  HandoffFixture f=new HandoffFixture();
  f.autoTake();
  f.probe.packets.clear();
  f.probe.holdWrites=true;
  HandoffService.setKeepLocal(f.service,TARGET,true);
  f.probe.listener.packet(RoutingPackets.ownership(false));
  expect(!f.probe.queued.isEmpty(),"pin writes queued");
  HandoffService.setKeepLocal(f.service,TARGET,false);
  f.probe.flush();
  expect(f.probe.packets.isEmpty(),"disable invalidates pin and retry packets");
  HandoffService.setKeepLocal(f.service,TARGET,true);
  HandoffService.manualHandoff(TARGET);
  HandoffService.setKeepLocal(f.service,TARGET,false);
  HandoffService.setKeepLocal(f.service,TARGET,true);
  f.probe.flush();
  expect(f.claims()==2,"explicit manual and newest pin survive fast toggle");
  f.service.onDestroy();
 }
 static void keepLocal()throws Exception{
  HandoffFixture f=new HandoffFixture();
  MediaController player=f.autoTake();
  HandoffService.setKeepLocal(f.service,TARGET,true);
  expect(HandoffService.keepLocalEnabled(f.service,TARGET) && !HandoffService.keepLocalEnabled(f.service,PEER),"per headset");
  expect(HandoffService.sessionStatus(TARGET).handoffDescription.contains("保持在本机"),"pinned status");
  long before=f.claims();
  for(int i=0;i<4;i++){
   f.probe.listener.packet(RoutingPackets.ownership(false));
   f.audioSource(f.probe,3);
   f.handler.advanceBy(6000);
  }
  expect(player.paused==0 && f.disconnects==0 && f.claims()==before+1,"keep local blocks pause and yields with one reclaim");
  HandoffService.setKeepLocal(f.service,TARGET,false);
  f.probe.listener.packet(RoutingPackets.ownership(false));
  expect(player.paused==1 && f.disconnects==1,"normal yield resumes");
  HandoffService.setKeepLocal(f.service,TARGET,true);
  expect(!((AudioLinkPolicy)get(f.service,"audioLink")).isYielded(),"enable clears yielded suppression");
  f.service.onDestroy();
 }
 static void remoteAudioSourceYieldsActivePlayback()throws Exception{
  AapProbe.failStart=false;AapProbe.created.clear();
  MediaSessionManager manager=new MediaSessionManager();
  HandoffService s=service(manager);
  s.onCreate();
  final int[] state={BluetoothProfile.STATE_CONNECTED};
  final int[] connects={0},disconnects={0};
  final int[] hfpDisconnects={0},hfpConnects={0};
  final int[] hfpState={BluetoothProfile.STATE_CONNECTED};
  BluetoothProfile a2dp=new BluetoothProfile(){
   @Override public int getConnectionState(BluetoothDevice d){return state[0];}
   public boolean connect(BluetoothDevice d){connects[0]++;return true;}
   public boolean disconnect(BluetoothDevice d){disconnects[0]++;return true;}
  };
  BluetoothManager btManager=s.getSystemService(BluetoothManager.class);
  btManager.adapter.lastA2dpListener.onServiceConnected(BluetoothProfile.A2DP,a2dp);
  BluetoothProfile headset=new BluetoothProfile(){
   @Override public int getConnectionState(BluetoothDevice d){return hfpState[0];}
   public boolean connect(BluetoothDevice d){hfpConnects[0]++;return true;}
   public boolean disconnect(BluetoothDevice d){hfpDisconnects[0]++;return true;}
  };
  btManager.adapter.lastHeadsetListener.onServiceConnected(BluetoothProfile.HEADSET,headset);
  MediaController player=new MediaController(PlaybackState.STATE_PLAYING);
  manager.active.add(player);
  s.onStartCommand(new Intent().putExtra("address",TARGET).putExtra("local_mac",SELF).putExtra("peer_address",PEER)
   .putExtra(HandoffService.EXTRA_SESSION_MODE,"AUTO_HANDOFF"),0,1);
  AapProbe probe=AapProbe.created.get(0);
  probe.listener.ready();
  HandoffService.manualHandoff(TARGET);
  byte[] audioSource=new byte[]{4,0,4,0,0x0e,0,0x02,(byte)0xEE,(byte)0xDD,(byte)0xCC,(byte)0xBB,(byte)0xAA,2};
  byte[] unrelatedSource=audioSource.clone();
  unrelatedSource[6]=0x04;
  probe.listener.packet(unrelatedSource);
  expect(((Set<String>)get(s,"peers")).isEmpty(),"a source other than the configured peer cannot receive handoff packets");
  probe.listener.packet(audioSource.clone());
  byte[] idleSource=audioSource.clone();
  idleSource[12]=0;
  probe.listener.packet(idleSource);
  expect(player.paused==0,"a transient idle source is not a remote takeover");
  SystemClock.now+=10_000;
  audioSource[6]=0x03;
  probe.listener.packet(audioSource);
  expect(player.paused==1 && disconnects[0]==1,"a source switch to the peer yields immediately");
  expect(hfpDisconnects[0]==0 && probe.stopped==0,"media yield leaves HFP and the ControlSession alone");
  playback(player,PlaybackState.STATE_PAUSED);
  playback(player,PlaybackState.STATE_PLAYING);
  expect(player.paused==2 && connects[0]==0,"a player bounce inside the yield cooldown is paused again and cannot reclaim");
  player.callbacks.iterator().next().onPlaybackStateChanged(new PlaybackState(PlaybackState.STATE_PLAYING));
  ((Handler)get(s,"handler")).flushDelayed();
  expect(player.paused==2 && disconnects[0]==1,
   "a confirmed source switch to the peer pauses the still-playing tablet and releases A2DP");

  probe.packets.clear();
  state[0]=BluetoothProfile.STATE_DISCONNECTED;
  SamsungAudioMonitor.Listener listener=(SamsungAudioMonitor.Listener)get(s,"audioMonitorListener");
  listener.onA2dpStateChanged(TARGET,state[0]);
  player.callbacks.iterator().next().onPlaybackStateChanged(new PlaybackState(PlaybackState.STATE_PLAYING));
  expect(connects[0]==0,"A2DP teardown after yielding must not reconnect automatically");
  for(byte[] packet:probe.packets) expect(!Arrays.equals(packet,RoutingPackets.ownership(true)),
   "a continuing livestream does not send another ownership claim");

  state[0]=BluetoothProfile.STATE_CONNECTING;
  listener.onA2dpStateChanged(TARGET,state[0]);
  expect(disconnects[0]==1,"passive CONNECTING while yielded is not aborted in flight to avoid 1->0 toast");
  state[0]=BluetoothProfile.STATE_CONNECTED;
  listener.onA2dpStateChanged(TARGET,state[0]);
  expect(disconnects[0]==2,"a late A2DP CONNECTED reconnect is torn down cleanly");
  state[0]=BluetoothProfile.STATE_DISCONNECTED;
  listener.onA2dpStateChanged(TARGET,state[0]);

  probe.listener.packet(idleSource);
  byte[] peerPlaying=RoutingPackets.mediaInformation(PEER,PEER,true);
  peerPlaying[4]=0x11;
  probe.listener.packet(peerPlaying);
  byte[] routeChatter=RoutingPackets.mediaInformation(PEER,PEER,false);
  routeChatter[4]=0x11;
  probe.listener.packet(routeChatter);
  state[0]=BluetoothProfile.STATE_CONNECTING;
  listener.onA2dpStateChanged(TARGET,state[0]);
  expect(disconnects[0]==2,"passive CONNECTING while peer media active does not abort in flight");
  state[0]=BluetoothProfile.STATE_CONNECTED;
  listener.onA2dpStateChanged(TARGET,state[0]);
  expect(disconnects[0]==3,"peer media remains protected when passive A2DP reaches CONNECTED");
  state[0]=BluetoothProfile.STATE_DISCONNECTED;
  listener.onA2dpStateChanged(TARGET,state[0]);
  SystemClock.now+=3_000;
  probe.listener.packet(RoutingPackets.ownership(true));
  probe.listener.packet(RoutingPackets.ownership(false));
  expect(player.paused==2 && Boolean.FALSE.equals(get(s,"owns")),
   "ownership reports while yielded neither restore ownership nor re-pause media");
  SystemClock.now+=1_000;
  playback(player,PlaybackState.STATE_PAUSED);
  playback(player,PlaybackState.STATE_PLAYING);
  expect(connects[0]==1 && probe.packets.stream().anyMatch(p->Arrays.equals(p,RoutingPackets.hijack(PEER))),
   "fresh playback after the original cooldown takes via Hijackv2");
  ((Handler)get(s,"handler")).advanceBy(5000);
  AudioManager audio=(AudioManager)get(s,"audio");
  hfpState[0]=BluetoothProfile.STATE_DISCONNECTED;
  audio.mode=AudioManager.MODE_IN_CALL;
  listener.onAudioModeChanged(AudioManager.MODE_IN_CALL);
  ((Handler)get(s,"handler")).advanceBy(5000);
  probe.listener.packet(RoutingPackets.ownership(false));
  byte[] manual=RoutingPackets.hijack(PEER,"ManualRoute");
  manual[4]=0x11;
  probe.listener.packet(manual);
  expect(hfpConnects[0]==1 && hfpDisconnects[0]==0 && disconnects[0]==3 && player.paused==2,
   "call recovery still connects HFP and inbound ownership or manual requests cannot interrupt a call");

  audio.mode=AudioManager.MODE_NORMAL;
  state[0]=BluetoothProfile.STATE_CONNECTED;
  probe.listener.packet(RoutingPackets.ownership(false));
  expect(player.paused==3 && disconnects[0]==4,"ownership loss can yield after the call");
  state[0]=BluetoothProfile.STATE_DISCONNECTING;
  MediaController next=new MediaController("next.player",PlaybackState.STATE_PLAYING);
  manager.active.add(next);
  manager.lastListener.onActiveSessionsChanged(manager.active);
  expect(next.paused==0 && connects[0]==2 && ((RoutingPolicy)get(s,"policy")).isPending(),
   "a different player may queue a take during the cooldown and A2DP teardown");
  playback(player,PlaybackState.STATE_PAUSED);
  playback(player,PlaybackState.STATE_PLAYING);
  expect(player.paused==4 && next.paused==0 && ((RoutingPolicy)get(s,"policy")).isPending(),
   "a bounce re-pauses only the yielded player and leaves the other pending take intact");
  state[0]=BluetoothProfile.STATE_DISCONNECTED;
  listener.onA2dpStateChanged(TARGET,state[0]);
  expect(connects[0]==3,"a different player takes immediately once A2DP teardown finishes");

  state[0]=BluetoothProfile.STATE_CONNECTED;
  ((Handler)get(s,"handler")).advanceBy(5000);
  probe.listener.packet(RoutingPackets.ownership(false));
  state[0]=BluetoothProfile.STATE_DISCONNECTING;
  MediaController third=new MediaController("third.player",PlaybackState.STATE_PLAYING);
  manager.active.add(third);
  manager.lastListener.onActiveSessionsChanged(manager.active);
  expect(((RoutingPolicy)get(s,"policy")).isPending(),"new eligible playback waits while A2DP disconnects");
  probe.packets.clear();
  expect(HandoffService.manualHandoff(TARGET) && !((RoutingPolicy)get(s,"policy")).isPending()
      && probe.packets.stream().anyMatch(p->Arrays.equals(p,RoutingPackets.hijack(PEER,"ManualRoute"))),
   "manual handoff bypasses the cooldown, replaces the pending automatic take and uses ManualRoute");
  state[0]=BluetoothProfile.STATE_DISCONNECTED;
  listener.onA2dpStateChanged(TARGET,state[0]);
  expect(connects[0]==4,"manual handoff reconnects when the old link finishes disconnecting");

  audio.attributesDevices=Collections.singletonList(new AudioDeviceInfo(AudioDeviceInfo.TYPE_BLUETOOTH_A2DP,TARGET,"AirPods"));
  state[0]=BluetoothProfile.STATE_CONNECTED;
  probe.packets.clear();
  probe.holdWrites=true;
  playback(next,PlaybackState.STATE_PAUSED);
  playback(next,PlaybackState.STATE_PLAYING);
  // A peer media pause carries category 301, unlike its idle route report.
  byte[] peerPaused=Arrays.copyOf(routeChatter,routeChatter.length+1);
  peerPaused[12]++;
  peerPaused[peerPaused.length-3]=0x31;
  peerPaused[peerPaused.length-2]=0x2d;
  peerPaused[peerPaused.length-1]=1;
  probe.listener.packet(peerPaused);
  probe.listener.packet(routeChatter);
  probe.listener.packet(peerPlaying);
  probe.flush();
  expect(probe.packets.stream().anyMatch(p->Arrays.equals(p,RoutingPackets.ownership(false))),
   "genuine peer pause and replay yields even with category 100 chatter");
  expect(probe.packets.stream().noneMatch(p->Arrays.equals(p,RoutingPackets.ownership(true))
      || Arrays.equals(p,RoutingPackets.mediaInformation(SELF,PEER,true))
      || Arrays.equals(p,RoutingPackets.showNearbyUi(PEER,"hijackv2"))
      || Arrays.equals(p,RoutingPackets.hijack(PEER))),
   "the peer yield invalidates all four queued local claim packets");
  int beforeDowngrade=disconnects[0];
  s.onStartCommand(new Intent().putExtra("address",TARGET).putExtra("local_mac",SELF).putExtra("peer_address",PEER)
   .putExtra(HandoffService.EXTRA_SESSION_MODE,"CONTROL_ONLY"),0,2);
  state[0]=BluetoothProfile.STATE_CONNECTING;
  listener.onA2dpStateChanged(TARGET,state[0]);
  expect(disconnects[0]==beforeDowngrade && probe.stopped==0,
   "mode change clears passive A2DP suppression and preserves the control connection");
  s.onDestroy();
 }
 static void yieldedTruthAndDisconnectFailure()throws Exception{
  // 1) In-flight yield while A2DP is still connected must suppress passive reconnect without claiming audioYielded or NORMAL.
  AapProbe.failStart=false;AapProbe.created.clear();
  HandoffFixture f=new HandoffFixture();
  enableTargetOutputRoute(f.service);
  f.probe.listener.packet(RoutingPackets.ownership(false));
  expect(f.disconnects==1,"initial yield calls A2DP disconnect");
  expect(((AudioLinkPolicy)get(f.service,"audioLink")).isYielded(),"in-flight yield keeps AudioLinkPolicy.YIELDED for passive-reconnect suppression");
  SessionStatus inFlight=HandoffService.sessionStatus(TARGET);
  expect(!inFlight.audioYielded && inFlight.audioYieldPending && inFlight.handoffNotice.isEmpty(),
   "in-flight yield with connected A2DP exposes audioYieldPending and not audioYielded");
  StatusSummary inFlightSummary=HandoffService.evaluateSummary(f.service,TARGET,false);
  expect(inFlightSummary.level==StatusSummary.Level.ATTENTION && inFlightSummary.primaryAction==StatusSummary.PrimaryAction.MANUAL_HANDOFF,
   "in-flight yield with connected A2DP must not report NORMAL");
  f.a2dpStateChanged(BluetoothProfile.STATE_CONNECTING);
  expect(f.disconnects==1,"in-flight YIELDED does not abort passive CONNECTING to avoid 1->0 toast");
  f.a2dpStateChanged(BluetoothProfile.STATE_CONNECTED);
  expect(f.disconnects==2,"in-flight YIELDED suppresses passive CONNECTED reconnects");
  f.a2dpStateChanged(BluetoothProfile.STATE_DISCONNECTED);
  SessionStatus confirmed=HandoffService.sessionStatus(TARGET);
  expect(confirmed.audioYielded && !confirmed.audioYieldPending,"confirmed DISCONNECTED promotes sessionStatus to audioYielded");
  StatusSummary confirmedSummary=HandoffService.evaluateSummary(f.service,TARGET,false);
  expect(confirmedSummary.level==StatusSummary.Level.NORMAL && confirmedSummary.headline.contains("已让出"),
   "confirmed DISCONNECTED promotes StatusSummary to NORMAL");

  // 2) Passive reconnect disconnect() returning false surfaces failure and unblocks finishPendingTake.
  f.disconnectResult=false;
  f.a2dpStateChanged(BluetoothProfile.STATE_CONNECTED);
  expect(f.disconnects==3,"passive reconnect attempts disconnect");
  SessionStatus failedReconnect=HandoffService.sessionStatus(TARGET);
  expect(!failedReconnect.audioYielded && !failedReconnect.audioYieldPending && !failedReconnect.handoffNotice.isEmpty(),
   "failed passive-reconnect disconnect clears yielded flags and sets handoffNotice");
  expect(HandoffService.evaluateSummary(f.service,TARGET,false).level==StatusSummary.Level.ATTENTION,
   "failed passive-reconnect disconnect reports ATTENTION");
  ((Set<String>)get(f.service,"peers")).add(PEER);
  f.probe.packets.clear();
  MediaController recoverPlayer=new MediaController("recover.player",PlaybackState.STATE_PLAYING);
  f.manager.active.add(recoverPlayer);
  f.manager.lastListener.onActiveSessionsChanged(Collections.singletonList(recoverPlayer));
  expect(f.probe.packets.stream().anyMatch(p->Arrays.equals(p,RoutingPackets.ownership(true))),
   "finishPendingTake does not stay stuck waiting for DISCONNECTED after failed passive-reconnect disconnect");
  expect(HandoffService.sessionStatus(TARGET).handoffNotice.isEmpty(),"successful take clears release failure notice");
  f.service.onDestroy();

  // 3) Initial release disconnect() returning false or throwing surfaces failure and unblocks finishPendingTake.
  for(boolean throwError:new boolean[]{false,true}){
   AapProbe.created.clear();
   HandoffFixture f2=new HandoffFixture();
   enableTargetOutputRoute(f2.service);
   ((Set<String>)get(f2.service,"peers")).add(PEER);
   f2.disconnectResult=false;
   if(throwError) f2.disconnectError=new RuntimeException("binder failure");
   f2.probe.listener.packet(RoutingPackets.ownership(false));
   SessionStatus failed=HandoffService.sessionStatus(TARGET);
   expect(!failed.audioYielded && !failed.audioYieldPending && !failed.handoffNotice.isEmpty(),
    "failed disconnect("+(throwError?"exception":"false")+") surfaces handoffNotice and avoids audioYielded");
   StatusSummary failedSummary=HandoffService.evaluateSummary(f2.service,TARGET,false);
   expect(failedSummary.level==StatusSummary.Level.ATTENTION && failedSummary.primaryAction==StatusSummary.PrimaryAction.MANUAL_HANDOFF,
    "failed disconnect surfaces ATTENTION with MANUAL_HANDOFF");
   f2.probe.packets.clear();
   MediaController p=new MediaController("next.player",PlaybackState.STATE_PLAYING);
   f2.manager.active.add(p);
   f2.manager.lastListener.onActiveSessionsChanged(Collections.singletonList(p));
   expect(f2.probe.packets.stream().anyMatch(pkt->Arrays.equals(pkt,RoutingPackets.ownership(true))),
    "finishPendingTake executes without waiting for DISCONNECTED after failed disconnect");
   expect(HandoffService.sessionStatus(TARGET).handoffNotice.isEmpty(),"take after failed disconnect clears handoffNotice");
   f2.service.onDestroy();
  }

  // 3b) Failed disconnect on CONNECTED callback re-evaluates queued pending TAKE.
  AapProbe.created.clear();
  HandoffFixture fPending=new HandoffFixture();
  enableTargetOutputRoute(fPending.service);
  ((Set<String>)get(fPending.service,"peers")).add(PEER);
  fPending.probe.listener.packet(RoutingPackets.ownership(false));
  fPending.probe.packets.clear();
  MediaController pendingPlayer=new MediaController("queued.player",PlaybackState.STATE_PLAYING);
  fPending.manager.active.add(pendingPlayer);
  fPending.manager.lastListener.onActiveSessionsChanged(Collections.singletonList(pendingPlayer));
  expect(((RoutingPolicy)get(fPending.service,"policy")).isPending(),
   "new playback while yield pending queues TAKE");
  fPending.disconnectResult=false;
  fPending.a2dpStateChanged(BluetoothProfile.STATE_CONNECTED);
  expect(fPending.probe.packets.stream().anyMatch(pkt->Arrays.equals(pkt,RoutingPackets.ownership(true))),
   "failed disconnect on CONNECTED callback re-evaluates queued pending TAKE");
  fPending.service.onDestroy();

  // 4) Null a2dpProxy during release() surfaces failure and does not leave finishPendingTake stuck waiting for DISCONNECTED.
  AapProbe.created.clear();
  MediaSessionManager nullProxyMgr=new MediaSessionManager();
  HandoffService nullProxySvc=service(nullProxyMgr);
  nullProxySvc.onCreate();
  nullProxySvc.onStartCommand(new Intent().putExtra("address",TARGET).putExtra("local_mac",SELF).putExtra("peer_address",PEER)
   .putExtra(HandoffService.EXTRA_SESSION_MODE,"AUTO_HANDOFF"),0,1);
  AapProbe nullProxyProbe=AapProbe.created.get(0);
  nullProxyProbe.listener.ready();
  ((Set<String>)get(nullProxySvc,"peers")).add(PEER);
  enableTargetOutputRoute(nullProxySvc);
  nullProxyProbe.listener.packet(RoutingPackets.ownership(false));
  SessionStatus noProxyStatus=HandoffService.sessionStatus(TARGET);
  expect(!noProxyStatus.audioYielded && !noProxyStatus.audioYieldPending && !noProxyStatus.handoffNotice.isEmpty(),
   "null a2dpProxy release surfaces handoffNotice without audioYielded");
  StatusSummary noProxySummary=HandoffService.evaluateSummary(nullProxySvc,TARGET,false);
  expect(noProxySummary.level==StatusSummary.Level.ATTENTION && noProxySummary.primaryAction==StatusSummary.PrimaryAction.MANUAL_HANDOFF,
   "null a2dpProxy release reports ATTENTION with MANUAL_HANDOFF");
  nullProxyProbe.packets.clear();
  MediaController afterNoProxy=new MediaController("after.no.proxy",PlaybackState.STATE_PLAYING);
  nullProxyMgr.active.add(afterNoProxy);
  nullProxyMgr.lastListener.onActiveSessionsChanged(Collections.singletonList(afterNoProxy));
  expect(nullProxyProbe.packets.stream().anyMatch(pkt->Arrays.equals(pkt,RoutingPackets.ownership(true))),
   "finishPendingTake completes cleanly when release saw null a2dpProxy");
  expect(HandoffService.sessionStatus(TARGET).handoffNotice.isEmpty(),"take clears null-proxy release failure notice");
  nullProxySvc.onDestroy();
 }
 static void unknownLocalIdentitySkipsPeerLearning()throws Exception{
  HandoffFixture f=new HandoffFixture();
  f.service.onDestroy();
  AapProbe.failStart=false;AapProbe.created.clear();
  MediaSessionManager manager=new MediaSessionManager();
  HandoffService svc=service(manager);
  svc.onCreate();
  BluetoothAdapter adapter=((BluetoothManager)svc.getSystemService(BluetoothManager.class)).adapter;
  adapter.lastA2dpListener.onServiceConnected(BluetoothProfile.A2DP,f);
  svc.onStartCommand(new Intent().putExtra("address",TARGET)
   .putExtra("local_mac","").putExtra("peer_address","")
   .putExtra(HandoffService.EXTRA_SESSION_MODE,"AUTO_HANDOFF"),0,1);
  AapProbe probe=AapProbe.created.get(0);
  probe.listener.ready();
  Handler handler=(Handler)get(svc,"handler");
  // First active AUDIO_SOURCE when selfMac and peerMac are both unknown (N03).
  f.audioSource(probe,2);
  handler.advanceBy(2000);
  expect(f.disconnects==0,"unknown local identity must not learn peer or disconnect A2DP on AUDIO_SOURCE");
  expect(!HandoffService.sessionStatus(TARGET).audioYielded,"unknown local identity must not yield audio");
  expect("".equals(get(svc,"peerMac")),"unknown local identity leaves peerMac unlearned");
  svc.onDestroy();
 }
 static void earDetectionPauseAndResume()throws Exception{
  HandoffFixture f=new HandoffFixture();
  enableTargetOutputRoute(f.service);
  MediaController player=new MediaController(PlaybackState.STATE_PLAYING);
  f.manager.active.add(player);
  f.manager.lastListener.onActiveSessionsChanged(f.manager.active);
  byte[] inEar={4,0,4,0,6,0,0,0};
  byte[] outEar={4,0,4,0,6,0,1,0};
  // Disabled by default: ear removal must not pause playback.
  f.probe.listener.packet(inEar);
  f.probe.listener.packet(outEar);
  expect(player.paused==0,"ear detection disabled by default must not pause");
  // Enable opt-in toggle and establish in-ear baseline.
  HandoffService.setEarAutoPause(f.service,TARGET,true);
  f.probe.listener.packet(inEar);
  f.probe.listener.packet(outEar);
  expect(player.paused==1,"removing earbud pauses active playback when enabled");
  // Simulate paused playback state, then re-insert within threshold.
  player.setPlaybackState(2);
  for(MediaController.Callback cb:player.callbacks)cb.onPlaybackStateChanged(new PlaybackState(2));
  f.probe.listener.packet(inEar);
  expect(player.played==1,"re-inserting earbud within threshold resumes ear-paused player");
  f.service.onDestroy();
 }
 static void yieldedStandbyAndWakeup()throws Exception{
  AapProbe.failStart=false;AapProbe.created.clear();
  HandoffFixture f=new HandoffFixture();
  enableTargetOutputRoute(f.service);
  f.probe.listener.packet(RoutingPackets.ownership(false));
  f.a2dpStateChanged(BluetoothProfile.STATE_DISCONNECTED);
  int probesBeforeEnd=AapProbe.created.size();
  // Earbuds drop ACL (0x14) after yield: must enter standby without 5s reconnect loop.
  f.probe.listener.ended();
  f.handler.advanceBy(30_000);
  expect(AapProbe.created.size()==probesBeforeEnd,"yielded ACL disconnect enters standby without auto-reconnecting");
  SessionStatus standbyStatus=HandoffService.sessionStatus(TARGET);
  expect(standbyStatus.audioYielded && !standbyStatus.channelReady,"standby keeps audioYielded true");
  StatusSummary standbySummary=HandoffService.evaluateSummary(f.service,TARGET,false);
  expect(standbySummary.level==StatusSummary.Level.NORMAL && standbySummary.headline.contains("已让出"),
   "yielded standby reports NORMAL yielded summary");
  // Auto-started service must not stop itself while waiting in yielded standby.
  Field autoStarted=HandoffService.class.getDeclaredField("autoStartedSession");
  autoStarted.setAccessible(true);
  autoStarted.setBoolean(f.service,true);
  HandoffService.stopAutoStartedSession(TARGET);
  expect(!f.service.stopRequested,"auto-started yielded standby service stays alive for local playback wakeup");
  // Local playback wakes control session and takes back audio once peer is reported.
  MediaController player=new MediaController("wake.player",PlaybackState.STATE_PLAYING);
  f.manager.active.add(player);
  f.manager.lastListener.onActiveSessionsChanged(f.manager.active);
  expect(AapProbe.created.size()==probesBeforeEnd+1,"local playback wakes yielded standby control session");
  AapProbe woken=AapProbe.created.get(AapProbe.created.size()-1);
  woken.listener.ready();
  woken.listener.packet(hosts(2,3));
  expect(f.connects==1 && woken.packets.stream().anyMatch(p->Arrays.equals(p,RoutingPackets.hijack(PEER))),
   "woken session claims ownership and reconnects A2DP once peer is reported");
  // Yield again into standby, then wake via explicit manualHandoff.
  f.a2dpStateChanged(BluetoothProfile.STATE_CONNECTED);
  f.handler.advanceBy(5000);
  player.setPlaybackState(PlaybackState.STATE_PAUSED);
  player.callbacks.iterator().next().onPlaybackStateChanged(new PlaybackState(PlaybackState.STATE_PAUSED));
  woken.listener.packet(RoutingPackets.ownership(false));
  f.a2dpStateChanged(BluetoothProfile.STATE_DISCONNECTED);
  woken.listener.ended();
  int probesBeforeManual=AapProbe.created.size();
  f.handler.advanceBy(15_000);
  expect(AapProbe.created.size()==probesBeforeManual,"second yielded disconnect stays quiet in standby");
  expect(HandoffService.manualHandoff(TARGET),"manualHandoff accepts wakeup request from yielded standby");
  expect(AapProbe.created.size()==probesBeforeManual+1,"manualHandoff wakes control session");
  AapProbe manualWoken=AapProbe.created.get(AapProbe.created.size()-1);
  manualWoken.listener.ready();
  manualWoken.listener.packet(hosts(2,3));
  expect(f.connects==2 && manualWoken.packets.stream().anyMatch(p->Arrays.equals(p,RoutingPackets.hijack(PEER,"ManualRoute"))),
   "manualHandoff completes ManualRoute takeover and reconnects A2DP");
  f.service.onDestroy();
 }
}''',
}


class HandoffLifecycleTests(unittest.TestCase):
    def test_ready_session_upgrade_announces_new_local_identity(self):
        self.run_scenario('identity')

    def test_ready_session_upgrade_announces_known_peer(self):
        self.run_scenario('known-peer')

    def test_mode_round_trip_invalidates_queued_routing(self):
        self.run_scenario('mode-round-trip')

    def test_media_permission_revoked_and_restored_resumes_handoff(self):
        self.run_scenario('permission-recovery')

    def test_listener_restart_preserves_pending_take_until_ready(self):
        self.run_scenario('restart-pending-take')

    def test_mode_downgrade_reuses_session_without_disconnection(self):
        self.run_scenario('mode-downgrade')

    def test_bridge_lifecycle_in_control_only_mode(self):
        self.run_scenario('bridge-control-only')

    def test_bridge_lifecycle_in_auto_handoff_mode(self):
        self.run_scenario('bridge-auto-handoff')

    def test_service_audio_snapshot_and_monitor_cleanup(self):
        self.run_scenario('audio-snapshot')

    def test_session_lifecycle_no_duplicate_connections_and_clean_stop(self):
        self.run_scenario('session-lifecycle')

    def test_simulate_rootless(self):
        self.run_scenario('simulate-rootless')

    def test_smart_recovery(self):
        self.run_scenario('smart-recovery')
        self.run_scenario('smart-cooldown')

    def test_pinned_retry(self):
        self.run_scenario('pin-cycle')
        self.run_scenario('pin-no-confirm')
        self.run_scenario('pin-call-during')
        self.run_scenario('pin-device-wide')
        self.run_scenario('pin-unlock')
        self.run_scenario('pin-local')
        self.run_scenario('pin-idle')
        self.run_scenario('pin-call')
        self.run_scenario('pin-stop')

    def test_pinned_recovery_edge_cases(self):
        self.run_scenario('pin-short-notification')
        self.run_scenario('pin-manual-early-play')
        self.run_scenario('pin-idle-reset-and-repeat')
        self.run_scenario('pin-connecting-pause-and-delayed-route')
        self.run_scenario('pin-buffering-call-and-restore-reset')

    def test_smart_pinned_pause(self):
        self.run_scenario('smart-pause')

    def test_smart_router(self):
        self.run_scenario('smart-sync')
        self.run_scenario('smart-ready')
        self.run_scenario('smart-pin')
        self.run_scenario('smart-source')

    def test_rootless_service_loop(self):
        self.run_scenario('rootless-loop')

    def test_rootless(self):
        self.run_scenario('rootless')

    def test_speaker_route_skips_handoff_and_manual_take_works(self):
        self.run_scenario('target-output-gate')

    def test_auto_start_receiver_and_notification_actions(self):
        self.run_scenario('auto-start-and-notification')

    def test_remote_audio_source_releases_stale_a2dp_when_idle(self):
        self.run_scenario('remote-audio-source-release')

    def test_confirmed_remote_takeover_yields_active_livestream(self):
        self.run_scenario('remote-audio-source-takeover')

    def test_notification_routing(self):
        self.run_scenario('notification-routing')

    def test_keep_local_pending(self):
        self.run_scenario('keep-local-pending')

    def test_keep_local_speaker(self):
        self.run_scenario('keep-local-Speaker')

    def test_keep_local_idle(self):
        self.run_scenario('keep-local-Idle')

    def test_keep_local_peerfirst(self):
        self.run_scenario('keep-local-PeerFirst')

    def test_keep_local_queue(self):
        self.run_scenario('keep-local-Queue')

    def test_keep_local(self):
        self.run_scenario('keep-local')

    def test_takeover_grace_reclaims_once(self):
        self.run_scenario('takeover-grace-reclaim')

    def test_takeover_grace_defers_remote_audio_source(self):
        self.run_scenario('takeover-grace-remote-source')

    def test_takeover_grace_expires_after_idle_source(self):
        self.run_scenario('takeover-grace-idle-source')

    def test_takeover_grace_honors_explicit_manual_reverse(self):
        self.run_scenario('takeover-grace-manual-reverse')

    def test_takeover_grace_releases_stopped_playback(self):
        self.run_scenario('takeover-grace-stopped')

    def test_takeover_grace_keeps_recovered_audio(self):
        self.run_scenario('takeover-grace-recovered')

    def test_takeover_retry_yields_to_repeated_peer_source(self):
        self.run_scenario('takeover-retry-peer-source')

    def test_takeover_retry_clears_on_local_source(self):
        self.run_scenario('takeover-retry-local-source')

    def test_yielded_connected_preserves_pending_take(self):
        self.run_scenario('yielded-connected-take')

    def test_bridge_replacement_cancels_remote_release(self):
        self.run_scenario('bridge-cancels-remote-release')

    def test_peer_switch(self):
        self.run_scenario('peer-switch')

    def test_third_device_preserves_last_active_source(self):
        self.run_scenario('unrelated-audio-source')

    def test_due_remote_release_waits_for_a2dp_connection(self):
        self.run_scenario('remote-release-while-connecting')

    def test_remote_release_requires_confirmed_idle_with_media_access(self):
        self.run_scenario('remote-release-access-lost')

    def test_yielded_truth_and_disconnect_failure(self):
        self.run_scenario('yielded-truth-and-disconnect-failure')

    def test_unknown_local_identity_skips_peer_learning(self):
        self.run_scenario('unknown-local-identity-audio-source')

    def test_ear_detection_pause_and_resume(self):
        self.run_scenario('ear-detection-pause-resume')

    def test_yielded_standby_and_wakeup(self):
        self.run_scenario('yielded-standby-and-wakeup')

    def run_scenario(self, scenario):
        jdk = Path(os.environ['JAVA_HOME']) / 'bin' if os.environ.get('JAVA_HOME') else None
        javac = shutil.which('javac', path=str(jdk) if jdk else None)
        java = shutil.which('java', path=str(jdk) if jdk else None)
        if not javac or not java:
            self.skipTest('JDK required')
        with tempfile.TemporaryDirectory(prefix='linkpods-service-') as directory:
            output = Path(directory)
            files = []
            for name, content in STUBS.items():
                target = output / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding='utf-8')
                files.append(str(target))
            package = ROOT / 'apps/android/src' / PACKAGE
            names = ('RootlessPolicy', 'HandoffService', 'PlaybackListener', 'PlaybackWatch', 'ControlSession', 'SessionMode', 'SessionStatus',
                     'StatusSummary', 'StatusSummaryPolicy', 'AutoStartPolicy', 'BluetoothAutoStartReceiver', 'NotificationActionReceiver', 'ShortcutActionPolicy', 'WidgetStatePolicy',
                     'SamsungAudioMonitor', 'SamsungAudioSnapshot', 'SamsungAudioPolicy',
                     'RoutingPolicy', 'AudioLinkPolicy', 'PeerRoutingPolicy', 'DeviceConfig',
                     'ConnectionPolicy', 'RoutingPackets', 'AapPackets', 'SmartRouting',
                     'EarbudCommands', 'EarbudSnapshot', 'EarDetectionPolicy', 'AirPodsModels', 'AirPodsInformation',
                     'BackendPolicy')
            files += [str(package / (name + '.java')) for name in names]
            compiled = subprocess.run([javac, '-encoding', 'UTF-8', '-d', str(output), *files],
                                      capture_output=True, text=True, timeout=30)
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            result = subprocess.run([java, '-cp', str(output),
                                     'local.airpods.handoffprobe.HandoffLifecycleTest', scenario],
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
