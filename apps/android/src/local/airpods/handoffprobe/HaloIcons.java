package local.airpods.handoffprobe;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.ColorFilter;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.RadialGradient;
import android.graphics.Rect;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.drawable.Drawable;
import android.view.View;

/** Original 24dp crisp vector icons & sculpted 3D-shaded AirPods + Case illustration drawn natively on Canvas. */
final class HaloIcons {
    enum Kind {
        GEAR, BACK, CHEVRON, CHECK, ALERT, COPY, CODE, HELP, BOOK,
        BUDS, BUD_L, BUD_R, CASE, TABLET, REMOTE, BT, SWAP,
        ANC, TRANSPARENCY, ADAPTIVE, OFF,
        CONV, PVOL, EAR, MORE, VOL
    }

    private HaloIcons() {}

    static IconDrawable of(Kind kind, int color, float strokeWidth24) {
        return new IconDrawable(kind, color, strokeWidth24);
    }

    static IconDrawable of(Kind kind, int color) {
        return new IconDrawable(kind, color, 1.85f);
    }

    static void drawIcon(Canvas c, Kind kind, float cx, float cy, float sizePx, int color, float stroke24) {
        float scale = sizePx / 24f;
        Paint stroke = new Paint(Paint.ANTI_ALIAS_FLAG);
        stroke.setColor(color);
        stroke.setStyle(Paint.Style.STROKE);
        stroke.setStrokeWidth(stroke24);
        stroke.setStrokeCap(Paint.Cap.ROUND);
        stroke.setStrokeJoin(Paint.Join.ROUND);

        Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
        fill.setColor(color);
        fill.setStyle(Paint.Style.FILL);

        c.save();
        c.translate(cx - sizePx / 2f, cy - sizePx / 2f);
        c.scale(scale, scale);
        drawIn24(c, kind, stroke, fill);
        c.restore();
    }

    private static void drawIn24(Canvas c, Kind kind, Paint s, Paint f) {
        RectF r = new RectF();
        Path p = new Path();
        switch (kind) {
            case GEAR:
                c.drawCircle(12f, 12f, 3.2f, s);
                c.drawCircle(12f, 12f, 6.6f, s);
                c.drawLine(12f, 2.8f, 12f, 5.2f, s);
                c.drawLine(12f, 18.8f, 12f, 21.2f, s);
                c.drawLine(2.8f, 12f, 5.2f, 12f, s);
                c.drawLine(18.8f, 12f, 21.2f, 12f, s);
                c.drawLine(5.5f, 5.5f, 7.2f, 7.2f, s);
                c.drawLine(16.8f, 16.8f, 18.5f, 18.5f, s);
                c.drawLine(5.5f, 18.5f, 7.2f, 16.8f, s);
                c.drawLine(16.8f, 7.2f, 18.5f, 5.5f, s);
                break;
            case BACK:
                p.moveTo(15f, 5.5f);
                p.lineTo(8.5f, 12f);
                p.lineTo(15f, 18.5f);
                c.drawPath(p, s);
                break;
            case CHEVRON:
                p.moveTo(9.5f, 6f);
                p.lineTo(15.5f, 12f);
                p.lineTo(9.5f, 18f);
                c.drawPath(p, s);
                break;
            case CHECK:
                p.moveTo(5f, 12.5f);
                p.lineTo(9.2f, 16.7f);
                p.lineTo(19f, 7f);
                c.drawPath(p, s);
                break;
            case ALERT:
                p.moveTo(12f, 3.5f);
                p.lineTo(21.5f, 20f);
                p.lineTo(2.5f, 20f);
                p.close();
                c.drawPath(p, s);
                c.drawLine(12f, 10f, 12f, 14.5f, s);
                c.drawCircle(12f, 17.3f, 0.9f, f);
                break;
            case COPY:
                r.set(8.5f, 8.5f, 20f, 20f);
                c.drawRoundRect(r, 2.5f, 2.5f, s);
                p.moveTo(15.5f, 8.5f);
                p.lineTo(15.5f, 6f);
                p.quadTo(15.5f, 4f, 13.5f, 4f);
                p.lineTo(6f, 4f);
                p.quadTo(4f, 4f, 4f, 6f);
                p.lineTo(4f, 13.5f);
                p.quadTo(4f, 15.5f, 6f, 15.5f);
                p.lineTo(8.5f, 15.5f);
                c.drawPath(p, s);
                break;
            case CODE:
                p.moveTo(8.5f, 7.5f);
                p.lineTo(4f, 12f);
                p.lineTo(8.5f, 16.5f);
                c.drawPath(p, s);
                p.reset();
                p.moveTo(15.5f, 7.5f);
                p.lineTo(20f, 12f);
                p.lineTo(15.5f, 16.5f);
                c.drawPath(p, s);
                c.drawLine(13.6f, 5.5f, 10.4f, 18.5f, s);
                break;
            case HELP:
                c.drawCircle(12f, 12f, 8.8f, s);
                p.moveTo(9.4f, 9.5f);
                p.cubicTo(9.4f, 7.6f, 10.7f, 6.7f, 12.1f, 6.7f);
                p.cubicTo(13.6f, 6.7f, 14.8f, 7.6f, 14.8f, 9.1f);
                p.cubicTo(14.8f, 10.5f, 13.5f, 11.1f, 12.4f, 11.8f);
                p.cubicTo(12.0f, 12.1f, 11.9f, 12.6f, 11.9f, 13.3f);
                c.drawPath(p, s);
                c.drawCircle(12f, 16.6f, 1.0f, f);
                break;
            case BOOK:
                p.moveTo(4f, 6.2f);
                p.cubicTo(4f, 5.2f, 5.2f, 4.6f, 6.8f, 4.6f);
                p.lineTo(10.5f, 4.6f);
                p.cubicTo(11.4f, 4.6f, 12f, 5.2f, 12f, 6.2f);
                p.lineTo(12f, 19.2f);
                p.cubicTo(12f, 18.4f, 11.2f, 17.8f, 10.2f, 17.8f);
                p.lineTo(4f, 17.8f);
                p.close();
                c.drawPath(p, s);
                p.reset();
                p.moveTo(20f, 6.2f);
                p.cubicTo(20f, 5.2f, 18.8f, 4.6f, 17.2f, 4.6f);
                p.lineTo(13.5f, 4.6f);
                p.cubicTo(12.6f, 4.6f, 12f, 5.2f, 12f, 6.2f);
                p.lineTo(12f, 19.2f);
                p.cubicTo(12f, 18.4f, 12.8f, 17.8f, 13.8f, 17.8f);
                p.lineTo(20f, 17.8f);
                p.close();
                c.drawPath(p, s);
                break;
            case BUDS:
                drawMiniBud(c, 7.6f, true, s);
                drawMiniBud(c, 16.4f, false, s);
                break;
            case BUD_L:
                drawSingleBud(c, true, s);
                break;
            case BUD_R:
                drawSingleBud(c, false, s);
                break;
            case CASE:
                r.set(4f, 6f, 20f, 19f);
                c.drawRoundRect(r, 4.5f, 4.5f, s);
                c.drawLine(4f, 10.5f, 20f, 10.5f, s);
                c.drawCircle(12f, 14.5f, 1.0f, f);
                break;
            case TABLET:
                r.set(5f, 2.8f, 19f, 21.2f);
                c.drawRoundRect(r, 2.6f, 2.6f, s);
                c.drawLine(10.5f, 18f, 13.5f, 18f, s);
                break;
            case REMOTE:
                r.set(3f, 5f, 16f, 15f);
                c.drawRoundRect(r, 2f, 2f, s);
                c.drawLine(1.8f, 18.5f, 16.8f, 18.5f, s);
                r.set(17.5f, 8f, 22f, 18.5f);
                c.drawRoundRect(r, 1.4f, 1.4f, s);
                break;
            case BT:
                p.moveTo(7f, 7.5f);
                p.lineTo(17f, 16.5f);
                p.lineTo(12f, 21f);
                p.lineTo(12f, 3f);
                p.lineTo(17f, 7.5f);
                p.lineTo(7f, 16.5f);
                c.drawPath(p, s);
                break;
            case SWAP:
                p.moveTo(4f, 8.5f);
                p.lineTo(18f, 8.5f);
                p.lineTo(14.5f, 5f);
                c.drawPath(p, s);
                p.reset();
                p.moveTo(20f, 15.5f);
                p.lineTo(6f, 15.5f);
                p.lineTo(9.5f, 19f);
                c.drawPath(p, s);
                break;
            case ANC:
                c.drawCircle(12f, 12f, 8.2f, s);
                c.drawCircle(12f, 12f, 4.3f, f);
                break;
            case TRANSPARENCY:
                c.drawCircle(12f, 12f, 3.6f, s);
                c.drawLine(12f, 2.8f, 12f, 5.4f, s);
                c.drawLine(12f, 18.6f, 12f, 21.2f, s);
                c.drawLine(2.8f, 12f, 5.4f, 12f, s);
                c.drawLine(18.6f, 12f, 21.2f, 12f, s);
                c.drawLine(5.5f, 5.5f, 7.3f, 7.3f, s);
                c.drawLine(16.7f, 16.7f, 18.5f, 18.5f, s);
                c.drawLine(5.5f, 18.5f, 7.3f, 16.7f, s);
                c.drawLine(16.7f, 7.3f, 18.5f, 5.5f, s);
                break;
            case ADAPTIVE:
                c.drawCircle(12f, 12f, 8.2f, s);
                r.set(3.8f, 3.8f, 20.2f, 20.2f);
                c.drawArc(r, -90f, 180f, true, f);
                break;
            case OFF:
                c.drawCircle(12f, 12f, 8.2f, s);
                c.drawLine(6.2f, 17.8f, 17.8f, 6.2f, s);
                break;
            case CONV:
                r.set(2.5f, 5.2f, 15.5f, 14.5f);
                c.drawRoundRect(r, 2.4f, 2.4f, s);
                r.set(10.5f, 9.5f, 21.5f, 18.5f);
                c.drawRoundRect(r, 2.4f, 2.4f, s);
                break;
            case PVOL:
                drawSpeaker(c, s);
                r.set(11.4f, 8.5f, 17.4f, 15.5f);
                c.drawArc(r, -42f, 84f, false, s);
                r.set(13.2f, 5.4f, 21.2f, 18.6f);
                c.drawArc(r, -45f, 90f, false, s);
                break;
            case VOL:
                drawSpeaker(c, s);
                r.set(11.6f, 8.4f, 17.8f, 15.6f);
                c.drawArc(r, -42f, 84f, false, s);
                break;
            case EAR:
                r.set(7.5f, 4.5f, 17.5f, 14.5f);
                c.drawArc(r, 180f, 180f, false, s);
                p.moveTo(17.5f, 9.5f);
                p.cubicTo(17.5f, 13.2f, 14.3f, 14.2f, 14.3f, 17.2f);
                p.cubicTo(14.3f, 19.3f, 11.4f, 20.2f, 9.6f, 18.6f);
                c.drawPath(p, s);
                r.set(10.4f, 7.6f, 14.6f, 11.8f);
                c.drawArc(r, 180f, 210f, false, s);
                break;
            case MORE:
                r.set(4f, 4f, 10.5f, 10.5f);
                c.drawRoundRect(r, 2f, 2f, s);
                r.set(13.5f, 4f, 20f, 10.5f);
                c.drawRoundRect(r, 2f, 2f, s);
                r.set(4f, 13.5f, 10.5f, 20f);
                c.drawRoundRect(r, 2f, 2f, s);
                r.set(13.5f, 13.5f, 20f, 20f);
                c.drawRoundRect(r, 2f, 2f, s);
                break;
        }
    }

    private static void drawSpeaker(Canvas c, Paint s) {
        Path p = new Path();
        p.moveTo(3.5f, 9.2f);
        p.lineTo(6.7f, 9.2f);
        p.lineTo(11f, 5.3f);
        p.lineTo(11f, 18.7f);
        p.lineTo(6.7f, 14.8f);
        p.lineTo(3.5f, 14.8f);
        p.close();
        c.drawPath(p, s);
    }

    private static void drawMiniBud(Canvas c, float cx, boolean left, Paint s) {
        RectF head = new RectF(cx - 3.1f, 4f, cx + 3.1f, 10.2f);
        c.drawOval(head, s);
        float stemX = left ? cx - 1.1f : cx + 1.1f;
        RectF stem = new RectF(stemX - 1.3f, 9.4f, stemX + 1.3f, 19.6f);
        c.drawRoundRect(stem, 1.3f, 1.3f, s);
    }

    private static void drawSingleBud(Canvas c, boolean left, Paint s) {
        float dir = left ? 1f : -1f;
        RectF head = new RectF(12f - 4.2f + dir * 0.6f, 4.2f, 12f + 4.2f + dir * 0.6f, 12.2f);
        c.drawOval(head, s);
        float stemCenter = 12f - dir * 1.1f;
        RectF stem = new RectF(stemCenter - 1.8f, 11.4f, stemCenter + 1.8f, 20.2f);
        c.drawRoundRect(stem, 1.8f, 1.8f, s);
    }

    static final class IconDrawable extends Drawable {
        private final Kind kind;
        private int color;
        private final float stroke24;
        private int alpha = 255;

        IconDrawable(Kind kind, int color, float stroke24) {
            this.kind = kind;
            this.color = color;
            this.stroke24 = stroke24;
        }

        void setTintColor(int nextColor) {
            if (color != nextColor) {
                color = nextColor;
                invalidateSelf();
            }
        }

        @Override public void draw(Canvas canvas) {
            Rect b = getBounds();
            if (b.isEmpty()) return;
            float size = Math.min(b.width(), b.height());
            int effective = UiTheme.withAlpha(color, (Color.alpha(color) * alpha) / 255);
            drawIcon(canvas, kind, b.exactCenterX(), b.exactCenterY(), size, effective, stroke24);
        }

        @Override public void setAlpha(int alpha) {
            this.alpha = alpha;
            invalidateSelf();
        }

        @Override public void setColorFilter(ColorFilter colorFilter) {}

        @Override public int getOpacity() {
            return PixelFormat.TRANSLUCENT;
        }
    }

    /**
     * Sculpted ceramic-shaded AirPods + Charging Case illustration drawn natively with multi-layer
     * gradients, soft ground shadows, ear-tips, acoustic vents, brushed metallic tips, and LED glow.
     */
    static final class GenericBudsView extends View {
        private final UiTheme t;
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint stroke = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF rect = new RectF();
        private boolean connected;

        GenericBudsView(Context context, UiTheme theme) {
            super(context);
            t = theme;
            stroke.setStyle(Paint.Style.STROKE);
            stroke.setStrokeCap(Paint.Cap.ROUND);
            setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
        }

        void setConnected(boolean isConnected) {
            if (connected != isConnected) {
                connected = isConnected;
                invalidate();
            }
        }

        @Override protected void onDraw(Canvas c) {
            float w = getWidth(), h = getHeight();
            if (w <= 0f || h <= 0f) return;
            // Virtual design canvas: 320 x 190
            float scale = Math.min(w / 320f, h / 190f);
            float ox = (w - 320f * scale) / 2f;
            float oy = (h - 190f * scale) / 2f;

            c.save();
            c.translate(ox, oy);
            c.scale(scale, scale);

            drawShadow(c, 64f, 168f, 34f, 10f);
            drawShadow(c, 134f, 168f, 34f, 10f);
            drawShadow(c, 240f, 164f, 66f, 13f);

            drawSculptedCase(c, 174f, 44f, 132f, 114f);
            drawSculptedBud(c, 60f, true);
            drawSculptedBud(c, 138f, false);

            c.restore();
        }

        private void drawShadow(Canvas c, float cx, float cy, float rx, float ry) {
            int core = t.dark ? 0x66000000 : 0x260E1528;
            paint.setShader(new RadialGradient(cx, cy, rx, core, Color.TRANSPARENT, Shader.TileMode.CLAMP));
            c.save();
            c.translate(cx, cy);
            c.scale(1f, ry / rx);
            c.drawCircle(0f, 0f, rx, paint);
            c.restore();
            paint.setShader(null);
        }

        private void drawSculptedCase(Canvas c, float x, float y, float w, float h) {
            float r = 34f;
            rect.set(x, y, x + w, y + h);

            // Ceramic body radial sheen
            int cTop = t.dark ? 0xFFF4F6FA : 0xFFFFFFFF;
            int cMid = t.dark ? 0xFFDCE1EC : 0xFFECEFF6;
            int cEdge = t.dark ? 0xFFB8C0D2 : 0xFFD4DAE7;
            paint.setStyle(Paint.Style.FILL);
            paint.setShader(new RadialGradient(
                    x + w * 0.34f, y + h * 0.22f, w * 0.96f,
                    new int[]{cTop, cMid, cEdge},
                    new float[]{0f, 0.58f, 1f},
                    Shader.TileMode.CLAMP));
            c.drawRoundRect(rect, r, r, paint);
            paint.setShader(null);

            // Soft top specular rim
            RectF gloss = new RectF(x + 12f, y + 7f, x + w - 12f, y + 32f);
            paint.setShader(new LinearGradient(0f, gloss.top, 0f, gloss.bottom,
                    0xB8FFFFFF, 0x00FFFFFF, Shader.TileMode.CLAMP));
            c.drawRoundRect(gloss, 16f, 16f, paint);
            paint.setShader(null);

            // Subtle outer edge stroke
            stroke.setColor(t.dark ? 0x40FFFFFF : 0x22182238);
            stroke.setStrokeWidth(1.4f);
            c.drawRoundRect(rect, r, r, stroke);

            // Lid seam line + subtle highlight
            float seamY = y + h * 0.36f;
            stroke.setColor(t.dark ? 0x55757E94 : 0x458A94AA);
            stroke.setStrokeWidth(1.4f);
            c.drawLine(x + 2f, seamY, x + w - 2f, seamY, stroke);
            stroke.setColor(0x99FFFFFF);
            stroke.setStrokeWidth(1f);
            c.drawLine(x + 5f, seamY + 1.5f, x + w - 5f, seamY + 1.5f, stroke);

            // Center recess notch on lid seam
            RectF notch = new RectF(x + w * 0.39f, seamY - 1.5f, x + w * 0.61f, seamY + 2.5f);
            paint.setColor(t.dark ? 0x6680899F : 0x448E98AE);
            c.drawRoundRect(notch, 2f, 2f, paint);

            // Status LED with soft micro-halo
            float ledX = x + w * 0.5f;
            float ledY = y + h * 0.60f;
            int ledColor = connected ? t.ok : (t.dark ? 0xFF8B92A3 : 0xFFAAB2C2);
            paint.setShader(new RadialGradient(ledX, ledY, 12f,
                    UiTheme.withAlpha(ledColor, connected ? 150 : 65),
                    Color.TRANSPARENT, Shader.TileMode.CLAMP));
            c.drawCircle(ledX, ledY, 12f, paint);
            paint.setShader(null);
            paint.setColor(ledColor);
            c.drawCircle(ledX, ledY, 3.3f, paint);
        }

        private void drawSculptedBud(Canvas c, float cx, boolean left) {
            float dir = left ? 1f : -1f; // +1 points right (inward), -1 points left (inward)

            c.save();
            c.translate(cx, 92f);
            c.rotate(left ? -5f : 5f);

            // 1. Stem (cylindrical glossy gradient)
            float stemLeft = left ? -18f : -4f;
            float stemRight = stemLeft + 22f;
            RectF stem = new RectF(stemLeft, -2f, stemRight, 66f);
            paint.setShader(new LinearGradient(stem.left, 0f, stem.right, 0f,
                    new int[]{0xFFD3D8E4, 0xFFFFFFFF, 0xFFEDF0F7, 0xFFC8CFDD},
                    new float[]{0f, 0.32f, 0.70f, 1f},
                    Shader.TileMode.CLAMP));
            c.drawRoundRect(stem, 11f, 11f, paint);
            paint.setShader(null);

            stroke.setColor(t.dark ? 0x38FFFFFF : 0x20182238);
            stroke.setStrokeWidth(1.2f);
            c.drawRoundRect(stem, 11f, 11f, stroke);

            // Metallic charging contact tip at bottom of stem
            RectF tip = new RectF(stem.left + 2.2f, stem.bottom - 9.5f, stem.right - 2.2f, stem.bottom - 1.2f);
            paint.setShader(new LinearGradient(tip.left, tip.top, tip.right, tip.top,
                    new int[]{0xFF8E95A6, 0xFFE6EAF3, 0xFF7F8799},
                    new float[]{0f, 0.48f, 1f},
                    Shader.TileMode.CLAMP));
            c.drawRoundRect(tip, 5f, 5f, paint);
            paint.setShader(null);

            // Subtle force-sensor indent line
            stroke.setColor(0x38707A90);
            stroke.setStrokeWidth(1.4f);
            float indentX = left ? stem.right - 5.5f : stem.left + 5.5f;
            c.drawLine(indentX, 24f, indentX, 42f, stroke);

            // 2. Earbud acoustic housing (sculpted oval)
            float headCx = dir * 3f;
            float headCy = -28f;
            RectF head = new RectF(headCx - 29f, headCy - 30f, headCx + 29f, headCy + 28f);
            paint.setShader(new RadialGradient(
                    headCx - dir * 8f, headCy - 12f, 42f,
                    new int[]{0xFFFFFFFF, 0xFFF0F2F8, 0xFFCFD6E4},
                    new float[]{0f, 0.56f, 1f},
                    Shader.TileMode.CLAMP));
            c.drawOval(head, paint);
            paint.setShader(null);

            stroke.setColor(t.dark ? 0x3DFFFFFF : 0x20182238);
            stroke.setStrokeWidth(1.2f);
            c.drawOval(head, stroke);

            // 3. Soft silicone ear-tip angled inward
            c.save();
            c.translate(headCx + dir * 24f, headCy + 4f);
            c.rotate(dir * 26f);
            RectF eartip = new RectF(-14f, -20f, 14f, 20f);
            paint.setShader(new RadialGradient(
                    -dir * 3f, -6f, 24f,
                    new int[]{0xFFFBFCFF, 0xFFE6EAF3, 0xFFC7CEDD},
                    new float[]{0f, 0.6f, 1f},
                    Shader.TileMode.CLAMP));
            c.drawOval(eartip, paint);
            paint.setShader(null);
            stroke.setColor(0x28182238);
            stroke.setStrokeWidth(1.1f);
            c.drawOval(eartip, stroke);

            // Inner acoustic bore (deep oval mesh)
            RectF bore = new RectF(-6.5f + dir * 2f, -10.5f, 6.5f + dir * 2f, 10.5f);
            paint.setShader(new RadialGradient(
                    dir * 2f, 0f, 11f,
                    new int[]{0xFF1F232D, 0xFF394050},
                    new float[]{0.3f, 1f},
                    Shader.TileMode.CLAMP));
            c.drawOval(bore, paint);
            paint.setShader(null);
            c.restore();

            // 4. Outer acoustic vent & in-ear sensor detail
            c.save();
            c.translate(headCx - dir * 10f, headCy - 12f);
            c.rotate(-dir * 24f);
            RectF vent = new RectF(-8.5f, -3.6f, 8.5f, 3.6f);
            paint.setColor(0xFF282D38);
            c.drawRoundRect(vent, 3.6f, 3.6f, paint);
            c.restore();

            paint.setColor(0xFF2D3340);
            c.drawCircle(headCx - dir * 2f, headCy + 8f, 3.6f, paint);

            c.restore();
        }
    }
}
