package local.airpods.handoffprobe;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.widget.RemoteViews;
import android.widget.Toast;

/** AppWidget for One UI Home Screen and Samsung One Hand Operation+ Widget pop-up. */
public final class LinkPodsWidgetProvider extends AppWidgetProvider {
    public static final String ACTION_WIDGET_ACTION = "local.airpods.handoffprobe.action.WIDGET_ACTION";

    @Override
    public void onUpdate(Context context, AppWidgetManager appWidgetManager, int[] appWidgetIds) {
        if (context == null || appWidgetManager == null || appWidgetIds == null) return;
        RemoteViews views = buildViews(context);
        if (views == null) return;
        for (int id : appWidgetIds) {
            appWidgetManager.updateAppWidget(id, views);
        }
    }

    @Override
    public void onReceive(Context context, Intent intent) {
        super.onReceive(context, intent);
        if (context == null || intent == null) return;
        if (ACTION_WIDGET_ACTION.equals(intent.getAction())) {
            String actionId = intent.getStringExtra(ShortcutActionPolicy.EXTRA_SHORTCUT_ACTION);
            ShortcutActionPolicy.Action action = ShortcutActionPolicy.fromId(actionId);
            if (action != null) {
                ShortcutActionPolicy.Result result = HandoffService.executeShortcutAction(action);
                if (!result.message.isEmpty()) {
                    Toast.makeText(context.getApplicationContext(), result.message, Toast.LENGTH_SHORT).show();
                }
            }
            requestUpdate(context);
        }
    }

    public static void requestUpdate(Context context) {
        if (context == null) return;
        AppWidgetManager manager = AppWidgetManager.getInstance(context);
        if (manager == null) return;
        int[] ids = manager.getAppWidgetIds(new ComponentName(context, LinkPodsWidgetProvider.class));
        if (ids == null || ids.length == 0) return;
        RemoteViews views = buildViews(context);
        if (views == null) return;
        manager.updateAppWidget(ids, views);
    }

    private static RemoteViews buildViews(Context context) {
        String pkg = context.getPackageName();
        int layoutId = idOf(context, "widget_linkpods", "layout");
        if (layoutId == 0) return null;

        WidgetStatePolicy.WidgetState state = HandoffService.currentWidgetState();
        RemoteViews views = new RemoteViews(pkg, layoutId);

        setText(context, views, "widget_title", state.title);
        setText(context, views, "widget_badge", state.badge);
        setText(context, views, "widget_detail", state.detail);
        setText(context, views, "widget_btn_cycle", state.cycleButtonLabel);
        setText(context, views, "widget_btn_keep_local", state.keepLocalButtonLabel);

        int normalBg = idOf(context, "widget_btn_bg", "drawable");
        int activeBg = idOf(context, "widget_btn_active_bg", "drawable");
        int normalInk = colorOf(context, "widget_ink", 0xFF141418);
        int activeInk = colorOf(context, "widget_btn_active_ink", 0xFFFFFFFF);

        boolean transActive = Integer.valueOf(EarbudCommands.MODE_TRANSPARENCY).equals(state.activeListeningMode);
        boolean ancActive = Integer.valueOf(EarbudCommands.MODE_ANC).equals(state.activeListeningMode);
        boolean cycleActive = Integer.valueOf(EarbudCommands.MODE_ADAPTIVE).equals(state.activeListeningMode)
                || Integer.valueOf(EarbudCommands.MODE_OFF).equals(state.activeListeningMode);

        styleButton(context, views, "widget_btn_transparency", transActive, normalBg, activeBg, normalInk, activeInk);
        styleButton(context, views, "widget_btn_anc", ancActive, normalBg, activeBg, normalInk, activeInk);
        styleButton(context, views, "widget_btn_cycle", cycleActive, normalBg, activeBg, normalInk, activeInk);
        styleButton(context, views, "widget_btn_handoff", false, normalBg, activeBg, normalInk, activeInk);
        styleButton(context, views, "widget_btn_yield", false, normalBg, activeBg, normalInk, activeInk);
        styleButton(context, views, "widget_btn_keep_local", state.keepLocalActive, normalBg, activeBg, normalInk, activeInk);

        // Header opens MainActivity; all control buttons dispatch background broadcasts (no Activity launch).
        int headerId = idOf(context, "widget_header", "id");
        if (headerId != 0) {
            Intent openApp = new Intent(context, MainActivity.class)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
            PendingIntent openPending = PendingIntent.getActivity(
                    context, 700, openApp, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            views.setOnClickPendingIntent(headerId, openPending);
        }

        bindAction(context, views, "widget_btn_transparency", ShortcutActionPolicy.Action.MODE_TRANSPARENCY, 701);
        bindAction(context, views, "widget_btn_anc", ShortcutActionPolicy.Action.MODE_ANC, 702);
        bindAction(context, views, "widget_btn_cycle", ShortcutActionPolicy.Action.CYCLE_LISTENING_MODE, 703);
        bindAction(context, views, "widget_btn_handoff", ShortcutActionPolicy.Action.MANUAL_HANDOFF, 704);
        bindAction(context, views, "widget_btn_yield", ShortcutActionPolicy.Action.MANUAL_YIELD, 705);
        bindAction(context, views, "widget_btn_keep_local", ShortcutActionPolicy.Action.TOGGLE_KEEP_LOCAL, 706);

        return views;
    }

    private static void bindAction(
            Context context,
            RemoteViews views,
            String viewName,
            ShortcutActionPolicy.Action action,
            int requestCode) {
        int viewId = idOf(context, viewName, "id");
        if (viewId == 0) return;
        Intent intent = new Intent(context, LinkPodsWidgetProvider.class)
                .setAction(ACTION_WIDGET_ACTION)
                .putExtra(ShortcutActionPolicy.EXTRA_SHORTCUT_ACTION, action.id);
        PendingIntent pending = PendingIntent.getBroadcast(
                context, requestCode, intent, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        views.setOnClickPendingIntent(viewId, pending);
    }

    private static void styleButton(
            Context context,
            RemoteViews views,
            String viewName,
            boolean active,
            int normalBg,
            int activeBg,
            int normalInk,
            int activeInk) {
        int viewId = idOf(context, viewName, "id");
        if (viewId == 0) return;
        int bg = active ? activeBg : normalBg;
        if (bg != 0) views.setInt(viewId, "setBackgroundResource", bg);
        views.setTextColor(viewId, active ? activeInk : normalInk);
    }

    private static void setText(Context context, RemoteViews views, String viewName, String text) {
        int viewId = idOf(context, viewName, "id");
        if (viewId != 0) views.setTextViewText(viewId, text);
    }

    private static int idOf(Context context, String name, String type) {
        return context.getResources().getIdentifier(name, type, context.getPackageName());
    }

    private static int colorOf(Context context, String name, int fallback) {
        int id = idOf(context, name, "color");
        return id == 0 ? fallback : context.getColor(id);
    }
}
