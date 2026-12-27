#version 450
#extension GL_GOOGLE_include_directive : require
#include "deep.glsl"

// The jellyfish. Every vertex says its part (2 bell, 3 the folds inside, 4 and 5 the two curtains of an arm, 6 tentacle),
// which one, and where on it.
layout(location = 0) in vec4 a0;
layout(location = 1) in vec4 a1;
layout(location = 0) out vec3 v_world;
layout(location = 1) out vec3 v_normal;
layout(location = 2) out vec4 v_uv;   // u, v, part, which
layout(location = 3) out float v_near;

vec3 P, A, B, C;
float S, PHASE, T;

float squeeze(float p) {
    float q = fract(p);
    return q < 0.24 ? smoothstep(0.0, 1.0, q / 0.24) : 1.0 - smoothstep(0.0, 1.0, (q - 0.24) / 0.66);
}
vec3 out_at(float phi) { return B * cos(phi) + C * sin(phi); }

// The bell: u round, v from the apex to the margin. The wave of a beat runs down it, the lappets lag last.
vec3 bell(float u, float v) {
    float phi = u * TAU + T * 0.035;
    float c = squeeze(PHASE - 0.11 * v);
    float theta = v * 1.66;
    float lip = smoothstep(0.84, 1.0, v);
    float lappet = abs(sin(u * 3.14159265 * 32.0));
    float r = sin(theta) * (1.0 - 0.26 * c * smoothstep(0.2, 1.0, v));
    float y = cos(theta) * 0.80 + 0.13 * c * (1.0 - v) + 0.02;
    r *= 1.0 - lip * (0.02 + 0.13 * squeeze(PHASE - 0.19));
    r *= 1.0 + lip * 0.085 * (lappet - 0.6);
    // Eight clefts between broad flaps, each flap scalloped again.
    float flap = pow(abs(sin(u * 3.14159265 * 8.0 + 0.2)), 0.35);
    y -= lip * (0.020 + 0.075 * lappet) - lip * 0.05 * sin(PHASE * TAU - 2.0);
    y += smoothstep(0.90, 1.0, v) * 0.075 * (1.0 - flap);
    r += lip * 0.03 * flap;
    r *= 1.0 + (0.040 * sin(u * TAU * 3.0 + v * 4.0 + T * 0.7) + 0.022 * sin(u * TAU * 7.0 - T * 1.3 + v * 9.0)) * v;
    y += 0.016 * sin(u * TAU * 5.0 + T * 0.9) * v;
    return P + S * (out_at(phi) * r + A * y);
}

vec3 node(int i) { return f.own[4 + clamp(i, 0, 9)].xyz; }
// Along the chain behind the bell, 0..1, from where it starts.
vec3 trail(float s) {
    float at = clamp(s, 0.0, 1.0) * 9.0;
    int i = min(int(at), 8);
    float t = at - float(i);
    vec3 a = i > 0 ? node(i - 1) : 2.0 * node(0) - node(1), b = node(i), c = node(i + 1),
        d = i < 8 ? node(i + 2) : 2.0 * node(9) - node(8);
    return 0.5 * (2.0 * b + (c - a) * t + (2.0 * a - 5.0 * b + 4.0 * c - d) * t * t + (3.0 * b - a - 3.0 * c + d) * t * t * t)
        - node(0);
}

vec3 arm_path(float k, float s) {
    float phi = k * TAU / 4.0 + 0.7;
    vec3 out_ = out_at(phi);
    vec3 root = P + S * (A * 0.24 + out_ * 0.10);
    float reach = 0.90 - 0.13 * k;
    vec3 drift = vec3(sin(s * 8.0 - T * 0.85 + k * 2.1), cos(s * 6.5 - T * 0.72 + k * 1.3), sin(s * 5.0 + T * 0.55 + k * 3.0));
    return root + trail(s * reach) * 1.08 - A * S * 0.62 * s * (1.0 - s) + out_ * S * 0.55 * sin(min(s * 1.8, 1.0) * 1.5708) * (1.0 - 0.55 * s)
        + drift * S * 0.34 * s + vec3(0.0, -0.01 * k * s, 0.0)
        + vec3(0.25, 0.9, 0.0) * S * 0.42 * sin(s * 13.0 - T * 0.9 + k * 2.6) * smoothstep(0.12, 0.45, s);
}
// One frilled curtain: s from the mouth to the tip, w -1..1 across, about its path in the frame given.
vec3 frill(float k, float curtain, float s, float w, vec3 along, vec3 side, vec3 across) {
    float twist = s * 3.2 + k * 1.7 + curtain * 1.9 + sin(T * 0.31 + k) * 0.8;
    vec3 lie = side * cos(twist) + across * sin(twist);
    vec3 lift = cross(along, lie);
    float wide = S * 0.44 * smoothstep(0.0, 0.08, s) * pow(1.0 - s * 0.90, 0.8) * (1.0 + 0.60 * exp(-s * 4.0))
        * (1.0 + 0.22 * sin(s * 19.0 + k * 3.0 + curtain)) * (curtain > 0.5 ? 0.70 : 1.0);
    float edge = w * w;
    // A soft membrane that waves slowly, gathered into many small ruffles towards both hems.
    float slow = sin(s * 21.0 + k * 2.3 + curtain * 2.0 - T * 1.1 + w * 1.2);
    float ruffle = sin(s * 80.0 + 2.4 * sin(s * 23.0 + k) + w * 1.6 + curtain * 3.0 - T * 2.0) * (0.65 + 0.35 * sin(s * 37.0 + k + w * 2.0));
    return lie * wide * (w + 0.13 * w * edge * cos(s * 80.0 + 2.4 * sin(s * 23.0 + k) + curtain * 3.0 - T * 2.0))
        + lift * wide * smoothstep(0.01, 0.12, s) * (0.34 * slow * abs(w) + 0.40 * ruffle * edge);
}

vec3 ROOT;
vec3 tentacle(float k, float s) {
    // Eight bunches in the clefts, as they grow.
    float group = floor(k / 3.5);
    float u = (group + 0.5) / 8.0 - 0.0099 + (hash(k + 21.0) - 0.5) * 0.085;
    vec3 out_ = out_at(u * TAU);
    float reach = 0.22 + 0.78 * hash(k + 3.0);
    vec3 drift = vec3(sin(s * (7.0 + 3.0 * hash(k)) - T * 0.9 + k), cos(s * 5.5 - T * 0.7 + k * 2.3),
        sin(s * 6.0 + T * 0.6 + k * 3.7));
    float spread = (0.20 + 0.50 * hash(k + 31.0)) * sin(min(s * 2.6, 1.0) * 1.5708) - 0.50 * s * s;
    drift += 0.30 * vec3(sin(s * 19.0 + k * 5.0 - T * 1.4), cos(s * 23.0 + k * 3.0 - T * 1.2), 0.0) * (0.3 + hash(k + 41.0));
    return ROOT + trail(s * reach) * (1.0 + 0.10 * hash(k + 9.0)) + out_ * S * spread + drift * S * 0.42 * s * (0.4 + hash(k + 5.0))
        - A * S * 0.30 * sin(min(s * 3.0, 1.0) * 1.5708) + vec3(0.0, -0.085 * s * s * (hash(k + 7.0) - 0.2), 0.0) * S;
}

void main() {
    P = f.own[0].xyz;
    S = f.own[0].w;
    A = f.own[1].xyz;
    PHASE = f.own[1].w;
    T = f.own[2].x;
    B = normalize(cross(A, vec3(0.0, 0.0, 1.0)));
    C = cross(B, A);
    float part = a0.x, which = a0.y, u = a0.z, v = a0.w;
    float near = f.own[2].w;
    vec3 p, n;
    if (part < 2.5) {
        float vv = max(v, 0.004);
        p = bell(u, v);
        n = normalize(cross(bell(u + 0.003, vv) - bell(u - 0.003, vv), bell(u, vv + 0.006) - bell(u, vv - 0.003)));
        if (dot(n, p - (P + A * S * 0.1)) < 0.0) n = -n;
    } else if (part < 3.5) {
        // Four frilled horseshoes of warm flesh under the crown.
        float phi = which * TAU / 4.0 + 0.7 + (u - 0.5) * 1.45;
        float bend = sin(u * 3.14159265);
        float r = 0.17 + 0.20 * bend + v * 0.17 * (0.6 + 0.4 * sin(u * 31.0 + which * 3.0));
        float y = 0.46 - v * 0.20 + 0.055 * sin(u * 43.0 + v * 7.0 + T * 0.8) * v - 0.12 * squeeze(PHASE - 0.05) * v;
        p = P + S * (out_at(phi) * r + A * y);
        n = normalize(A + out_at(phi) * (0.3 + 0.9 * sin(u * 43.0 + v * 9.0)));
    } else if (part < 5.5) {
        float curtain = part - 4.0, w = v * 2.0 - 1.0;
        float s = u;
        vec3 path = arm_path(which, s);
        vec3 step_ = arm_path(which, s + 0.012) - path;
        vec3 along = normalize(step_);
        vec3 side = normalize(cross(along, vec3(0.25, 0.3, 1.0)));
        vec3 across = cross(along, side);
        vec3 off = frill(which, curtain, s, w, along, side, across);
        p = path + off;
        vec3 ds = step_ / 3.0 + frill(which, curtain, s + 0.004, w, along, side, across) - off;
        vec3 dw = frill(which, curtain, s, w + 0.06, along, side, across) - off;
        n = normalize(cross(ds, dw));
    } else {
        float s = u;
        float at = (floor(which / 3.5) + 0.5) / 8.0 - 0.0099 + (hash(which + 21.0) - 0.5) * 0.085;
        ROOT = bell(at, 0.95);
        p = tentacle(which, s);
        vec3 along = tentacle(which, s + 0.01) - p;
        vec3 side = normalize(cross(along, f.eye.xyz - p));
        float wide = S * 0.0115 * (1.0 - 0.6 * s) * (0.35 + 1.3 * hash(which + 1.0) * hash(which + 2.0)) + near * 0.007;

        float px = 1.15 / f.screen.y; // never thinner than the picture can hold
        p += side * (v * 2.0 - 1.0) * max(wide, px);
        n = vec3(min(wide / px, 1.0));
    }
    if (part > 3.5 && f.clock.z > 0.0) {
        float floor_ = 0.5 - f.clock.y + 0.016 + 0.035 * hash(which * 3.1 + part) * (part > 5.5 ? 1.0 : 0.3);
        float d = p.y - floor_;
        float soft = part > 5.5 ? 0.05 : 0.07;
        p.y = floor_ + 0.5 * (d + sqrt(d * d + soft * soft));
    }
    v_world = p;
    v_normal = n;
    v_uv = vec4(u, v, part, which);
    v_near = near;
    gl_Position = f.clip * vec4(p, 1.0);
}
