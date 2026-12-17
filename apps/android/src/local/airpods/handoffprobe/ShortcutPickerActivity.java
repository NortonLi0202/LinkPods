package local.airpods.handoffprobe;

import android.app.Activity;
import android.content.Intent;
import android.graphics.PorterDuff;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.view.WindowInsetsController;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

/** Picker activity responding to ACTION_CREATE_SHORTCUT for One Hand Operation+ and home screen shortcuts. */
public final class ShortcutPickerActivity extends Activity {
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        UiTheme theme = UiTheme.of(this);
        Window window = getWindow();
        if (window != null) {
            window.setStatusBarColor(theme.bg);
            window.setNavigationBarColor(theme.bg);
            WindowInsetsController controller = window.getInsetsController();
            if (controller != null) {
                int mask = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                        | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
                controller.setSystemBarsAppearance(theme.dark ? 0 : mask, mask);
            }
        }

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(theme.bg);
        int pad = theme.dp(20);
        root.setPadding(pad, theme.dp(24), pad, theme.dp(20));

        TextView title = new TextView(this);
        title.setText("选择 LinkPods 快捷操作");
        title.setTextColor(theme.ink);
        title.setTextSize(22f);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        root.addView(title);

        TextView subtitle = new TextView(this);
        subtitle.setText("可绑定到三星 One Hand Operation+ 侧滑手势或桌面快捷方式，触发时不打开主界面。");
        subtitle.setTextColor(theme.muted);
        subtitle.setTextSize(13f);
        LinearLayout.LayoutParams subLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        subLp.topMargin = theme.dp(6);
        subLp.bottomMargin = theme.dp(16);
        root.addView(subtitle, subLp);

        LinearLayout list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        list.setBackground(theme.rounded(theme.surface, UiTheme.CARD_RADIUS_DP));
        list.setPadding(theme.dp(8), theme.dp(8), theme.dp(8), theme.dp(8));

        ShortcutActionPolicy.Action[] actions = ShortcutActionPolicy.Action.values();
        for (int i = 0; i < actions.length; i++) {
            ShortcutActionPolicy.Action action = actions[i];
            list.addView(buildActionRow(theme, action));
            if (i < actions.length - 1) {
                View divider = new View(this);
                divider.setBackgroundColor(theme.divider);
                LinearLayout.LayoutParams divLp = new LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.MATCH_PARENT, Math.max(1, theme.dp(0.8f)));
                divLp.leftMargin = theme.dp(56);
                divLp.rightMargin = theme.dp(12);
                list.addView(divider, divLp);
            }
        }

        ScrollView scroll = new ScrollView(this);
        scroll.addView(list);
        root.addView(scroll, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.MATCH_PARENT));

        setContentView(root);
        setResult(RESULT_CANCELED);
    }

    private View buildActionRow(UiTheme theme, ShortcutActionPolicy.Action action) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setBackground(theme.rippleBg(0x00000000, UiTheme.INNER_RADIUS_DP));
        row.setPadding(theme.dp(12), theme.dp(14), theme.dp(12), theme.dp(14));
        row.setClickable(true);
        row.setFocusable(true);
        row.setOnClickListener(v -> returnShortcut(action));

        ImageView iconView = new ImageView(this);
        int iconId = getResources().getIdentifier(action.iconName, "drawable", getPackageName());
        Drawable drawable = iconId == 0 ? null : getDrawable(iconId);
        if (drawable != null) {
            drawable = drawable.mutate();
            drawable.setColorFilter(theme.accent, PorterDuff.Mode.SRC_IN);
            iconView.setImageDrawable(drawable);
        }
        LinearLayout.LayoutParams iconLp = new LinearLayout.LayoutParams(theme.dp(28), theme.dp(28));
        iconLp.rightMargin = theme.dp(16);
        row.addView(iconView, iconLp);

        LinearLayout texts = new LinearLayout(this);
        texts.setOrientation(LinearLayout.VERTICAL);

        TextView label = new TextView(this);
        label.setText(action.shortLabel);
        label.setTextColor(theme.ink);
        label.setTextSize(16f);
        label.setTypeface(Typeface.DEFAULT_BOLD);
        texts.addView(label);

        TextView desc = new TextView(this);
        desc.setText(action.description);
        desc.setTextColor(theme.muted);
        desc.setTextSize(12.5f);
        LinearLayout.LayoutParams descLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        descLp.topMargin = theme.dp(2);
        texts.addView(desc, descLp);

        row.addView(texts, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        return row;
    }

    @SuppressWarnings("deprecation")
    private void returnShortcut(ShortcutActionPolicy.Action action) {
        Intent target = new Intent(this, ShortcutTrampolineActivity.class)
                .setAction(ShortcutActionPolicy.ACTION_RUN_SHORTCUT)
                .putExtra(ShortcutActionPolicy.EXTRA_SHORTCUT_ACTION, action.id)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK
                        | Intent.FLAG_ACTIVITY_CLEAR_TASK
                        | Intent.FLAG_ACTIVITY_NO_ANIMATION);

        Intent result = new Intent();
        result.putExtra(Intent.EXTRA_SHORTCUT_INTENT, target);
        result.putExtra(Intent.EXTRA_SHORTCUT_NAME, action.shortLabel);
        int iconId = getResources().getIdentifier(action.iconName, "drawable", getPackageName());
        if (iconId != 0) {
            result.putExtra(Intent.EXTRA_SHORTCUT_ICON_RESOURCE,
                    Intent.ShortcutIconResource.fromContext(this, iconId));
        }
        setResult(RESULT_OK, result);
        finish();
    }
}
