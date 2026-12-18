package local.airpods.handoffprobe;

import android.animation.ValueAnimator;
import android.content.Context;
import android.content.res.ColorStateList;
import android.content.res.Configuration;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.view.MotionEvent;
import android.view.View;
import android.view.animation.Interpolator;
import android.view.animation.PathInterpolator;

/** Unified Halo light/dark design tokens, geometry, and motion curves. */
final class UiTheme {
    static final int CARD_RADIUS_DP = 28;
    static final int TILE_RADIUS_DP = 24;
    static final int INNER_RADIUS_DP = 18;
    static final int SHEET_RADIUS_DP = 32;
    static final int PILL_RADIUS_DP = 999;

    static final int DUR_PRESS = 100;
    static final int DUR_QUICK = 160;
    static final int DUR_BASE = 240;
    static final int DUR_EMPH = 360;
    static final int DUR_SLOW = 420;
    static final int DUR_TRAVEL = 520;
    static final int DUR_EXIT = 220;

    static final Interpolator EASE_STANDARD = new PathInterpolator(0.2f, 0f, 0f, 1f);
    static final Interpolator EASE_DECEL = new PathInterpolator(0.05f, 0.7f, 0.1f, 1f);
    static final Interpolator EASE_ACCEL = new PathInterpolator(0.3f, 0f, 0.8f, 0.15f);
    static final Interpolator EASE_SPRING = new PathInterpolator(0.34f, 1.56f, 0.64f, 1f);

    final boolean dark;
    final float density;
    final int bg;
    final int surface;
    final int surfaceSubtle;
    final int ink;
    final int muted;
    final int ink3;
    final int divider;
    final int accent;
    final int accentInk;
    final int accentTint;
    final int ok;
    final int okTint;
    final int warn;
    final int warnTint;
    final int danger;
    final int dangerTint;
    final int modeAnc;
    final int modeTransparency;
    final int modeOff;
    final int scrim;
    final int thumb;
    final int thumbEdge;
    final int ringTrack;
    final int topBarSolid;
    final int ripple;

    private UiTheme(Context context) {
        dark = (context.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK)
                == Configuration.UI_MODE_NIGHT_YES;
        density = context.getResources().getDisplayMetrics().density;
        bg = dark ? 0xFF000000 : 0xFFF3F4F7;
        surface = dark ? 0xFF16161A : 0xFFFFFFFF;
        surfaceSubtle = dark ? 0xFF232329 : 0xFFECEDF2;
        ink = dark ? 0xFFF4F4F6 : 0xFF121216;
        muted = dark ? 0xFF9B9CA8 : 0xFF6A6B76;
        ink3 = dark ? 0xFF6B6C76 : 0xFF9C9DA8;
        divider = dark ? 0xFF2A2A31 : 0xFFE3E4EA;
        accent = dark ? 0xFF3D9BFF : 0xFF0A7CFF;
        accentInk = dark ? 0xFF00172F : 0xFFFFFFFF;
        accentTint = dark ? 0x2E3D9BFF : 0x1F0A7CFF;
        ok = dark ? 0xFF34D158 : 0xFF1E8E46;
        okTint = dark ? 0x2934D158 : 0x1F1E8E46;
        warn = dark ? 0xFFFFC83D : 0xFFC46A00;
        warnTint = dark ? 0x26FFC83D : 0x21C46A00;
        danger = dark ? 0xFFFF5147 : 0xFFD7322A;
        dangerTint = dark ? 0x29FF5147 : 0x1FD7322A;
        modeAnc = dark ? 0xFF8B7CFF : 0xFF6C5CE7;
        modeTransparency = dark ? 0xFF3DD6EE : 0xFF14B8D4;
        modeOff = dark ? 0xFF6E7383 : 0xFF8E93A1;
        scrim = dark ? 0x8C000000 : 0x520A0A14;
        thumb = dark ? 0xFF33333B : 0xFFFFFFFF;
        thumbEdge = dark ? 0x14FFFFFF : 0x0F000000;
        ringTrack = dark ? 0x1FFFFFFF : 0x14000000;
        topBarSolid = dark ? 0xEB000000 : 0xF0F3F4F7;
        ripple = dark ? 0x26FFFFFF : 0x14000000;
    }

    static UiTheme of(Context context) {
        return new UiTheme(context);
    }

    int dp(float value) {
        return Math.round(value * density);
    }

    float dpf(float value) {
        return value * density;
    }

    Typeface font(int weight) {
        return Typeface.create(Typeface.SANS_SERIF, weight, false);
    }

    GradientDrawable rounded(int fillColor, float radiusDp) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(fillColor);
        d.setCornerRadius(dpf(radiusDp));
        return d;
    }

    GradientDrawable roundedTop(int fillColor, float radiusDp) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(fillColor);
        float r = dpf(radiusDp);
        d.setCornerRadii(new float[]{r, r, r, r, 0f, 0f, 0f, 0f});
        return d;
    }

    GradientDrawable roundedLeft(int fillColor, float radiusDp) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(fillColor);
        float r = dpf(radiusDp);
        d.setCornerRadii(new float[]{r, r, 0f, 0f, 0f, 0f, r, r});
        return d;
    }

    GradientDrawable outlined(int fillColor, int strokeColor, float strokeDp, float radiusDp) {
        GradientDrawable d = rounded(fillColor, radiusDp);
        d.setStroke(Math.max(1, dp(strokeDp)), strokeColor);
        return d;
    }

    GradientDrawable oval(int fillColor) {
        GradientDrawable d = new GradientDrawable();
        d.setShape(GradientDrawable.OVAL);
        d.setColor(fillColor);
        return d;
    }

    RippleDrawable rippleBg(int fillColor, float radiusDp) {
        return new RippleDrawable(
                ColorStateList.valueOf(ripple),
                rounded(fillColor, radiusDp),
                rounded(Color.WHITE, radiusDp));
    }

    void makeClickable(View view, int fillColor, float radiusDp, Runnable action) {
        view.setClickable(true);
        view.setFocusable(true);
        view.setBackground(rippleBg(fillColor, radiusDp));
        view.setOnClickListener(v -> action.run());
    }

    static void attachPressScale(View view, float pressedScale) {
        view.setOnTouchListener((v, e) -> {
            if (!v.isEnabled() || !ValueAnimator.areAnimatorsEnabled()) {
                return false;
            }
            int action = e.getActionMasked();
            if (action == MotionEvent.ACTION_DOWN) {
                v.animate().scaleX(pressedScale).scaleY(pressedScale)
                        .setDuration(DUR_PRESS).setInterpolator(EASE_STANDARD).start();
            } else if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
                v.animate().scaleX(1f).scaleY(1f)
                        .setDuration(DUR_QUICK).setInterpolator(EASE_SPRING).start();
            }
            return false;
        });
    }

    static int blend(int from, int to, float ratio) {
        float t = Math.max(0f, Math.min(1f, ratio));
        int a = Math.round(Color.alpha(from) + (Color.alpha(to) - Color.alpha(from)) * t);
        int r = Math.round(Color.red(from) + (Color.red(to) - Color.red(from)) * t);
        int g = Math.round(Color.green(from) + (Color.green(to) - Color.green(from)) * t);
        int b = Math.round(Color.blue(from) + (Color.blue(to) - Color.blue(from)) * t);
        return Color.argb(a, r, g, b);
    }

    static int withAlpha(int color, int alpha) {
        return Color.argb(Math.max(0, Math.min(255, alpha)), Color.red(color), Color.green(color), Color.blue(color));
    }
}
