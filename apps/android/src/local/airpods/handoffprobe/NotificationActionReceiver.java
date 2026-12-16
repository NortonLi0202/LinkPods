package local.airpods.handoffprobe;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Non-exported receiver that handles notification actions without exposing commands on the launcher activity. */
public final class NotificationActionReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        if (context == null || intent == null) return;
        String action = intent.getAction();
        if (HandoffService.ACTION_SET_LISTENING_MODE.equals(action)) {
            int mode = intent.getIntExtra(HandoffService.EXTRA_LISTENING_MODE, -1);
            if (mode >= 0) {
                HandoffService.setListeningModeFromNotification(mode);
            }
            return;
        }
        if (HandoffService.ACTION_KEEP_LOCAL.equals(action)) {
            if (intent.hasExtra(android.widget.RemoteViews.EXTRA_CHECKED)) {
                HandoffService.setKeepLocalFromNotification(intent.getStringExtra("address"),
                        intent.getBooleanExtra(android.widget.RemoteViews.EXTRA_CHECKED, false));
            }
            return;
        }
        if (HandoffService.ACTION_MANUAL_HANDOFF.equals(action)) {
            String target = intent.getStringExtra("address");
            if (target != null && !target.isEmpty()) {
                HandoffService.manualHandoff(target);
            }
            return;
        }
        if (HandoffService.ACTION_MANUAL_YIELD.equals(action)) {
            String target = intent.getStringExtra("address");
            if (target != null && !target.isEmpty()) {
                HandoffService.manualYield(target);
            }
            return;
        }
    }
}
