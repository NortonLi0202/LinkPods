precision mediump float;
varying vec3 n;
varying vec3 local;
uniform int material;
uniform vec3 indicator;
uniform bool earbuds;

// Small printed side labels, in normalized stem coordinates.
float segment(vec2 p, vec2 a, vec2 b) {
    vec2 d = b - a;
    return length(p - a - d * clamp(dot(p - a, d) / dot(d, d), 0.0, 1.0));
}

float label(vec2 p, bool left) {
    float d = segment(p, vec2(-.46, -.82), vec2(-.46, .82));
    if (left) {
        d = min(d, segment(p, vec2(-.46, -.82), vec2(.46, -.82)));
    } else {
        d = min(d, segment(p, vec2(.0, -.04), vec2(.53, -.82)));
        if (p.x >= -.46) d = min(d, abs(length(vec2(max(p.x - .03, 0.), p.y - .39)) - .43));
    }
    return 1. - smoothstep(.06, .15, d);
}

// Two studio softboxes reflected in the ceramic and the contact rings.
float box(vec2 p, vec2 size) {
    vec2 d = abs(p) - size;
    return 1.0 - smoothstep(-0.075, 0.115, max(d.x, d.y));
}

void main() {
    vec3 N = normalize(n);
    vec3 r = reflect(vec3(0., 0., -1.), N);
    float mainLight = dot(N, normalize(vec3(-0.48, 0.81, 0.62)));
    float rim = pow(1.0 - max(N.z, 0.0), 3.0);
    float key = box(r.xy - vec2(-0.38, 0.76), vec2(0.48, 0.115));
    float strip = box(r.xy - vec2(0.82, 0.16), vec2(0.065, 0.48));
    float shine = (key + strip) * smoothstep(-0.32, 0.18, r.z);
    float fill = smoothstep(-0.96, 0.77, mainLight);
    vec3 base = mix(vec3(0.48, 0.53, 0.62), vec3(0.955, 0.964, 0.982), fill);
    vec3 color;
    if (material == 0) {
        color = base + 0.17 * shine + 0.14 * rim
                - 0.095 * (1.0 - N.z) + 0.012 * smoothstep(0.5, 1.0, N.z);
        if (earbuds && local.z > -.23 && abs(local.y + .415) < .05) {
            vec2 p = vec2(abs(local.x) - .629, local.y + .415) * 26.;
            if (local.x < 0.) p.x = -p.x;
            if (abs(p.x) < .72) color *= 1. - .22 * label(p, local.x < 0.);
        }
    } else if (material == 1) {
        color = base * vec3(0.948, 0.951, 0.961) + 0.032 * shine + 0.06 * rim;
    } else if (material == 2) {
        float weave = sin(440.0 * local.x) * sin(440.0 * (local.y + local.z));
        color = vec3(0.052, 0.066, 0.092) + 0.14 * fill + 0.054 * shine + 0.024 * weave;
    } else if (material == 3) {
        float band = smoothstep(-0.08, 0.09, r.y) - smoothstep(0.29, 0.62, r.y);
        color = vec3(0.32, 0.35, 0.41) + 0.36 * fill + 0.30 * band
                + 0.48 * shine + 0.17 * cos(9.0 * r.x) + 0.15 * rim;
    } else {
        color = indicator;
    }
    gl_FragColor = vec4(color, 1.0);
}
