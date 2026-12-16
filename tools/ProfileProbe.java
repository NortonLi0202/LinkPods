package local.airpods.handoffprobe;

import android.app.Instrumentation;
import android.bluetooth.*;
import android.content.Context;
import android.media.AudioManager;
import android.os.Bundle;
import android.os.Process;
import java.util.List;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.TimeUnit;

/** Lab only. A cycle requires an explicit instrumentation flag. Never changes profile policy. */
public final class ProfileProbe extends Instrumentation {
    private boolean cycle, media, remote;
    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        cycle = args != null && "once".equals(args.getString("cycle"));
        media = args != null && "media".equals(args.getString("cycle"));
        remote = args != null && "remote".equals(args.getString("cycle"));
        start();
    }

    @Override public void onStart() {
        Bundle out = new Bundle();
        Context c = getTargetContext();
        BluetoothAdapter adapter = c.getSystemService(BluetoothManager.class).getAdapter();
        BluetoothProfile proxy = null;
        try {
            out.putInt("uid", Process.myUid());
            ArrayBlockingQueue<BluetoothProfile> result = new ArrayBlockingQueue<>(1);
            if (!adapter.getProfileProxy(c, new BluetoothProfile.ServiceListener() {
                public void onServiceConnected(int profile, BluetoothProfile p) { result.offer(p); }
                public void onServiceDisconnected(int profile) { result.clear(); }
            }, BluetoothProfile.A2DP)) throw new IllegalStateException("proxy rejected");
            proxy = result.poll(5, TimeUnit.SECONDS);
            if (proxy == null) throw new IllegalStateException("proxy timeout");
            List<BluetoothDevice> list = proxy.getConnectedDevices();
            out.putInt("connectedCount", list.size());
            if (remote) {
                if (list.size()>1) throw new IllegalStateException("multiple A2DP devices");
                BluetoothDevice only = null;
                for (BluetoothDevice candidate : adapter.getBondedDevices()) {
                    String name=candidate.getName();
                    if (name==null || !name.toLowerCase(java.util.Locale.ROOT).contains("airpods")) continue;
                    if (only!=null) throw new IllegalStateException("ambiguous AirPods");
                    only=candidate;
                }
                if (only==null || (!list.isEmpty() && !list.get(0).equals(only)))
                    throw new IllegalStateException("target mismatch");
                int before = proxy.getConnectionState(only);
                if (before != (list.isEmpty()?0:2)) throw new IllegalStateException("profile in transition");
                out.putInt("before",before);
                MediaProbe.run(c,proxy,only,out,true);
                return;
            }
            if (list.size() != 1) throw new IllegalStateException("need one connected device");
            BluetoothDevice d = list.get(0);
            if (d.getName() == null || !d.getName().toLowerCase(java.util.Locale.ROOT).contains("airpods"))
                throw new IllegalStateException("not AirPods");
            AudioManager audio = c.getSystemService(AudioManager.class);
            out.putInt("before", proxy.getConnectionState(d));
            if (media) { MediaProbe.run(c,proxy,d,out,false); return; }
            for (String method : new String[]{"disconnect","connect"}) {
                try {
                    java.lang.reflect.Method m = proxy.getClass().getMethod(method, BluetoothDevice.class);
                    out.putString(method, "visible");
                    if (method.equals("connect") && audio.getMode()==AudioManager.MODE_NORMAL
                            && !audio.isMusicActive() && proxy.getConnectionState(d)==BluetoothProfile.STATE_CONNECTED) {
                        out.putString(method, "returned "+m.invoke(proxy, d));
                    }
                } catch (Exception ex) {
                    Throwable reason = ex.getCause()==null ? ex : ex.getCause();
                    out.putString(method, reason.getClass().getSimpleName());
                }
            }
            if (cycle && "returned true".equals(out.getString("connect"))
                    && "visible".equals(out.getString("disconnect"))
                    && audio.getMode()==AudioManager.MODE_NORMAL && !audio.isMusicActive()
                    && proxy.getConnectionState(d)==BluetoothProfile.STATE_CONNECTED) {
                long t = android.os.SystemClock.elapsedRealtime();
                Object accepted = proxy.getClass().getMethod("disconnect", BluetoothDevice.class).invoke(proxy,d);
                out.putString("disconnectResult", String.valueOf(accepted));
                if (Boolean.TRUE.equals(accepted)) {
                    int state = waitFor(proxy,d,BluetoothProfile.STATE_DISCONNECTED,5000);
                    out.putInt("released",state);
                    out.putLong("releaseMs",android.os.SystemClock.elapsedRealtime()-t);
                    if (state==BluetoothProfile.STATE_DISCONNECTED && audio.getMode()==AudioManager.MODE_NORMAL
                            && !audio.isMusicActive() && proxy.getConnectedDevices().isEmpty()) {
                        t = android.os.SystemClock.elapsedRealtime();
                        Object requested = proxy.getClass().getMethod("connect", BluetoothDevice.class).invoke(proxy,d);
                        out.putString("restoreResult",String.valueOf(requested));
                        out.putInt("restored",waitFor(proxy,d,BluetoothProfile.STATE_CONNECTED,8000));
                        out.putLong("restoreMs",android.os.SystemClock.elapsedRealtime()-t);
                    }
                }
            }
            out.putInt("after", proxy.getConnectionState(d));
        } catch (Exception ex) {
            out.putString("failure", ex.getClass().getSimpleName()+" "+ex.getMessage());
        } finally {
            if (proxy != null) adapter.closeProfileProxy(BluetoothProfile.A2DP, proxy);
            finish(-1, out);
        }
    }

    static int waitFor(BluetoothProfile profile, BluetoothDevice device, int expected, long timeout) {
        long end = android.os.SystemClock.elapsedRealtime()+timeout;
        int state;
        while ((state=profile.getConnectionState(device))!=expected && android.os.SystemClock.elapsedRealtime()<end)
            android.os.SystemClock.sleep(100);
        return state;
    }
}
