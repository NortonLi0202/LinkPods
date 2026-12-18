package local.airpods.handoffprobe;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.SurfaceTexture;
import android.os.Handler;
import android.os.HandlerThread;
import android.util.Log;
import android.view.GestureDetector;
import android.view.HapticFeedbackConstants;
import android.view.MotionEvent;
import android.view.TextureView;
import android.view.View;
import android.widget.OverScroller;

import java.io.IOException;

/** Transparent GLES 2.0 3D showcase with independent bud/case rotation, inertia, spring reset, and LED fade. */
final class PodModelView extends TextureView implements TextureView.SurfaceTextureListener {
    private static final float[] REST = {0f, 0f, -24f, 12f};

    private final View fallback;
    private final GestureDetector gestures;
    private final OverScroller fling;
    private final Runnable advance = this::step;
    private final float[] angles = {REST[0], REST[1], REST[2], REST[3]};
    private final float[] ledRgb = {0.43f, 0.46f, 0.52f};

    private int selected, led, lastX, lastY;
    private boolean firstFrameShown;
    private boolean playedEntrance;
    private boolean interacted;
    private Runnable onFirstDrag;
    private ValueAnimator poseAnim;
    private ValueAnimator ledAnim;
    private Worker worker;

    PodModelView(Context context, View fallback) {
        super(context);
        this.fallback = fallback;
        setOpaque(false);
        setAlpha(0f);
        setFocusable(true);
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_YES);
        setContentDescription("AirPods 3D 预览，拖动可独立旋转耳机或充电盒，点按复位");
        setSurfaceTextureListener(this);
        fling = new OverScroller(context);
        gestures = new GestureDetector(context, new GestureDetector.SimpleOnGestureListener() {
            @Override public boolean onDown(MotionEvent e) {
                cancelMotion();
                selected = e.getX() < getWidth() / 2f - .20f * unit() ? 0 : 2;
                return true;
            }

            @Override public boolean onScroll(MotionEvent first, MotionEvent now, float dx, float dy) {
                if (getParent() != null) getParent().requestDisallowInterceptTouchEvent(true);
                notifyInteracted();
                rotate(-dx, -dy);
                return true;
            }

            @Override public boolean onFling(MotionEvent first, MotionEvent end, float vx, float vy) {
                if (!ValueAnimator.areAnimatorsEnabled()) return true;
                lastX = lastY = 0;
                fling.fling(0, 0, (int) (vx * .58f), (int) (vy * .58f),
                        -getWidth() * 2, getWidth() * 2, -getHeight() * 2, getHeight() * 2);
                postOnAnimation(advance);
                return true;
            }

            @Override public boolean onSingleTapUp(MotionEvent e) {
                return performClick();
            }
        });
        gestures.setIsLongpressEnabled(false);
    }

    void setOnFirstDragListener(Runnable listener) {
        onFirstDrag = listener;
    }

    private void notifyInteracted() {
        if (!interacted) {
            interacted = true;
            if (onFirstDrag != null) onFirstDrag.run();
        }
    }

    private float unit() {
        return Math.max(1f, PodRenderer.unit(getWidth(), getHeight()));
    }

    private static float shortestDelta(float from, float to) {
        float diff = ((to - from) % 360f + 540f) % 360f - 180f;
        return diff;
    }

    private void cancelMotion() {
        removeCallbacks(advance);
        fling.forceFinished(true);
        if (poseAnim != null) {
            poseAnim.cancel();
            poseAnim = null;
        }
    }

    private void rotate(float dx, float dy) {
        float degrees = 110f / unit();
        angles[selected] = (angles[selected] + dx * degrees) % 360f;
        angles[selected + 1] = (angles[selected + 1] + dy * degrees) % 360f;
        requestFrame();
    }

    private void tickHaptic() {
        try {
            performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK);
        } catch (RuntimeException ignored) {}
    }

    @Override public boolean performClick() {
        super.performClick();
        tickHaptic();
        cancelMotion();

        boolean selMoved = Math.abs(shortestDelta(angles[selected], REST[selected])) > 1.5f
                || Math.abs(shortestDelta(angles[selected + 1], REST[selected + 1])) > 1.5f;
        boolean anyMoved = selMoved
                || Math.abs(shortestDelta(angles[0], REST[0])) > 1.5f
                || Math.abs(shortestDelta(angles[1], REST[1])) > 1.5f
                || Math.abs(shortestDelta(angles[2], REST[2])) > 1.5f
                || Math.abs(shortestDelta(angles[3], REST[3])) > 1.5f;

        if (!ValueAnimator.areAnimatorsEnabled()) {
            if (selMoved) {
                angles[selected] = REST[selected];
                angles[selected + 1] = REST[selected + 1];
            } else {
                System.arraycopy(REST, 0, angles, 0, 4);
            }
            requestFrame();
            return true;
        }

        if (selMoved) {
            animateAngles(selected, REST[selected], REST[selected + 1], 420);
        } else if (anyMoved) {
            animateAllToRest(420);
        } else {
            // Already at rest: playful subtle showcase peek & settle so tapping always feels alive.
            notifyInteracted();
            final int idx = selected;
            final float peakYaw = idx == 0 ? 18f : 14f;
            final float peakPitch = idx == 0 ? -5f : -6f;
            poseAnim = ValueAnimator.ofFloat(0f, 1f);
            poseAnim.setDuration(680);
            poseAnim.setInterpolator(UiTheme.EASE_STANDARD);
            poseAnim.addUpdateListener(a -> {
                float f = (Float) a.getAnimatedValue();
                float wave = (float) Math.sin(Math.PI * f);
                angles[idx] = REST[idx] + peakYaw * wave;
                angles[idx + 1] = REST[idx + 1] + peakPitch * wave;
                requestFrame();
            });
            poseAnim.start();
        }
        return true;
    }

    private void animateAngles(int idx, float targetYaw, float targetPitch, int durationMs) {
        final float startYaw = angles[idx];
        final float startPitch = angles[idx + 1];
        final float dYaw = shortestDelta(startYaw, targetYaw);
        final float dPitch = shortestDelta(startPitch, targetPitch);
        poseAnim = ValueAnimator.ofFloat(0f, 1f);
        poseAnim.setDuration(durationMs);
        poseAnim.setInterpolator(UiTheme.EASE_SPRING);
        poseAnim.addUpdateListener(a -> {
            float f = (Float) a.getAnimatedValue();
            angles[idx] = startYaw + dYaw * f;
            angles[idx + 1] = startPitch + dPitch * f;
            requestFrame();
        });
        poseAnim.start();
    }

    private void animateAllToRest(int durationMs) {
        final float[] start = angles.clone();
        final float[] delta = new float[4];
        for (int i = 0; i < 4; i++) delta[i] = shortestDelta(start[i], REST[i]);
        poseAnim = ValueAnimator.ofFloat(0f, 1f);
        poseAnim.setDuration(durationMs);
        poseAnim.setInterpolator(UiTheme.EASE_DECEL);
        poseAnim.addUpdateListener(a -> {
            float f = (Float) a.getAnimatedValue();
            for (int i = 0; i < 4; i++) angles[i] = start[i] + delta[i] * f;
            requestFrame();
        });
        poseAnim.start();
    }

    private void playEntranceSettle() {
        if (playedEntrance || !ValueAnimator.areAnimatorsEnabled()) return;
        playedEntrance = true;
        angles[0] = REST[0] + 18f;
        angles[1] = REST[1] - 4f;
        angles[2] = REST[2] - 18f;
        angles[3] = REST[3] + 4f;
        requestFrame();
        animateAllToRest(560);
    }

    @Override public boolean onTouchEvent(MotionEvent event) {
        return firstFrameShown && gestures.onTouchEvent(event);
    }

    private void step() {
        if (fling.computeScrollOffset()) {
            rotate(fling.getCurrX() - lastX, fling.getCurrY() - lastY);
            lastX = fling.getCurrX();
            lastY = fling.getCurrY();
            postOnAnimation(advance);
        }
    }

    private static float[] targetLedRgb(int state) {
        if (state == 2) return new float[]{0.06f, 0.84f, 0.49f};
        if (state == 1) return new float[]{1.0f, 1.0f, 1.0f};
        return new float[]{0.43f, 0.46f, 0.52f};
    }

    void setStatus(boolean ready, boolean connecting) {
        int next = ready ? 2 : connecting ? 1 : 0;
        if (led == next) return;
        led = next;
        float[] target = targetLedRgb(next);
        if (ledAnim != null) {
            ledAnim.cancel();
            ledAnim = null;
        }
        if (!ValueAnimator.areAnimatorsEnabled() || !firstFrameShown) {
            System.arraycopy(target, 0, ledRgb, 0, 3);
            requestFrame();
            return;
        }
        final float[] from = ledRgb.clone();
        ledAnim = ValueAnimator.ofFloat(0f, 1f);
        ledAnim.setDuration(280);
        ledAnim.setInterpolator(UiTheme.EASE_STANDARD);
        ledAnim.addUpdateListener(a -> {
            float f = (Float) a.getAnimatedValue();
            for (int i = 0; i < 3; i++) ledRgb[i] = from[i] + (target[i] - from[i]) * f;
            requestFrame();
        });
        ledAnim.start();
    }

    private void requestFrame() {
        if (worker == null || getWidth() == 0 || getHeight() == 0) return;
        worker.frame(getWidth(), getHeight(), angles.clone(), ledRgb.clone());
    }

    @Override public void onSurfaceTextureAvailable(SurfaceTexture texture, int w, int h) {
        worker = new Worker(texture);
        if (!playedEntrance && ValueAnimator.areAnimatorsEnabled()) {
            playEntranceSettle();
        } else {
            requestFrame();
        }
    }

    @Override public void onSurfaceTextureSizeChanged(SurfaceTexture texture, int w, int h) {
        requestFrame();
    }

    @Override public void onSurfaceTextureUpdated(SurfaceTexture texture) {
        if (worker == null || worker.failed) return;
        if (!firstFrameShown) {
            firstFrameShown = true;
            if (ValueAnimator.areAnimatorsEnabled()) {
                animate().alpha(1f).setDuration(220).setInterpolator(UiTheme.EASE_DECEL)
                        .withEndAction(() -> fallback.setVisibility(INVISIBLE)).start();
            } else {
                setAlpha(1f);
                fallback.setVisibility(INVISIBLE);
            }
        } else if (fallback.getVisibility() == VISIBLE) {
            fallback.setVisibility(INVISIBLE);
        }
    }

    @Override public boolean onSurfaceTextureDestroyed(SurfaceTexture texture) {
        cancelMotion();
        if (ledAnim != null) {
            ledAnim.cancel();
            ledAnim = null;
        }
        firstFrameShown = false;
        setAlpha(0f);
        fallback.setVisibility(VISIBLE);
        if (worker != null) {
            worker.stop();
            worker = null;
        }
        return false; // Worker releases the texture after EGL has finished using it.
    }

    @Override protected void onDetachedFromWindow() {
        cancelMotion();
        if (ledAnim != null) {
            ledAnim.cancel();
            ledAnim = null;
        }
        super.onDetachedFromWindow();
    }

    private final class Worker {
        private final HandlerThread thread = new HandlerThread("LinkPods artwork");
        private final Handler handler;
        private final SurfaceTexture texture;
        private final PodRenderer renderer = new PodRenderer();
        private volatile boolean failed;
        private Runnable pending;

        Worker(SurfaceTexture texture) {
            this.texture = texture;
            thread.start();
            handler = new Handler(thread.getLooper());
            handler.post(() -> {
                try {
                    renderer.open(getContext().getApplicationContext(), texture);
                } catch (IOException | RuntimeException e) {
                    fail(e);
                }
            });
        }

        void frame(int w, int h, float[] a, float[] rgb) {
            if (failed) return;
            // Drop queued intermediate poses if rendering falls behind touch input.
            if (pending != null) handler.removeCallbacks(pending);
            pending = () -> {
                if (failed) return;
                try {
                    renderer.draw(w, h, a[0], a[1], a[2], a[3], rgb[0], rgb[1], rgb[2]);
                } catch (RuntimeException e) {
                    fail(e);
                }
            };
            handler.post(pending);
        }

        private void fail(Exception e) {
            failed = true;
            Log.w("LinkPods", "Using static artwork", e);
            renderer.close();
            post(() -> {
                if (worker == this) {
                    firstFrameShown = false;
                    fallback.setVisibility(VISIBLE);
                    setVisibility(GONE);
                }
            });
        }

        void stop() {
            if (pending != null) handler.removeCallbacks(pending);
            handler.post(() -> {
                renderer.close();
                texture.release();
                thread.quitSafely();
            });
        }
    }
}
