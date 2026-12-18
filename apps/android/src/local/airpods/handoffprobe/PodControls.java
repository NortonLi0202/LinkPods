package local.airpods.handoffprobe;

import android.animation.ObjectAnimator;
import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.os.Bundle;
import android.view.HapticFeedbackConstants;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewConfiguration;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;

/** Native Halo controls (GlassSwitch, NoiseSelector, VolumeSlider). State binding never calls a change listener. */
final class PodControls {
    interface Change { void changed(int value); }

    abstract static class Control extends View {
        final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        final RectF rect = new RectF();
        final UiTheme t;
        final boolean dark;
        final int ink, mutedInk, track, thumb, thumbBorder, accent, switchOn, shadowColor;
        final float density;
        float position, pressScale = 1f, downX, downY;
        boolean dragging;
        ValueAnimator animator;
        Change listener;

        Control(Context context, boolean dark) {
            super(context);
            t = UiTheme.of(context);
            this.dark = dark;
            density = getResources().getDisplayMetrics().density;
            ink = t.ink;
            mutedInk = t.muted;
            track = t.surfaceSubtle;
            thumb = t.thumb;
            thumbBorder = t.thumbEdge;
            accent = t.accent;
            switchOn = t.accent;
            shadowColor = dark ? 0x44000000 : 0x1E000000;
            setFocusable(true);
            setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_YES);
            setLayerType(View.LAYER_TYPE_SOFTWARE, null);
        }

        float dp(float n) { return n * density; }

        void pill(Canvas c, float l, float top, float r, float b, int color) {
            paint.setColor(color);
            paint.setStyle(Paint.Style.FILL);
            rect.set(l, top, r, b);
            float radius = Math.min(r - l, b - top) / 2f;
            c.drawRoundRect(rect, radius, radius, paint);
        }

        void thumbSurface(Canvas c, float l, float top, float r, float b, int fillColor, int strokeColor, float strokeDp) {
            float w = (r - l) * pressScale;
            float h = (b - top) * pressScale;
            float cx = (l + r) / 2f;
            float cy = (top + b) / 2f;
            paint.setShadowLayer(dp(dragging ? 6f : 3.5f), 0f, dp(1.5f), shadowColor);
            pill(c, cx - w / 2f, cy - h / 2f, cx + w / 2f, cy + h / 2f, fillColor);
            paint.clearShadowLayer();
            if (strokeColor != 0) {
                paint.setColor(strokeColor);
                paint.setStyle(Paint.Style.STROKE);
                paint.setStrokeWidth(dp(strokeDp));
                float inset = dp(strokeDp) / 2f;
                rect.set(cx - w / 2f + inset, cy - h / 2f + inset, cx + w / 2f - inset, cy + h / 2f - inset);
                float radius = Math.min(rect.width(), rect.height()) / 2f;
                c.drawRoundRect(rect, radius, radius, paint);
                paint.setStyle(Paint.Style.FILL);
            }
        }

        void tickHaptic() {
            try {
                performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK);
            } catch (RuntimeException ignored) {}
        }

        void animateTo(float target) {
            animateTo(target, UiTheme.DUR_BASE, false);
        }

        void animateTo(float target, int durationMs, boolean spring) {
            if (animator != null) animator.cancel();
            if (!ValueAnimator.areAnimatorsEnabled() || !isLaidOut()) {
                position = target;
                pressScale = 1f;
                invalidate();
                return;
            }
            float initialScale = pressScale;
            animator = ValueAnimator.ofFloat(position, target);
            animator.setDuration(durationMs);
            animator.setInterpolator(spring ? UiTheme.EASE_SPRING : UiTheme.EASE_DECEL);
            animator.addUpdateListener(a -> {
                position = (Float) a.getAnimatedValue();
                pressScale = 1f + (initialScale - 1f) * (1f - a.getAnimatedFraction());
                invalidate();
            });
            animator.start();
        }

        void bindPosition(float value) {
            if (!dragging && (animator == null || !animator.isRunning())) {
                position = value;
                invalidate();
            }
        }

        void focusRing(Canvas c) {
            if (isFocused()) {
                paint.setColor(accent);
                paint.setStrokeWidth(dp(2));
                paint.setStyle(Paint.Style.STROKE);
                rect.set(dp(2), dp(2), getWidth() - dp(2), getHeight() - dp(2));
                c.drawRoundRect(rect, dp(18), dp(18), paint);
                paint.setStyle(Paint.Style.FILL);
            }
        }

        boolean begin(MotionEvent e) {
            if (!isEnabled()) return false;
            if (e.getActionMasked() == MotionEvent.ACTION_DOWN) {
                if (animator != null) animator.cancel();
                downX = e.getX();
                downY = e.getY();
                dragging = true;
                pressScale = 1.04f;
                setPressed(true);
                invalidate();
                return true;
            }
            if (e.getActionMasked() == MotionEvent.ACTION_MOVE && dragging) {
                float dx = Math.abs(e.getX() - downX), dy = Math.abs(e.getY() - downY);
                int slop = ViewConfiguration.get(getContext()).getScaledTouchSlop();
                if (dy > slop && dy > dx) {
                    cancelTouch();
                    return false;
                }
                if (dx > slop && getParent() != null) {
                    getParent().requestDisallowInterceptTouchEvent(true);
                }
            }
            return dragging;
        }

        void cancelTouch() {
            dragging = false;
            setPressed(false);
            animateTo(observedPosition());
        }

        abstract float observedPosition();

        @Override public boolean performClick() {
            super.performClick();
            return true;
        }

        @Override protected void onDetachedFromWindow() {
            if (animator != null) animator.cancel();
            super.onDetachedFromWindow();
        }
    }

    static final class GlassSwitch extends Control {
        private Boolean checked;

        GlassSwitch(Context c, boolean dark, String label, Change change) {
            super(c, dark);
            listener = change;
            setContentDescription(label);
        }

        void bind(Boolean value, boolean enabled) {
            boolean changed = (checked != null && value != null && !checked.equals(value));
            checked = value;
            setEnabled(enabled);
            setAlpha(enabled ? 1f : 0.40f);
            if (!enabled && dragging) cancelTouch();
            setStateDescription(value == null ? "未连接" : value ? "已开启" : "已关闭");
            if (changed) {
                animateTo(observedPosition(), UiTheme.DUR_BASE, true);
            } else {
                bindPosition(observedPosition());
            }
        }

        @Override float observedPosition() { return Boolean.TRUE.equals(checked) ? 1f : 0f; }

        @Override protected void onMeasure(int ws, int hs) {
            setMeasuredDimension(resolveSize((int) dp(58), ws), resolveSize((int) dp(48), hs));
        }

        @Override protected void onDraw(Canvas c) {
            float trackW = dp(52);
            float trackH = dp(30);
            float left = (getWidth() - trackW) / 2f;
            float top = (getHeight() - trackH) / 2f;
            float clamped = Math.max(0f, Math.min(1f, position));
            int offTrack = t.ink3;
            int trackColor = checked == null ? offTrack : UiTheme.blend(offTrack, switchOn, clamped);
            pill(c, left, top, left + trackW, top + trackH, trackColor);
            float knobH = dp(24);
            float knobW = dragging ? dp(29) : knobH;
            float travel = trackW - dp(6) - knobW;
            float x = left + dp(3) + travel * clamped;
            float y = top + dp(3);
            thumbSurface(c, x, y, x + knobW, y + knobH, Color.WHITE, dark ? 0x22000000 : 0x10000000, 0.5f);
            focusRing(c);
        }

        private void submit(boolean value) {
            if (!isEnabled() || checked == null) return;
            float releasePosition = position;
            if (value != checked) {
                tickHaptic();
                listener.changed(value ? 1 : 0);
            }
            position = releasePosition;
            animateTo(observedPosition(), UiTheme.DUR_BASE, true);
            sendAccessibilityEvent(AccessibilityEvent.TYPE_VIEW_CLICKED);
        }

        @Override public boolean onTouchEvent(MotionEvent e) {
            if (!begin(e)) return false;
            switch (e.getActionMasked()) {
                case MotionEvent.ACTION_MOVE:
                    position = Math.max(0f, Math.min(1f, observedPosition() + (e.getX() - downX) / dp(24)));
                    invalidate();
                    return true;
                case MotionEvent.ACTION_UP:
                    boolean tap = Math.abs(e.getX() - downX) < ViewConfiguration.get(getContext()).getScaledTouchSlop();
                    dragging = false;
                    setPressed(false);
                    if (tap) performClick();
                    submit(tap ? !Boolean.TRUE.equals(checked) : position >= 0.5f);
                    return true;
                case MotionEvent.ACTION_CANCEL:
                    cancelTouch();
                    return true;
                default:
                    return true;
            }
        }

        @Override public boolean onKeyDown(int key, KeyEvent e) {
            if (key == KeyEvent.KEYCODE_DPAD_LEFT) { submit(false); return true; }
            if (key == KeyEvent.KEYCODE_DPAD_RIGHT) { submit(true); return true; }
            if (key == KeyEvent.KEYCODE_SPACE || key == KeyEvent.KEYCODE_ENTER || key == KeyEvent.KEYCODE_DPAD_CENTER) {
                submit(!Boolean.TRUE.equals(checked));
                return true;
            }
            return super.onKeyDown(key, e);
        }

        @Override public void onInitializeAccessibilityNodeInfo(AccessibilityNodeInfo n) {
            super.onInitializeAccessibilityNodeInfo(n);
            n.setClassName("android.widget.Switch");
            n.setCheckable(checked != null);
            n.setChecked(Boolean.TRUE.equals(checked));
            n.setClickable(isEnabled());
            if (isEnabled()) n.addAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_CLICK);
        }

        @Override public boolean performAccessibilityAction(int action, Bundle args) {
            if (action == AccessibilityNodeInfo.ACTION_CLICK && isEnabled()) {
                submit(!Boolean.TRUE.equals(checked));
                return true;
            }
            return super.performAccessibilityAction(action, args);
        }
    }

    static final class NoiseSelector extends Control {
        private int[] values = {EarbudCommands.MODE_TRANSPARENCY, EarbudCommands.MODE_ANC};
        private String[] names = {"通透", "降噪"};
        private Integer observed;
        private Integer pendingTarget;
        private boolean pending;
        private float pendingPulse;
        private ValueAnimator pulseAnim;

        NoiseSelector(Context c, boolean dark, Change change) {
            super(c, dark);
            listener = change;
            setContentDescription("噪声控制");
        }

        void resetCapabilities() {
            observed = null;
            pendingTarget = null;
            pending = false;
            stopPulse();
        }

        void shake() {
            if (!ValueAnimator.areAnimatorsEnabled()) return;
            float d = dp(4f);
            ObjectAnimator anim = ObjectAnimator.ofFloat(this, View.TRANSLATION_X, 0f, -d, d, -d * 0.75f, d * 0.5f, 0f);
            anim.setDuration(320);
            anim.setInterpolator(UiTheme.EASE_STANDARD);
            anim.start();
        }

        void bind(Integer current, boolean enabled, boolean isPending, boolean adaptiveSeen, boolean offSeen) {
            int count = 2 + (adaptiveSeen ? 1 : 0) + (offSeen ? 1 : 0);
            int[] next = new int[count];
            String[] labels = new String[count];
            int i = 0;
            if (offSeen) { next[i] = EarbudCommands.MODE_OFF; labels[i++] = "关闭"; }
            next[i] = EarbudCommands.MODE_TRANSPARENCY; labels[i++] = "通透";
            next[i] = EarbudCommands.MODE_ANC; labels[i++] = "降噪";
            if (adaptiveSeen) { next[i] = EarbudCommands.MODE_ADAPTIVE; labels[i] = "自适应"; }

            boolean wasPending = pending;
            Integer prevObserved = observed;
            values = next;
            names = labels;
            observed = current;
            pending = isPending;
            if (!isPending) {
                pendingTarget = null;
            }
            setEnabled(enabled);
            setAlpha(enabled ? 1f : (isPending ? 0.88f : 0.48f));
            if (!enabled && dragging) cancelTouch();

            int targetIdx = activeIndex();
            String label = EarbudUiPolicy.listeningModeLabel(current, values, names);
            if (isPending) label += "，等待耳机确认";
            setStateDescription(label);

            if (targetIdx >= 0 && ((prevObserved != null && current != null && !prevObserved.equals(current)) || (wasPending && !isPending))) {
                animateTo(targetIdx, UiTheme.DUR_EMPH, true);
            } else if (targetIdx >= 0) {
                bindPosition(targetIdx);
            }
            syncPulse();
            invalidate();
        }

        private void syncPulse() {
            if (pending && ValueAnimator.areAnimatorsEnabled() && isAttachedToWindow()) {
                if (pulseAnim == null) {
                    pulseAnim = ValueAnimator.ofFloat(0f, 1f);
                    pulseAnim.setDuration(600);
                    pulseAnim.setRepeatMode(ValueAnimator.REVERSE);
                    pulseAnim.setRepeatCount(ValueAnimator.INFINITE);
                    pulseAnim.addUpdateListener(a -> {
                        pendingPulse = (Float) a.getAnimatedValue();
                        invalidate();
                    });
                    pulseAnim.start();
                }
            } else {
                stopPulse();
            }
        }

        private void stopPulse() {
            if (pulseAnim != null) {
                pulseAnim.cancel();
                pulseAnim = null;
            }
            pendingPulse = 0f;
        }

        private int indexOfMode(Integer mode) {
            if (mode == null) return -1;
            for (int i = 0; i < values.length; i++) {
                if (values[i] == mode) return i;
            }
            return -1;
        }

        private int observedIndex() {
            return indexOfMode(observed);
        }

        private int activeIndex() {
            if (pending && pendingTarget != null) {
                int idx = indexOfMode(pendingTarget);
                if (idx >= 0) return idx;
            }
            return observedIndex();
        }

        @Override float observedPosition() {
            int index = activeIndex();
            return index >= 0 ? index : position;
        }

        @Override protected void onMeasure(int ws, int hs) {
            setMeasuredDimension(resolveSize((int) dp(360), ws), resolveSize((int) dp(76), hs));
        }

        private HaloIcons.Kind iconForMode(int mode) {
            if (mode == EarbudCommands.MODE_ANC) return HaloIcons.Kind.ANC;
            if (mode == EarbudCommands.MODE_TRANSPARENCY) return HaloIcons.Kind.TRANSPARENCY;
            if (mode == EarbudCommands.MODE_ADAPTIVE) return HaloIcons.Kind.ADAPTIVE;
            return HaloIcons.Kind.OFF;
        }

        private int activeIconColor(int mode) {
            if (mode == EarbudCommands.MODE_ANC) return t.modeAnc;
            if (mode == EarbudCommands.MODE_TRANSPARENCY) return t.modeTransparency;
            if (mode == EarbudCommands.MODE_ADAPTIVE) return t.accent;
            return t.ink;
        }

        @Override protected void onDraw(Canvas c) {
            float width = getWidth();
            float height = getHeight();
            if (width <= 0f || height <= 0f) return;
            float inset = dp(5f);
            float innerW = Math.max(1f, width - inset * 2f);
            float segment = innerW / values.length;

            pill(c, 0f, 0f, width, height, track);

            int activeIdx = activeIndex();
            boolean hasThumb = (activeIdx >= 0) || dragging;
            float thumbPos = Math.max(0f, Math.min(values.length - 1, position));
            if (hasThumb) {
                float x = inset + thumbPos * segment;
                int stroke = pending ? accent : thumbBorder;
                float strokeW = pending ? 1.5f : 0.8f;
                if (pending && pendingPulse > 0.01f) {
                    paint.setColor(UiTheme.withAlpha(accent, Math.round(52f * pendingPulse)));
                    paint.setStyle(Paint.Style.STROKE);
                    paint.setStrokeWidth(dp(4f * pendingPulse));
                    rect.set(x, inset, x + segment, height - inset);
                    float r = rect.height() / 2f;
                    c.drawRoundRect(rect, r, r, paint);
                    paint.setStyle(Paint.Style.FILL);
                }
                thumbSurface(c, x, inset, x + segment, height - inset, thumb, stroke, strokeW);
            }

            for (int i = 0; i < values.length; i++) {
                float center = inset + segment * (i + 0.5f);
                boolean selected = hasThumb && Math.abs(thumbPos - i) < 0.5f;
                int iconColor = selected ? activeIconColor(values[i]) : mutedInk;
                int textColor = selected ? ink : mutedInk;
                float iconSize = dp(selected ? 25f : 23f);

                HaloIcons.drawIcon(c, iconForMode(values[i]), center, dp(28f), iconSize, iconColor, 1.85f);

                paint.setColor(textColor);
                paint.setStyle(Paint.Style.FILL);
                paint.setTextAlign(Paint.Align.CENTER);
                paint.setTextSize(dp(12f));
                paint.setTypeface(selected ? t.font(650) : Typeface.DEFAULT);
                c.drawText(names[i], center, dp(57f), paint);
            }
            paint.setTypeface(Typeface.DEFAULT);
            focusRing(c);
        }

        private void submit(int index) {
            if (!isEnabled()) return;
            index = Math.max(0, Math.min(values.length - 1, index));
            int chosen = values[index];
            if (observed == null || chosen != observed) {
                pendingTarget = chosen;
                tickHaptic();
                animateTo(index, UiTheme.DUR_EMPH, true);
                listener.changed(chosen);
            } else {
                animateTo(observedPosition(), UiTheme.DUR_BASE, true);
            }
            sendAccessibilityEvent(AccessibilityEvent.TYPE_VIEW_CLICKED);
        }

        @Override public boolean onTouchEvent(MotionEvent e) {
            if (!begin(e)) return false;
            if (e.getActionMasked() == MotionEvent.ACTION_MOVE) {
                position = Math.max(0f, Math.min(values.length - 1, e.getX() / Math.max(1f, getWidth()) * values.length - 0.5f));
                invalidate();
            }
            if (e.getActionMasked() == MotionEvent.ACTION_UP) {
                dragging = false;
                setPressed(false);
                performClick();
                submit(EarbudUiPolicy.nearestSegment(e.getX(), getWidth(), values.length));
            }
            if (e.getActionMasked() == MotionEvent.ACTION_CANCEL) cancelTouch();
            return true;
        }

        @Override public boolean onKeyDown(int key, KeyEvent e) {
            if (key == KeyEvent.KEYCODE_DPAD_LEFT || key == KeyEvent.KEYCODE_DPAD_RIGHT) {
                submit(EarbudUiPolicy.arrowTarget(observedIndex(), values.length, key == KeyEvent.KEYCODE_DPAD_LEFT));
                return true;
            }
            return super.onKeyDown(key, e);
        }

        @Override public void onInitializeAccessibilityNodeInfo(AccessibilityNodeInfo n) {
            super.onInitializeAccessibilityNodeInfo(n);
            n.setClassName("android.widget.SeekBar");
            int index = observedIndex();
            if (index >= 0) {
                n.setRangeInfo(AccessibilityNodeInfo.RangeInfo.obtain(
                        AccessibilityNodeInfo.RangeInfo.RANGE_TYPE_INT, 0, values.length - 1, index));
            }
            if (isEnabled()) {
                for (int i = 0; i < names.length; i++) {
                    n.addAction(new AccessibilityNodeInfo.AccessibilityAction(0x01000000 + i, "切换到" + names[i]));
                }
            }
        }

        @Override public boolean performAccessibilityAction(int action, Bundle args) {
            if (action >= 0x01000000 && action < 0x01000000 + values.length && isEnabled()) {
                submit(action - 0x01000000);
                return true;
            }
            return super.performAccessibilityAction(action, args);
        }

        @Override protected void onAttachedToWindow() {
            super.onAttachedToWindow();
            syncPulse();
        }

        @Override protected void onDetachedFromWindow() {
            stopPulse();
            super.onDetachedFromWindow();
        }
    }

    static final class VolumeSlider extends Control {
        private int current, max = 1;

        VolumeSlider(Context c, boolean dark, Change change) {
            super(c, dark);
            listener = change;
            setContentDescription("媒体音量");
        }

        void bind(int value, int maximum, boolean enabled) {
            current = value;
            max = Math.max(1, maximum);
            setEnabled(enabled);
            setAlpha(enabled ? 1f : 0.45f);
            setStateDescription(Math.round(100f * current / max) + "%");
            bindPosition(observedPosition());
        }

        @Override float observedPosition() { return (float) current / max; }

        @Override protected void onMeasure(int ws, int hs) {
            setMeasuredDimension(resolveSize((int) dp(320), ws), resolveSize((int) dp(48), hs));
        }

        @Override protected void onDraw(Canvas c) {
            float pad = dp(16);
            float usable = Math.max(1f, getWidth() - pad * 2f);
            float x = pad + Math.max(0f, Math.min(1f, position)) * usable;
            float y = getHeight() / 2f;
            float halfTrack = dp(4);
            pill(c, pad, y - halfTrack, getWidth() - pad, y + halfTrack, track);
            if (x > pad + halfTrack) {
                pill(c, pad, y - halfTrack, x, y + halfTrack, accent);
            }
            float knobR = dp(13);
            thumbSurface(c, x - knobR, y - knobR, x + knobR, y + knobR, Color.WHITE, dark ? 0x24000000 : 0x16000000, 0.7f);
            focusRing(c);
        }

        private void submit(int value) {
            if (!isEnabled()) return;
            listener.changed(Math.max(0, Math.min(max, value)));
            sendAccessibilityEvent(AccessibilityEvent.TYPE_VIEW_SELECTED);
        }

        @Override public boolean onTouchEvent(MotionEvent e) {
            if (!begin(e)) return false;
            float pad = dp(16);
            if (e.getActionMasked() == MotionEvent.ACTION_MOVE || e.getActionMasked() == MotionEvent.ACTION_UP) {
                position = Math.max(0f, Math.min(1f, (e.getX() - pad) / Math.max(1f, getWidth() - pad * 2f)));
                invalidate();
            }
            if (e.getActionMasked() == MotionEvent.ACTION_UP) {
                dragging = false;
                setPressed(false);
                performClick();
                submit(Math.round(position * max));
                animateTo(position);
            }
            if (e.getActionMasked() == MotionEvent.ACTION_CANCEL) cancelTouch();
            return true;
        }

        @Override public boolean onKeyDown(int key, KeyEvent e) {
            if (key == KeyEvent.KEYCODE_DPAD_LEFT || key == KeyEvent.KEYCODE_DPAD_RIGHT) {
                submit(current + (key == KeyEvent.KEYCODE_DPAD_LEFT ? -1 : 1));
                return true;
            }
            return super.onKeyDown(key, e);
        }

        @Override public void onInitializeAccessibilityNodeInfo(AccessibilityNodeInfo n) {
            super.onInitializeAccessibilityNodeInfo(n);
            n.setClassName("android.widget.SeekBar");
            n.setRangeInfo(AccessibilityNodeInfo.RangeInfo.obtain(AccessibilityNodeInfo.RangeInfo.RANGE_TYPE_INT, 0, max, current));
            if (isEnabled()) {
                n.addAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_SET_PROGRESS);
                n.addAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_FORWARD);
                n.addAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_BACKWARD);
            }
        }

        @Override public boolean performAccessibilityAction(int action, Bundle args) {
            if (isEnabled()) {
                if (action == AccessibilityNodeInfo.AccessibilityAction.ACTION_SET_PROGRESS.getId() && args != null) {
                    submit(Math.round(args.getFloat(AccessibilityNodeInfo.ACTION_ARGUMENT_PROGRESS_VALUE)));
                    return true;
                }
                if (action == AccessibilityNodeInfo.ACTION_SCROLL_FORWARD
                        || action == AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD) {
                    submit(current + (action == AccessibilityNodeInfo.ACTION_SCROLL_FORWARD ? 1 : -1));
                    return true;
                }
            }
            return super.performAccessibilityAction(action, args);
        }
    }
}
