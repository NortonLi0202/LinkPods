package local.airpods.handoffprobe;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.widget.Toast;

/** Translucent, no-history trampoline that executes a whitelisted shortcut action without opening the main UI. */
public final class ShortcutTrampolineActivity extends Activity {
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        Intent intent = getIntent();
        if (intent != null && ShortcutActionPolicy.ACTION_RUN_SHORTCUT.equals(intent.getAction())) {
            String actionId = intent.getStringExtra(ShortcutActionPolicy.EXTRA_SHORTCUT_ACTION);
            ShortcutActionPolicy.Action action = ShortcutActionPolicy.fromId(actionId);
            if (action != null) {
                ShortcutActionPolicy.Result result = HandoffService.executeShortcutAction(action);
                if (!result.message.isEmpty()) {
                    Toast.makeText(getApplicationContext(), result.message, Toast.LENGTH_SHORT).show();
                }
            }
        }
        finish();
        overridePendingTransition(0, 0);
    }
}
