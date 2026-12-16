package local.airpods.handoffprobe;

import android.app.NotificationManager;
import android.bluetooth.*;
import android.content.*;
import android.media.*;
import android.media.session.*;
import android.os.*;


/** Exercise real MediaSession callbacks and observe the route of a silent PCM track. */
final class MediaProbe {
    private static void state(MediaSession session, int state) {
        session.setPlaybackState(new PlaybackState.Builder()
            .setState(state, 0, state == PlaybackState.STATE_PLAYING ? 1f : 0f).build());
    }

    static void run(Context c, BluetoothProfile p, BluetoothDevice d, Bundle result, boolean remote) throws Exception {
        AudioManager audio = c.getSystemService(AudioManager.class);
        if (!CompanionLink.profileOnly() || audio.getMode()!=AudioManager.MODE_NORMAL || audio.isMusicActive())
            throw new IllegalStateException("unsupported or busy");
        if (!c.getSystemService(NotificationManager.class).isNotificationListenerAccessGranted(
                new ComponentName(c,PlaybackListener.class))) throw new IllegalStateException("listener not granted");
        String mac=d.getAddress();
        SharedPreferences pref=c.getSharedPreferences("rootlessA2dp36",0);
        boolean enabled=pref.getBoolean(mac,false);
        Intent service=new Intent(c,HandoffService.class).putExtra("address",mac)
                .putExtra(HandoffService.EXTRA_SESSION_MODE,"AUTO_HANDOFF");
        MediaSession media=new MediaSession(c,"LinkPods silent route probe");
        AudioTrack track=null;
        boolean restore=false;
        boolean retained=remote && result.getInt("before")==2;
        try {
            state(media,PlaybackState.STATE_PAUSED);
            media.setActive(true);
            if (!remote) {
                if (!Boolean.TRUE.equals(p.getClass().getMethod("disconnect",BluetoothDevice.class).invoke(p,d)))
                    throw new IllegalStateException("setup disconnect rejected");
                restore=true;
                if (ProfileProbe.waitFor(p,d,0,5000)!=0) throw new IllegalStateException("setup did not disconnect");
            }
            pref.edit().putBoolean(mac,true).commit();
            c.startForegroundService(service);
            SystemClock.sleep(1800);
            if (HandoffService.current==null || p.getConnectionState(d)!=(retained?2:0) || audio.isMusicActive()
                    || audio.getMode()!=AudioManager.MODE_NORMAL) throw new IllegalStateException("setup changed");
            track=new AudioTrack.Builder().setAudioAttributes(new AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build())
                    .setAudioFormat(new AudioFormat.Builder().setSampleRate(48000)
                    .setEncoding(AudioFormat.ENCODING_PCM_16BIT).setChannelMask(AudioFormat.CHANNEL_OUT_STEREO).build())
                    .setTransferMode(AudioTrack.MODE_STATIC).setBufferSizeInBytes(192000).build();
            if (track.write(new byte[192000],0,192000)!=192000 || track.setLoopPoints(0,48000,-1)!=0)
                throw new IllegalStateException("PCM setup failed");
            long start=SystemClock.elapsedRealtime();
            track.play();
            state(media,PlaybackState.STATE_PLAYING);
            boolean routed=false;
            while (SystemClock.elapsedRealtime()-start<8000 && audio.getMode()==AudioManager.MODE_NORMAL) {
                long elapsed=SystemClock.elapsedRealtime()-start;
                if (!retained && p.getConnectionState(d)==2 && !result.containsKey("profileMs")) result.putLong("profileMs",elapsed);
                AudioDeviceInfo output=track.getRoutedDevice();
                if (output!=null) {
                    result.putInt("routeType",output.getType());
                    if (output.getType()==AudioDeviceInfo.TYPE_BLUETOOTH_A2DP && mac.equalsIgnoreCase(output.getAddress())) {
                        result.putLong("routeMs",elapsed);
                        routed=true;
                        break;
                    }
                }
                SystemClock.sleep(50);
            }
            result.putBoolean("targetRoute",routed);
            result.putInt("pcmFrames",track.getPlaybackHeadPosition());
            if (remote && routed) {
                // Two quiet, windowed notes only after the live PCM track matches the target.
                SystemClock.sleep(700);
                AudioDeviceInfo bt=track.getRoutedDevice();
                if (bt!=null && bt.getType()==AudioDeviceInfo.TYPE_BLUETOOTH_A2DP
                        && mac.equalsIgnoreCase(bt.getAddress()) && audio.getMode()==AudioManager.MODE_NORMAL) {
                    track.stop();
                    track.reloadStaticData();
                    short[] pcm=new short[96000];
                    for (int i=0;i<2;i++) for (int k=0;k<9600;k++) {
                        double env=Math.pow(Math.sin(Math.PI*k/9600),2);
                        short v=(short)(1000*env*Math.sin(2*Math.PI*(520+i*140)*k/48000));
                        int idx=2*(i*18000+k);
                        pcm[idx]=pcm[idx+1]=v;
                    }
                    if (track.write(pcm,0,pcm.length)!=pcm.length) throw new IllegalStateException("tone write");
                    track.setLoopPoints(0,48000,0);
                    track.setPreferredDevice(bt);
                    track.play();
                    SystemClock.sleep(850);
                    AudioDeviceInfo end=track.getRoutedDevice();
                    result.putBoolean("toneRoute",end!=null && mac.equalsIgnoreCase(end.getAddress()));
                    result.putInt("toneFrames",track.getPlaybackHeadPosition());
                }
            }
            track.pause();
            state(media,PlaybackState.STATE_PAUSED);
            if (p.getConnectionState(d)==2 && audio.getMode()==AudioManager.MODE_NORMAL) {
                long pause=SystemClock.elapsedRealtime();
                result.putInt("afterIdle",ProfileProbe.waitFor(p,d,0,18000));
                result.putLong("idleMs",SystemClock.elapsedRealtime()-pause);
            }
        } finally {
            if (track!=null) track.release();
            media.release();
            c.stopService(service);
            pref.edit().putBoolean(mac,enabled).commit();
            SystemClock.sleep(400);
            if (restore && audio.getMode()==AudioManager.MODE_NORMAL && !audio.isMusicActive()
                    && p.getConnectionState(d)==0 && p.getConnectedDevices().isEmpty()) {
                p.getClass().getMethod("connect",BluetoothDevice.class).invoke(p,d);
                ProfileProbe.waitFor(p,d,2,7000);
            }
            result.putInt("finalProfile",p.getConnectionState(d));
            result.putString("audible","UNKNOWN");
        }
    }
}
