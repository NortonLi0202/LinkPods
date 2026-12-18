package local.airpods.handoffprobe;

import android.content.Context;
import android.graphics.SurfaceTexture;
import android.opengl.EGLConfig;
import android.opengl.EGLContext;
import android.opengl.EGLDisplay;
import android.opengl.EGLSurface;
import android.opengl.Matrix;
import android.util.TypedValue;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;

import static android.opengl.EGL14.*;
import static android.opengl.GLES20.*;

/** Owned by one TextureView render thread. No shared contexts or continuous render loop. */
final class PodRenderer {
    private static final float DEFAULT_EARBUDS_SCALE = 0.79f;
    private static final float CASE_SCALE = 0.99f;

    private EGLDisplay display = EGL_NO_DISPLAY;
    private EGLContext context = EGL_NO_CONTEXT;
    private EGLSurface surface = EGL_NO_SURFACE;
    private final float[] matrix = new float[16];
    private int rotation, layoutScale, material, indicator, isEarbuds;
    private float earbudsScale = DEFAULT_EARBUDS_SCALE;
    private Model buds, box;

    private static InputStream resource(Context app, String name) {
        int id = app.getResources().getIdentifier(name, "raw", app.getPackageName());
        return app.getResources().openRawResource(id);
    }

    private static float readEarbudsScale(Context app) {
        try {
            int id = app.getResources().getIdentifier("pod3d_earbuds_scale", "dimen", app.getPackageName());
            if (id != 0) {
                TypedValue value = new TypedValue();
                app.getResources().getValue(id, value, true);
                if (value.type == TypedValue.TYPE_FLOAT) {
                    float f = value.getFloat();
                    if (f >= 0.5f && f <= 1.5f) return f;
                }
            }
        } catch (RuntimeException ignored) {}
        return DEFAULT_EARBUDS_SCALE;
    }

    private static int shader(Context app, int type, String name) throws IOException {
        StringBuilder code = new StringBuilder();
        try (BufferedReader reader = new BufferedReader(new InputStreamReader(
                resource(app, name), StandardCharsets.UTF_8))) {
            String line;
            while ((line = reader.readLine()) != null) code.append(line).append('\n');
        }
        int shader = glCreateShader(type);
        glShaderSource(shader, code.toString());
        glCompileShader(shader);
        int[] ok = new int[1];
        glGetShaderiv(shader, GL_COMPILE_STATUS, ok, 0);
        if (ok[0] == 0) throw new IOException(glGetShaderInfoLog(shader));
        return shader;
    }

    private static void check(boolean success) {
        if (!success) throw new IllegalStateException("EGL error " + Integer.toHexString(eglGetError()));
    }

    void open(Context app, SurfaceTexture texture) throws IOException {
        earbudsScale = readEarbudsScale(app);
        display = eglGetDisplay(EGL_DEFAULT_DISPLAY);
        check(display != EGL_NO_DISPLAY && eglInitialize(display, null, 0, null, 0));
        int[] config = {EGL_SURFACE_TYPE, EGL_WINDOW_BIT, EGL_RENDERABLE_TYPE, EGL_OPENGL_ES2_BIT,
                EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_ALPHA_SIZE, 8,
                EGL_DEPTH_SIZE, 16, EGL_NONE};
        EGLConfig[] choices = new EGLConfig[1];
        int[] count = new int[1];
        check(eglChooseConfig(display, config, 0, choices, 0, 1, count, 0) && count[0] > 0);
        context = eglCreateContext(display, choices[0], EGL_NO_CONTEXT,
                new int[]{EGL_CONTEXT_CLIENT_VERSION, 2, EGL_NONE}, 0);
        check(context != EGL_NO_CONTEXT);
        surface = eglCreateWindowSurface(display, choices[0], texture, new int[]{EGL_NONE}, 0);
        check(surface != EGL_NO_SURFACE && eglMakeCurrent(display, surface, surface, context));

        int program = glCreateProgram();
        glAttachShader(program, shader(app, GL_VERTEX_SHADER, "pod_vertex"));
        glAttachShader(program, shader(app, GL_FRAGMENT_SHADER, "pod_fragment"));
        glBindAttribLocation(program, 0, "position");
        glBindAttribLocation(program, 1, "normal");
        glLinkProgram(program);
        glGetProgramiv(program, GL_LINK_STATUS, count, 0);
        if (count[0] == 0) throw new IOException(glGetProgramInfoLog(program));
        glUseProgram(program);
        rotation = glGetUniformLocation(program, "rotation");
        layoutScale = glGetUniformLocation(program, "layoutScale");
        material = glGetUniformLocation(program, "material");
        indicator = glGetUniformLocation(program, "indicator");
        isEarbuds = glGetUniformLocation(program, "earbuds");
        glEnableVertexAttribArray(0);
        glEnableVertexAttribArray(1);
        glEnable(GL_CULL_FACE);
        glEnable(GL_DEPTH_TEST);
        glClearColor(0, 0, 0, 0);
        buds = new Model(new PodMesh(resource(app, "earbuds")));
        box = new Model(new PodMesh(resource(app, "case")));
    }

    static float unit(int width, int height) {
        return Math.min(width / 3.78f, height / 2.04f);
    }

    void draw(int width, int height, float yaw, float pitch, float boxYaw, float boxPitch,
              float ledR, float ledG, float ledB) {
        glViewport(0, 0, width, height);
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
        glUniform3f(indicator, ledR, ledG, ledB);
        float scale = 2 * unit(width, height);
        float sx = scale / width, sy = scale / height;
        // Restore the relative scale lost by independently normalizing the two meshes.
        glUniform4f(layoutScale, sx * earbudsScale, sy * earbudsScale, -1.02f * sx, 0);
        buds.draw(yaw, pitch);
        glUniform4f(layoutScale, sx * CASE_SCALE, sy * CASE_SCALE, .81f * sx, 0);
        box.draw(boxYaw, boxPitch);
        int error = glGetError();
        if (error != GL_NO_ERROR) throw new IllegalStateException("GL error " + Integer.toHexString(error));
        check(eglSwapBuffers(display, surface));
    }

    private final class Model {
        final int[] buffers = new int[2];
        final int[] counts;

        Model(PodMesh mesh) {
            counts = mesh.counts;
            glGenBuffers(2, buffers, 0);
            glBindBuffer(GL_ARRAY_BUFFER, buffers[0]);
            glBufferData(GL_ARRAY_BUFFER, mesh.vertices.remaining() * 4, mesh.vertices, GL_STATIC_DRAW);
            glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, buffers[1]);
            glBufferData(GL_ELEMENT_ARRAY_BUFFER, mesh.indices.remaining() * 2, mesh.indices, GL_STATIC_DRAW);
        }

        void draw(float yaw, float pitch) {
            glUniform1i(isEarbuds, this == buds ? 1 : 0);
            Matrix.setRotateM(matrix, 0, yaw, 0, 1, 0);
            Matrix.rotateM(matrix, 0, pitch, 1, 0, 0);
            glUniformMatrix4fv(rotation, 1, false, matrix, 0);
            glBindBuffer(GL_ARRAY_BUFFER, buffers[0]);
            glVertexAttribPointer(0, 3, GL_FLOAT, false, 24, 0);
            glVertexAttribPointer(1, 3, GL_FLOAT, false, 24, 12);
            glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, buffers[1]);
            int offset = 0;
            for (int i = 0; i < counts.length; i++) {
                if (counts[i] == 0) continue;
                glUniform1i(material, i);
                glDrawElements(GL_TRIANGLES, counts[i], GL_UNSIGNED_SHORT, offset);
                offset += counts[i] * 2;
            }
        }
    }

    void close() {
        if (display == EGL_NO_DISPLAY) return;
        eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
        if (surface != EGL_NO_SURFACE) eglDestroySurface(display, surface);
        // The private context owns all buffers, programs and shaders.
        if (context != EGL_NO_CONTEXT) eglDestroyContext(display, context);
        eglTerminate(display);
        eglReleaseThread();
        display = EGL_NO_DISPLAY;
    }
}
