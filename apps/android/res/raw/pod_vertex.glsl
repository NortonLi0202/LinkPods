uniform mat4 rotation;
uniform vec4 layoutScale;
attribute vec3 position;
attribute vec3 normal;
varying mediump vec3 n;
varying mediump vec3 local;
void main() {
    vec3 p = mat3(rotation) * position;
    float w = 1.0 - 0.13 * p.z;
    gl_Position = vec4(p.xy * layoutScale.xy + layoutScale.zw * w, -0.75 * p.z, w);
    n = mat3(rotation) * normal;
    local = position;
}
