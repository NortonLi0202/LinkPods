package local.airpods.handoffprobe;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.DashPathEffect;
import android.graphics.Matrix;
import android.graphics.Paint;
import android.graphics.RadialGradient;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.SweepGradient;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.view.animation.AccelerateDecelerateInterpolator;
import android.view.animation.LinearInterpolator;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

/** Custom Halo animated components: AuraView, BatteryRingView, AudioBridgeView, FeatureTileView, NoticePillView. */
final class HaloViews {
    private HaloViews() {}

    // ---------------------------------------------------------------- AuraView

    /** Soft radial halo reflecting current listening mode and connection activity. */
    static final class AuraView extends View {
        static final int MODE_NONE = 0;
        static final int MODE_OFF = 1;
        static final int MODE_ANC = 2;
        static final int MODE_TRANSPARENCY = 3;
        static final int MODE_ADAPTIVE = 4;

        private final UiTheme t;
        private final Paint radialPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint adaptivePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint maskPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint sweepPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Matrix matrix = new Matrix();
        private final RectF rect = new RectF();

        private int mode = MODE_NONE;
        private boolean busy;
        private int currentColor;
        private int targetColor;
        private float currentAlpha;
        private float targetAlpha;
        private float adaptiveMix;
        private float breathScale = 1f;
        private float spinAngle;

        private ValueAnimator colorAnim;
        private ValueAnimator breathAnim;
        private ValueAnimator spinAnim;

        AuraView(Context context, UiTheme theme) {
            super(context);
            t = theme;
            currentColor = t.modeOff;
            targetColor = t.modeOff;
            currentAlpha = 0.20f;
            targetAlpha = 0.20f;
            sweepPaint.setStyle(Paint.Style.STROKE);
            sweepPaint.setStrokeCap(Paint.Cap.ROUND);
            setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
        }

        void bind(int listeningMode, boolean connecting) {
            int nextMode = listeningMode;
            boolean modeChanged = nextMode != mode;
            boolean busyChanged = connecting != busy;
            mode = nextMode;
            busy = connecting;

            int nextColor = modeColor(nextMode);
            float nextAlpha = (nextMode == MODE_NONE || nextMode == MODE_OFF)
                    ? 0.22f : (t.dark ? 0.50f : 0.38f);
            float nextAdaptive = nextMode == MODE_ADAPTIVE ? 1f : 0f;

            if (modeChanged || nextColor != targetColor || Math.abs(nextAlpha - targetAlpha) > 0.01f) {
                animatePalette(nextColor, nextAlpha, nextAdaptive);
            }
            if (modeChanged || busyChanged) {
                syncLoops();
            }
        }

        private int modeColor(int m) {
            if (m == MODE_ANC) return t.modeAnc;
            if (m == MODE_TRANSPARENCY) return t.modeTransparency;
            if (m == MODE_ADAPTIVE) return t.accent;
            return t.modeOff;
        }

        private void animatePalette(int nextColor, float nextAlpha, float nextAdaptive) {
            if (colorAnim != null) colorAnim.cancel();
            targetColor = nextColor;
            targetAlpha = nextAlpha;
            if (!ValueAnimator.areAnimatorsEnabled() || !isLaidOut()) {
                currentColor = nextColor;
                currentAlpha = nextAlpha;
                adaptiveMix = nextAdaptive;
                invalidate();
                return;
            }
            int fromColor = currentColor;
            float fromAlpha = currentAlpha;
            float fromAdapt = adaptiveMix;
            colorAnim = ValueAnimator.ofFloat(0f, 1f);
            colorAnim.setDuration(UiTheme.DUR_SLOW);
            colorAnim.setInterpolator(UiTheme.EASE_STANDARD);
            colorAnim.addUpdateListener(a -> {
                float f = (Float) a.getAnimatedValue();
                currentColor = UiTheme.blend(fromColor, nextColor, f);
                currentAlpha = fromAlpha + (nextAlpha - fromAlpha) * f;
                adaptiveMix = fromAdapt + (nextAdaptive - fromAdapt) * f;
                invalidate();
            });
            colorAnim.start();
        }

        private void syncLoops() {
            boolean animOk = ValueAnimator.areAnimatorsEnabled() && isAttachedToWindow();
            if (animOk && mode != MODE_NONE) {
                if (breathAnim == null) {
                    breathAnim = ValueAnimator.ofFloat(1f, 1.055f);
                    breathAnim.setDuration(2000);
                    breathAnim.setRepeatMode(ValueAnimator.REVERSE);
                    breathAnim.setRepeatCount(ValueAnimator.INFINITE);
                    breathAnim.setInterpolator(new AccelerateDecelerateInterpolator());
                    breathAnim.addUpdateListener(a -> {
                        breathScale = (Float) a.getAnimatedValue();
                        invalidate();
                    });
                    breathAnim.start();
                }
            } else {
                stopBreath();
                breathScale = 1f;
            }

            if (animOk && busy) {
                if (spinAnim == null) {
                    spinAnim = ValueAnimator.ofFloat(0f, 360f);
                    spinAnim.setDuration(2400);
                    spinAnim.setRepeatCount(ValueAnimator.INFINITE);
                    spinAnim.setInterpolator(new LinearInterpolator());
                    spinAnim.addUpdateListener(a -> {
                        spinAngle = (Float) a.getAnimatedValue();
                        invalidate();
                    });
                    spinAnim.start();
                }
            } else {
                stopSpin();
            }
            invalidate();
        }

        private void stopBreath() {
            if (breathAnim != null) {
                breathAnim.cancel();
                breathAnim = null;
            }
        }

        private void stopSpin() {
            if (spinAnim != null) {
                spinAnim.cancel();
                spinAnim = null;
            }
        }

        @Override protected void onAttachedToWindow() {
            super.onAttachedToWindow();
            syncLoops();
        }

        @Override protected void onDetachedFromWindow() {
            if (colorAnim != null) colorAnim.cancel();
            stopBreath();
            stopSpin();
            super.onDetachedFromWindow();
        }

        @Override protected void onDraw(Canvas c) {
            float w = getWidth(), h = getHeight();
            if (w <= 0f || h <= 0f) return;
            float cx = w / 2f;
            float cy = h * 0.48f;
            float radius = Math.min(w, h) * 0.48f * breathScale;

            int coreAlpha = Math.round(255f * currentAlpha);
            int midAlpha = Math.round(coreAlpha * 0.52f);
            radialPaint.setShader(new RadialGradient(
                    cx, cy, radius,
                    new int[]{
                            UiTheme.withAlpha(currentColor, coreAlpha),
                            UiTheme.withAlpha(currentColor, midAlpha),
                            Color.TRANSPARENT
                    },
                    new float[]{0f, 0.48f, 1f},
                    Shader.TileMode.CLAMP));
            c.drawCircle(cx, cy, radius, radialPaint);

            if (adaptiveMix > 0.01f) {
                int mixA = Math.round(coreAlpha * adaptiveMix * 0.72f);
                // Dual-tone soft aura for Adaptive mode (left indigo, right cyan).
                float offset = radius * 0.24f;
                adaptivePaint.setShader(new RadialGradient(
                        cx - offset, cy, radius * 0.82f,
                        new int[]{UiTheme.withAlpha(t.modeAnc, mixA), Color.TRANSPARENT},
                        new float[]{0f, 1f},
                        Shader.TileMode.CLAMP));
                c.drawCircle(cx - offset, cy, radius * 0.82f, adaptivePaint);

                maskPaint.setShader(new RadialGradient(
                        cx + offset, cy, radius * 0.82f,
                        new int[]{UiTheme.withAlpha(t.modeTransparency, mixA), Color.TRANSPARENT},
                        new float[]{0f, 1f},
                        Shader.TileMode.CLAMP));
                c.drawCircle(cx + offset, cy, radius * 0.82f, maskPaint);
            }

            if (busy) {
                float ringR = radius * 0.62f;
                sweepPaint.setStrokeWidth(t.dpf(3f));
                SweepGradient sg = new SweepGradient(
                        cx, cy,
                        new int[]{Color.TRANSPARENT, Color.TRANSPARENT, UiTheme.withAlpha(t.accent, 210), Color.TRANSPARENT},
                        new float[]{0f, 0.55f, 0.86f, 1f});
                matrix.setRotate(spinAngle, cx, cy);
                sg.setLocalMatrix(matrix);
                sweepPaint.setShader(sg);
                rect.set(cx - ringR, cy - ringR, cx + ringR, cy + ringR);
                c.drawArc(rect, 0f, 360f, false, sweepPaint);
            }
        }
    }

    // ---------------------------------------------------------------- BatteryRingView

    /** 56dp circular battery gauge with centered earbud/case vector icon and animated sweep. */
    static final class BatteryRingView extends View {
        private final UiTheme t;
        private final HaloIcons.Kind icon;
        private final Paint trackPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint fillPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF arcRect = new RectF();
        private float currentProgress;
        private float targetProgress;
        private int ringColor;
        private ValueAnimator sweepAnim;

        BatteryRingView(Context context, UiTheme theme, HaloIcons.Kind icon) {
            super(context);
            t = theme;
            this.icon = icon;
            ringColor = t.ink3;
            trackPaint.setStyle(Paint.Style.STROKE);
            trackPaint.setColor(t.ringTrack);
            trackPaint.setStrokeCap(Paint.Cap.ROUND);
            fillPaint.setStyle(Paint.Style.STROKE);
            fillPaint.setStrokeCap(Paint.Cap.ROUND);
            setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
        }

        void bind(Integer percent, int color) {
            ringColor = color;
            float next = percent == null ? 0f : Math.max(0f, Math.min(100, percent)) / 100f;
            if (Math.abs(next - targetProgress) < 0.005f) {
                invalidate();
                return;
            }
            targetProgress = next;
            if (sweepAnim != null) sweepAnim.cancel();
            if (!ValueAnimator.areAnimatorsEnabled() || !isLaidOut()) {
                currentProgress = next;
                invalidate();
                return;
            }
            sweepAnim = ValueAnimator.ofFloat(currentProgress, next);
            sweepAnim.setDuration(600);
            sweepAnim.setInterpolator(UiTheme.EASE_DECEL);
            sweepAnim.addUpdateListener(a -> {
                currentProgress = (Float) a.getAnimatedValue();
                invalidate();
            });
            sweepAnim.start();
        }

        @Override protected void onMeasure(int ws, int hs) {
            int s = t.dp(56);
            setMeasuredDimension(resolveSize(s, ws), resolveSize(s, hs));
        }

        @Override protected void onDraw(Canvas c) {
            float size = Math.min(getWidth(), getHeight());
            float stroke = t.dpf(5f);
            float inset = stroke / 2f + t.dpf(1f);
            float ox = (getWidth() - size) / 2f;
            float oy = (getHeight() - size) / 2f;
            trackPaint.setStrokeWidth(stroke);
            fillPaint.setStrokeWidth(stroke);
            fillPaint.setColor(ringColor);
            arcRect.set(ox + inset, oy + inset, ox + size - inset, oy + size - inset);
            c.drawArc(arcRect, 0f, 360f, false, trackPaint);
            if (currentProgress > 0.004f) {
                float sweep = Math.max(6f, 360f * currentProgress);
                c.drawArc(arcRect, -90f, sweep, false, fillPaint);
            }
            HaloIcons.drawIcon(c, icon, getWidth() / 2f, getHeight() / 2f, t.dpf(20f), t.muted, 1.7f);
        }

        @Override protected void onDetachedFromWindow() {
            if (sweepAnim != null) sweepAnim.cancel();
            super.onDetachedFromWindow();
        }
    }

    // ---------------------------------------------------------------- AudioBridgeView

    /** Visual audio routing bridge showing AirPods token moving between local device and other devices. */
    static final class AudioBridgeView extends View {
        static final int OWNER_UNKNOWN = 0;
        static final int OWNER_HERE = 1;
        static final int OWNER_REMOTE = 2;

        private final UiTheme t;
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint dashPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint labelPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF rect = new RectF();

        private int owner = OWNER_UNKNOWN;
        private boolean moving;
        private float tokenFrac = 0.5f;
        private float hopLift;
        private float dashPhase;

        private ValueAnimator travelAnim;
        private ValueAnimator dashAnim;

        AudioBridgeView(Context context, UiTheme theme) {
            super(context);
            t = theme;
            dashPaint.setStyle(Paint.Style.STROKE);
            dashPaint.setStrokeWidth(t.dpf(2f));
            dashPaint.setColor(UiTheme.withAlpha(t.ink3, 155));
            dashPaint.setStrokeCap(Paint.Cap.ROUND);
            labelPaint.setTextAlign(Paint.Align.CENTER);
            labelPaint.setTextSize(t.dpf(12f));
            labelPaint.setColor(t.muted);
            setLayerType(LAYER_TYPE_SOFTWARE, null);
            setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_YES);
            setContentDescription("声音去向");
        }

        void bind(int nextOwner, boolean inFlight) {
            boolean ownerChanged = nextOwner != owner;
            owner = nextOwner;
            moving = inFlight;

            String desc = nextOwner == OWNER_HERE ? "声音在本机"
                    : nextOwner == OWNER_REMOTE ? "声音在其他设备" : "未确认声音去向";
            setStateDescription(inFlight ? desc + "，切换中" : desc);

            float target = nextOwner == OWNER_HERE ? 0f : nextOwner == OWNER_REMOTE ? 1f : 0.5f;
            if (ownerChanged) {
                animateTokenTo(target);
            } else if (travelAnim == null || !travelAnim.isRunning()) {
                tokenFrac = target;
                hopLift = 0f;
            }
            syncDash();
            invalidate();
        }

        private void animateTokenTo(float target) {
            if (travelAnim != null) travelAnim.cancel();
            if (!ValueAnimator.areAnimatorsEnabled() || !isLaidOut()) {
                tokenFrac = target;
                hopLift = 0f;
                invalidate();
                return;
            }
            float start = tokenFrac;
            travelAnim = ValueAnimator.ofFloat(0f, 1f);
            travelAnim.setDuration(UiTheme.DUR_TRAVEL);
            travelAnim.setInterpolator(UiTheme.EASE_DECEL);
            travelAnim.addUpdateListener(a -> {
                float f = (Float) a.getAnimatedValue();
                tokenFrac = start + (target - start) * f;
                hopLift = (float) Math.sin(Math.PI * f);
                invalidate();
            });
            travelAnim.start();
        }

        private void syncDash() {
            if (moving && ValueAnimator.areAnimatorsEnabled() && isAttachedToWindow()) {
                if (dashAnim == null) {
                    dashAnim = ValueAnimator.ofFloat(0f, t.dpf(12f));
                    dashAnim.setDuration(600);
                    dashAnim.setRepeatCount(ValueAnimator.INFINITE);
                    dashAnim.setInterpolator(new LinearInterpolator());
                    dashAnim.addUpdateListener(a -> {
                        dashPhase = (Float) a.getAnimatedValue();
                        invalidate();
                    });
                    dashAnim.start();
                }
            } else if (dashAnim != null) {
                dashAnim.cancel();
                dashAnim = null;
            }
        }

        @Override protected void onMeasure(int ws, int hs) {
            setMeasuredDimension(resolveSize(t.dp(320), ws), resolveSize(t.dp(84), hs));
        }

        @Override protected void onDraw(Canvas c) {
            float w = getWidth();
            if (w <= 0f) return;
            float nodeW = t.dpf(56f);
            float disc = t.dpf(52f);
            float discR = t.dpf(18f);
            float top = t.dpf(6f);
            float cy = top + disc / 2f;

            float leftCx = nodeW / 2f;
            float rightCx = w - nodeW / 2f;
            float trackStart = leftCx + disc / 2f + t.dpf(6f);
            float trackEnd = rightCx - disc / 2f - t.dpf(6f);

            // Dashed track
            float dir = owner == OWNER_REMOTE ? -dashPhase : dashPhase;
            dashPaint.setPathEffect(new DashPathEffect(new float[]{t.dpf(6f), t.dpf(6f)}, dir));
            c.drawLine(trackStart, cy, trackEnd, cy, dashPaint);

            // Left node ("本机")
            drawNode(c, leftCx, top, disc, discR, HaloIcons.Kind.TABLET, "本机", owner == OWNER_HERE, true);
            // Right node ("其他设备")
            drawNode(c, rightCx, top, disc, discR, HaloIcons.Kind.REMOTE, "其他设备", owner == OWNER_REMOTE, false);

            // Floating AirPods token
            float tokenR = t.dpf(20f);
            float pad = t.dpf(24f);
            float minX = Math.min(trackStart + pad, (trackStart + trackEnd) / 2f);
            float maxX = Math.max(trackEnd - pad, (trackStart + trackEnd) / 2f);
            float tx = minX + (maxX - minX) * tokenFrac;
            float ty = cy - hopLift * t.dpf(14f);
            float scale = 1f + hopLift * 0.08f;

            boolean known = owner != OWNER_UNKNOWN;
            int tokenBg = known ? t.accent : t.surfaceSubtle;
            int tokenFg = known ? t.accentInk : t.muted;

            paint.setStyle(Paint.Style.FILL);
            paint.setColor(tokenBg);
            if (known) {
                paint.setShadowLayer(t.dpf(10f), 0f, t.dpf(4f), UiTheme.withAlpha(t.accent, 105));
            }
            c.drawCircle(tx, ty, tokenR * scale, paint);
            paint.clearShadowLayer();

            HaloIcons.drawIcon(c, HaloIcons.Kind.BUDS, tx, ty, t.dpf(20f) * scale, tokenFg, 1.85f);
        }

        private void drawNode(Canvas c, float cx, float top, float disc, float radius,
                              HaloIcons.Kind icon, String label, boolean active, boolean local) {
            float half = disc / 2f;
            rect.set(cx - half, top, cx + half, top + disc);
            int bg = active && local ? t.accentTint : t.surfaceSubtle;
            int fg = active ? (local ? t.accent : t.ink) : t.muted;
            paint.setStyle(Paint.Style.FILL);
            paint.setColor(bg);
            c.drawRoundRect(rect, radius, radius, paint);
            if (active) {
                paint.setStyle(Paint.Style.STROKE);
                paint.setStrokeWidth(t.dpf(2f));
                paint.setColor(local ? t.accent : t.ink3);
                float inset = t.dpf(1f);
                rect.inset(inset, inset);
                c.drawRoundRect(rect, radius - inset, radius - inset, paint);
                paint.setStyle(Paint.Style.FILL);
            }
            HaloIcons.drawIcon(c, icon, cx, top + half, t.dpf(24f), fg, 1.8f);
            labelPaint.setColor(active ? t.ink : t.muted);
            c.drawText(label, cx, top + disc + t.dpf(18f), labelPaint);
        }

        @Override protected void onAttachedToWindow() {
            super.onAttachedToWindow();
            syncDash();
        }

        @Override protected void onDetachedFromWindow() {
            if (travelAnim != null) travelAnim.cancel();
            if (dashAnim != null) {
                dashAnim.cancel();
                dashAnim = null;
            }
            super.onDetachedFromWindow();
        }
    }

    // ---------------------------------------------------------------- FeatureTileView

    /** Tactile 2x2 feature toggle tile with rotating sweep border glow while awaiting earbud confirmation. */
    static final class FeatureTileView extends LinearLayout {
        private final UiTheme t;
        private final FrameLayout iconBadge;
        private final HaloIcons.IconDrawable iconDrawable;
        private final TextView titleView;
        private final TextView statusView;
        private final Paint glowPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Matrix glowMatrix = new Matrix();
        private final RectF glowRect = new RectF();
        private final boolean navigationTile;

        private boolean on;
        private boolean pending;
        private float glowAngle;
        private ValueAnimator glowAnim;

        FeatureTileView(Context context, UiTheme theme, HaloIcons.Kind icon, String title,
                        boolean isNavigationTile, Runnable onClick) {
            super(context);
            t = theme;
            navigationTile = isNavigationTile;
            setOrientation(VERTICAL);
            setPadding(t.dp(14), t.dp(14), t.dp(14), t.dp(14));
            setMinimumHeight(t.dp(98));
            setWillNotDraw(false);
            setClipToOutline(true);

            iconBadge = new FrameLayout(context);
            iconDrawable = HaloIcons.of(icon, t.muted, 1.85f);
            ImageView iv = new ImageView(context);
            iv.setImageDrawable(iconDrawable);
            FrameLayout.LayoutParams ivp = new FrameLayout.LayoutParams(t.dp(22), t.dp(22), Gravity.CENTER);
            iconBadge.addView(iv, ivp);
            addView(iconBadge, new LayoutParams(t.dp(38), t.dp(38)));

            View spacer = new View(context);
            addView(spacer, new LayoutParams(-1, 0, 1f));

            titleView = new TextView(context);
            titleView.setText(title);
            titleView.setTextSize(15f);
            titleView.setTextColor(t.ink);
            titleView.setTypeface(t.font(620));
            titleView.setMaxLines(1);
            titleView.setEllipsize(TextUtils.TruncateAt.END);
            LayoutParams tp = new LayoutParams(-1, -2);
            tp.topMargin = t.dp(10);
            addView(titleView, tp);

            statusView = new TextView(context);
            statusView.setTextSize(12f);
            statusView.setTextColor(t.muted);
            statusView.setMaxLines(1);
            statusView.setEllipsize(TextUtils.TruncateAt.END);
            LayoutParams sp = new LayoutParams(-1, -2);
            sp.topMargin = t.dp(2);
            addView(statusView, sp);

            glowPaint.setStyle(Paint.Style.STROKE);
            glowPaint.setStrokeWidth(t.dpf(1.8f));

            t.makeClickable(this, t.surface, UiTheme.TILE_RADIUS_DP, onClick);
            UiTheme.attachPressScale(this, 0.96f);

            if (navigationTile) {
                iconBadge.setBackground(null);
                statusView.setText("单耳降噪、滑动音量…");
                setContentDescription(title + "，进入更多耳机设置");
            } else {
                bindToggle(null, false, false);
            }
        }

        void bindNavigationSubtitle(String subtitle) {
            statusView.setText(subtitle);
        }

        void bindToggle(Boolean value, boolean enabled, boolean isPending) {
            on = Boolean.TRUE.equals(value);
            pending = isPending;
            setEnabled(enabled);
            setAlpha(enabled || isPending ? 1f : 0.45f);

            int cardBg = on ? t.accentTint : t.surface;
            setBackground(t.rippleBg(cardBg, UiTheme.TILE_RADIUS_DP));
            iconBadge.setBackground(t.oval(on ? t.accent : t.surfaceSubtle));
            iconDrawable.setTintColor(on ? t.accentInk : t.muted);

            String label;
            int statusColor;
            if (isPending) {
                label = "等待耳机确认";
                statusColor = t.warn;
            } else if (value == null) {
                label = "未连接";
                statusColor = t.muted;
            } else if (on) {
                label = "已开启";
                statusColor = t.accent;
            } else {
                label = "已关闭";
                statusColor = t.muted;
            }
            statusView.setText(label);
            statusView.setTextColor(statusColor);
            setContentDescription(titleView.getText() + "，" + label);

            syncGlow();
            invalidate();
        }

        private void syncGlow() {
            if (pending && ValueAnimator.areAnimatorsEnabled() && isAttachedToWindow()) {
                if (glowAnim == null) {
                    glowAnim = ValueAnimator.ofFloat(0f, 360f);
                    glowAnim.setDuration(1200);
                    glowAnim.setRepeatCount(ValueAnimator.INFINITE);
                    glowAnim.setInterpolator(new LinearInterpolator());
                    glowAnim.addUpdateListener(a -> {
                        glowAngle = (Float) a.getAnimatedValue();
                        invalidate();
                    });
                    glowAnim.start();
                }
            } else if (glowAnim != null) {
                glowAnim.cancel();
                glowAnim = null;
            }
        }

        @Override public void draw(Canvas canvas) {
            super.draw(canvas);
            if (!pending) return;
            float w = getWidth(), h = getHeight();
            if (w <= 0f || h <= 0f) return;
            float inset = t.dpf(1f);
            glowRect.set(inset, inset, w - inset, h - inset);
            SweepGradient sg = new SweepGradient(
                    w / 2f, h / 2f,
                    new int[]{Color.TRANSPARENT, Color.TRANSPARENT, t.accent, Color.TRANSPARENT},
                    new float[]{0f, 0.62f, 0.92f, 1f});
            glowMatrix.setRotate(glowAngle, w / 2f, h / 2f);
            sg.setLocalMatrix(glowMatrix);
            glowPaint.setShader(sg);
            float r = t.dpf(UiTheme.TILE_RADIUS_DP) - inset;
            canvas.drawRoundRect(glowRect, r, r, glowPaint);
        }

        @Override protected void onAttachedToWindow() {
            super.onAttachedToWindow();
            syncGlow();
        }

        @Override protected void onDetachedFromWindow() {
            if (glowAnim != null) {
                glowAnim.cancel();
                glowAnim = null;
            }
            super.onDetachedFromWindow();
        }
    }

    // ---------------------------------------------------------------- NoticePillView

    /** Floating bottom pill confirmation that replaces Toast inside the app. */
    static final class NoticePillView extends LinearLayout {
        private final UiTheme t;
        private final TextView label;
        private final Runnable hideTask = this::hide;

        NoticePillView(Context context, UiTheme theme) {
            super(context);
            t = theme;
            setOrientation(HORIZONTAL);
            setGravity(Gravity.CENTER_VERTICAL);
            setPadding(t.dp(18), t.dp(12), t.dp(20), t.dp(12));
            setBackground(t.rounded(t.ink, UiTheme.PILL_RADIUS_DP));
            setElevation(t.dpf(8f));
            setVisibility(GONE);
            setAlpha(0f);
            setTranslationY(t.dpf(72f));

            ImageView check = new ImageView(context);
            check.setImageDrawable(HaloIcons.of(HaloIcons.Kind.CHECK, t.bg, 2.2f));
            LayoutParams ip = new LayoutParams(t.dp(18), t.dp(18));
            ip.rightMargin = t.dp(8);
            addView(check, ip);

            label = new TextView(context);
            label.setTextSize(14f);
            label.setTextColor(t.bg);
            label.setTypeface(t.font(560));
            label.setMaxLines(2);
            addView(label);
        }

        void show(String text) {
            if (text == null || text.trim().isEmpty()) return;
            removeCallbacks(hideTask);
            label.setText(text);
            setVisibility(VISIBLE);
            announceForAccessibility(text);
            if (!ValueAnimator.areAnimatorsEnabled()) {
                setAlpha(1f);
                setTranslationY(0f);
            } else {
                animate().cancel();
                animate().alpha(1f).translationY(0f)
                        .setDuration(UiTheme.DUR_EMPH).setInterpolator(UiTheme.EASE_SPRING).start();
            }
            postDelayed(hideTask, 2400);
        }

        void hide() {
            removeCallbacks(hideTask);
            if (getVisibility() != VISIBLE) return;
            if (!ValueAnimator.areAnimatorsEnabled()) {
                setVisibility(GONE);
                setAlpha(0f);
                setTranslationY(t.dpf(72f));
                return;
            }
            animate().cancel();
            animate().alpha(0f).translationY(t.dpf(72f))
                    .setDuration(UiTheme.DUR_BASE).setInterpolator(UiTheme.EASE_ACCEL)
                    .withEndAction(() -> setVisibility(GONE)).start();
        }
    }

    // ---------------------------------------------------------------- OhoGestureDiagramView

    /** Animated edge-swipe illustration for the Samsung One Hand Operation+ tutorial. */
    static final class OhoGestureDiagramView extends View {
        private final UiTheme t;
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint stroke = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint textPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF rect = new RectF();
        private float phase;
        private ValueAnimator anim;

        OhoGestureDiagramView(Context context, UiTheme theme) {
            super(context);
            t = theme;
            stroke.setStyle(Paint.Style.STROKE);
            stroke.setStrokeCap(Paint.Cap.ROUND);
            stroke.setStrokeJoin(Paint.Join.ROUND);
            textPaint.setTextAlign(Paint.Align.CENTER);
            setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
        }

        private void syncAnim() {
            if (ValueAnimator.areAnimatorsEnabled() && isAttachedToWindow()) {
                if (anim == null) {
                    anim = ValueAnimator.ofFloat(0f, 1f);
                    anim.setDuration(2600);
                    anim.setRepeatCount(ValueAnimator.INFINITE);
                    anim.setInterpolator(new AccelerateDecelerateInterpolator());
                    anim.addUpdateListener(a -> {
                        phase = (Float) a.getAnimatedValue();
                        invalidate();
                    });
                    anim.start();
                }
            } else if (anim != null) {
                anim.cancel();
                anim = null;
                phase = 0.65f;
            }
        }

        @Override protected void onMeasure(int ws, int hs) {
            setMeasuredDimension(resolveSize(t.dp(320), ws), resolveSize(t.dp(158), hs));
        }

        @Override protected void onAttachedToWindow() {
            super.onAttachedToWindow();
            syncAnim();
        }

        @Override protected void onDetachedFromWindow() {
            if (anim != null) {
                anim.cancel();
                anim = null;
            }
            super.onDetachedFromWindow();
        }

        @Override protected void onDraw(Canvas c) {
            float w = getWidth(), h = getHeight();
            if (w <= 0f || h <= 0f) return;

            // Background rounded Galaxy screen frame
            float screenW = Math.min(w - t.dpf(12f), t.dpf(280f));
            float screenH = h - t.dpf(12f);
            float sx = (w - screenW) / 2f;
            float sy = t.dpf(6f);

            rect.set(sx, sy, sx + screenW, sy + screenH);
            paint.setStyle(Paint.Style.FILL);
            paint.setColor(t.surfaceSubtle);
            c.drawRoundRect(rect, t.dpf(20f), t.dpf(20f), paint);

            stroke.setColor(t.divider);
            stroke.setStrokeWidth(t.dpf(1.5f));
            c.drawRoundRect(rect, t.dpf(20f), t.dpf(20f), stroke);

            // Subtle mock video/app background lines on left
            paint.setColor(UiTheme.withAlpha(t.ink3, 45));
            rect.set(sx + t.dpf(16f), sy + t.dpf(18f), sx + screenW * 0.56f, sy + t.dpf(32f));
            c.drawRoundRect(rect, t.dpf(6f), t.dpf(6f), paint);
            rect.set(sx + t.dpf(16f), sy + t.dpf(40f), sx + screenW * 0.40f, sy + t.dpf(50f));
            c.drawRoundRect(rect, t.dpf(5f), t.dpf(5f), paint);

            // Right-edge OHO+ handle bar
            float handleX = sx + screenW - t.dpf(4f);
            float handleTop = sy + screenH * 0.24f;
            float handleBot = sy + screenH * 0.78f;
            paint.setColor(t.accent);
            rect.set(handleX - t.dpf(4f), handleTop, handleX, handleBot);
            c.drawRoundRect(rect, t.dpf(2f), t.dpf(2f), paint);

            // Animated swipe path from right edge diagonally inward
            float swipeT = Math.min(1f, phase * 1.45f);
            float startX = handleX - t.dpf(6f);
            float startY = sy + screenH * 0.62f;
            float endX = sx + screenW * 0.58f;
            float endY = sy + screenH * 0.36f;
            float curX = startX + (endX - startX) * swipeT;
            float curY = startY + (endY - startY) * swipeT;

            stroke.setColor(UiTheme.withAlpha(t.accent, 190));
            stroke.setStrokeWidth(t.dpf(2.6f));
            c.drawLine(startX, startY, curX, curY, stroke);

            // Touch dot
            paint.setColor(UiTheme.withAlpha(t.accent, 65));
            c.drawCircle(curX, curY, t.dpf(11f), paint);
            paint.setColor(t.accent);
            c.drawCircle(curX, curY, t.dpf(5f), paint);

            // Floating LinkPods popup card appearing as swipe completes
            float pop = Math.max(0f, Math.min(1f, (phase - 0.32f) / 0.32f));
            if (pop > 0.02f) {
                float cardW = screenW * 0.64f;
                float cardH = t.dpf(68f);
                float cx = sx + t.dpf(16f);
                float cy = sy + screenH - cardH - t.dpf(14f) + (1f - pop) * t.dpf(10f);

                paint.setColor(UiTheme.withAlpha(t.surface, Math.round(248f * pop)));
                rect.set(cx, cy, cx + cardW, cy + cardH);
                c.drawRoundRect(rect, t.dpf(16f), t.dpf(16f), paint);

                stroke.setColor(UiTheme.withAlpha(t.accent, Math.round(130f * pop)));
                stroke.setStrokeWidth(t.dpf(1.2f));
                c.drawRoundRect(rect, t.dpf(16f), t.dpf(16f), stroke);

                textPaint.setColor(UiTheme.withAlpha(t.ink, Math.round(255f * pop)));
                textPaint.setTextSize(t.dpf(11f));
                textPaint.setTypeface(t.font(650));
                textPaint.setTextAlign(Paint.Align.LEFT);
                c.drawText("LinkPods · 降噪", cx + t.dpf(12f), cy + t.dpf(22f), textPaint);

                // Mini action pills inside popup card
                String[] pills = {"通透", "降噪", "切到本机"};
                float pw = (cardW - t.dpf(32f)) / 3f;
                for (int i = 0; i < 3; i++) {
                    float px = cx + t.dpf(10f) + i * (pw + t.dpf(6f));
                    float py = cy + t.dpf(34f);
                    paint.setColor(UiTheme.withAlpha(i == 1 ? t.accent : t.surfaceSubtle, Math.round(255f * pop)));
                    rect.set(px, py, px + pw, py + t.dpf(24f));
                    c.drawRoundRect(rect, t.dpf(10f), t.dpf(10f), paint);

                    textPaint.setTextAlign(Paint.Align.CENTER);
                    textPaint.setTextSize(t.dpf(9.5f));
                    textPaint.setColor(UiTheme.withAlpha(i == 1 ? t.accentInk : t.ink, Math.round(255f * pop)));
                    c.drawText(pills[i], px + pw / 2f, py + t.dpf(15.5f), textPaint);
                }
            }
        }
    }
}
