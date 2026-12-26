#version 450
#extension GL_GOOGLE_include_directive : require
#include "voyage.glsl"

layout(location = 0) in vec2 at;
layout(location = 1) flat in int quad;
layout(location = 0) out vec4 colour;

// R land and cloud noise, G craters (0.5 is level), B the same noise drawn out by itself, A grain. It tiles.
vec4 land(vec2 uv) { return textureLod(baked, fract(uv), 0.0); }

// The ring's stuff at `rr` radii from the planet's middle: how much is there, and its tone.
vec2 ring(float rr, float seed) {
    if (rr < 1.28 || rr > 2.28) return vec2(0.0);
    vec4 a = land(vec2(rr * 1.7 + seed, seed * 3.1)), b = land(vec2(rr * 7.3, seed * 5.7 + 0.31));
    float d = smoothstep(1.28, 1.42, rr) * smoothstep(2.28, 2.12, rr) * (0.35 + 1.1 * smoothstep(0.3, 0.7, a.x));
    d *= 0.55 + 0.9 * b.a;
    d *= 1.0 - 0.85 * smoothstep(0.035, 0.0, abs(rr - 1.86)); // the gap
    return vec2(clamp(d, 0.0, 0.95), 0.55 + 0.6 * (b.x - 0.3));
}

struct Skin { vec3 albedo; vec3 air; float gloss; };

Skin skin(int kind, vec3 q, vec2 uv, float seed, float r) {
    vec4 a = land(uv * vec2(2.0, 1.0) + seed), d = land(uv * vec2(8.0, 4.0) + seed * 1.7);
    Skin s = Skin(vec3(0.2), vec3(0.0), 0.0);
    if (kind == 2 || kind == 6) { // bands
        float storm = RAINY ? 2.0 : 1.0;
        vec4 turb = land(uv * vec2(5.0, 6.0) + seed + d.b * 0.25);
        float lat = q.y + (a.b - 0.5) * 0.075 * storm + (d.x - 0.5) * 0.010 * storm + (turb.b - 0.5) * 0.055 * storm;
        vec4 n = land(vec2(seed, lat * 0.9 + seed * 2.3)), m = land(vec2(seed + 0.4, lat * 3.7));
        bool cold = kind == 6;
        lat += (land(uv * vec2(6.0, 3.0) + seed).b - 0.5) * 0.045 * storm;
        vec3 pale = cold ? vec3(0.62, 0.55, 0.42) : vec3(0.60, 0.46, 0.30);
        vec3 deep = cold ? vec3(0.22, 0.20, 0.19) : vec3(0.23, 0.075, 0.028);
        s.albedo = mix(deep, pale, smoothstep(0.30, 0.68, n.x * 0.65 + m.x * 0.35));
        s.albedo = mix(s.albedo, vec3(0.72, 0.64, 0.50), smoothstep(0.62, 0.8, m.b) * 0.7);
        s.albedo *= 0.82 + 0.36 * d.b;
        // Fine streaks drawn along the bands, and a darker belt or two.
        s.albedo *= 0.70 + 0.62 * land(vec2(uv.x * 2.0 + seed, lat * 11.0)).x;
        s.albedo *= 1.0 - 0.45 * smoothstep(0.60, 0.72, land(vec2(seed + 0.7, lat * 2.1)).b);
        // One great storm.
        vec2 e = vec2(fract(uv.x - hash1(seed * 7.0) + 0.5) - 0.5, uv.y - 0.36) * vec2(5.5, 11.0);
        float eye = length(e);
        if (eye < 1.4) {
            float swirl = land(vec2(eye * 0.6 - atan(e.y, e.x) * 0.16, eye * 0.9)).b;
            s.albedo = mix(s.albedo, mix(vec3(0.40, 0.09, 0.03), vec3(0.62, 0.30, 0.14), swirl), smoothstep(1.4, 0.5, eye));
        }
        s.air = vec3(0.95, 0.68, 0.42);
    } else if (kind == 3) { // ocean and weather
        float shore = smoothstep(0.55, 0.60, a.x * 0.75 + d.x * 0.25);
        vec3 ground = mix(vec3(0.045, 0.075, 0.022), vec3(0.24, 0.15, 0.065), smoothstep(0.45, 0.72, d.b));
        s.albedo = mix(vec3(0.006, 0.028, 0.085), ground, shore);
        s.gloss = 1.0 - shore;
        vec4 w = land(uv * vec2(3.0, 2.0) + vec2(f.screen.z / 1800.0, seed * 3.0));
        float cloud = smoothstep(CLOUDY || RAINY ? 0.40 : 0.50, 0.78, w.b * 0.7 + d.x * 0.3);
        s.albedo = mix(s.albedo, vec3(0.78, 0.80, 0.82), cloud);
        s.gloss *= 1.0 - cloud;
        s.air = vec3(0.22, 0.50, 1.0);
    } else if (kind == 1) { // ice
        s.albedo = mix(vec3(0.30, 0.46, 0.60), vec3(0.82, 0.86, 0.88), smoothstep(0.30, 0.70, a.b));
        s.albedo *= 1.0 - 0.45 * smoothstep(0.035, 0.0, abs(a.x - 0.5)) - 0.25 * smoothstep(0.03, 0.0, abs(d.x - 0.5));
        s.albedo *= 0.9 + 0.2 * d.a;
        s.air = vec3(0.45, 0.70, 1.0);
        s.gloss = 0.25;
    } else if (kind == 4) { // rust
        s.albedo = mix(vec3(0.11, 0.028, 0.010), vec3(0.46, 0.18, 0.060), smoothstep(0.32, 0.70, a.x));
        s.albedo *= (0.55 + 0.9 * d.g) * (0.85 + 0.3 * d.a);
        s.air = vec3(0.85, 0.42, 0.22);
    } else { // moon rock
        vec4 big = land(uv * vec2(3.0, 1.5) + seed * 2.0);
        s.albedo = mix(vec3(0.07, 0.068, 0.064), vec3(0.30, 0.28, 0.25), smoothstep(0.30, 0.72, a.x));
        s.albedo *= (0.35 + 1.3 * big.g) * (0.5 + 1.0 * d.g) * (0.8 + 0.4 * d.a);
    }
    if (CLOUDY && kind != 3 && kind != 5) {
        float deck = smoothstep(0.52, 0.80, land(uv * vec2(3.0, 2.0) + seed + 0.5).b);
        s.albedo = mix(s.albedo, vec3(0.66), deck * 0.6);
    }
    return s;
}

// How far `px` lies in the ship's shadow, thrown onto whatever it passes.
float ship_shadow(vec2 px) {
    vec3 l = SUN;
    if (l.z < 0.0) return 0.0;
    vec2 c = SHIP.xy + vec2(-l.x, l.y) * SHIP.z * 2.1 + vec2(0.0, SHIP.z * 0.5);
    vec2 e = (px - c) / SHIP.z;
    float hull = length(e / vec2(1.15, 0.42)), dome = length((e - vec2(-0.1, -0.42)) / vec2(0.48));
    return smoothstep(1.12, 0.92, min(hull, dome)) * 0.55 * smoothstep(0.0, 0.3, l.z);
}

vec4 world(int i) {
    vec4 b = f.own[i * 2], m = f.own[i * 2 + 1];
    vec2 p = (gl_FragCoord.xy - b.xy) / b.z * vec2(1.0, -1.0);
    float px = 1.0 / b.z, d = length(p);
    int kind = int(b.w + 0.5);
    vec3 l = SUN, sun = sunlight();
    vec4 out_colour = vec4(0.0);
    float disc = clamp((1.0 - d) / px * 0.7 + 0.5, 0.0, 1.0);
    vec3 n = vec3(p, sqrt(max(1.0 - d * d, 0.0)));
    n = normalize(n);
    // The ring's plane, leaning.
    float tilt = m.y;
    vec3 axis = normalize(vec3(sin(tilt), cos(tilt), 0.34));
    Skin s = Skin(vec3(0.0), vec3(0.0), 0.0);
    if (disc > 0.0) {
        float ct = cos(tilt), st = sin(tilt);
        vec3 q = vec3(ct * n.x - st * n.y, st * n.x + ct * n.y, n.z);
        float spin = f.screen.z / 3600.0 * (kind == 5 ? 2.0 : 5.0);
        vec2 uv = vec2(atan(q.x, q.z) * 0.1591549 + spin, asin(clamp(q.y, -1.0, 1.0)) * 0.3183099 + 0.5);
        s = skin(kind, q, uv, m.x, b.z);
        float ndl = dot(n, l);
        if (kind == 5 || kind == 4) {
            // Craters stand up in the light: the slope of the crater map towards the sun.
            vec2 step_uv = vec2(3.0, 1.5);
            float h0 = land(uv * step_uv + m.x * 2.0).g, hx = land((uv + vec2(l.x, l.y) * 0.004) * step_uv + m.x * 2.0).g;
            ndl += (h0 - hx) * 2.6 * smoothstep(-0.1, 0.25, ndl);
        }
        float lit = smoothstep(-0.10, 0.55, ndl) * (0.30 + 0.70 * max(ndl, 0.0));
        if (m.z > 0.5) {
            float along = -dot(axis, n) / dot(axis, l);
            if (along > 0.0) lit *= 1.0 - 0.85 * ring(length(n + along * l), m.x).x;
        }
        vec3 lin = s.albedo * (sun * lit * 2.1 + 0.006);
        // The thin air: brightest at the lit limb, reddened at the terminator.
        float limb = pow(max(1.0 - n.z, 0.0), 2.6);
        float day = smoothstep(-0.25, 0.45, dot(n, l));
        lin = mix(lin, s.air * sun * day * 0.9, clamp(limb * 0.85, 0.0, 1.0) * step(0.001, dot(s.air, s.air)));
        lin += s.air * vec3(0.20, 0.05, 0.01) * smoothstep(0.25, 0.0, abs(dot(n, l))) * limb;
        lin += sun * s.gloss * pow(max(dot(reflect(-l, n), vec3(0.0, 0.0, 1.0)), 0.0), 40.0) * 0.55;
        lin *= 1.0 - ship_shadow(gl_FragCoord.xy);
        out_colour = vec4(shown(lin), 1.0) * disc;
    }
    if (d > 1.0 - px && d < 1.13 && kind != 5) {
        vec3 air = kind == 2 || kind == 6 ? vec3(0.95, 0.68, 0.42) : kind == 3 ? vec3(0.22, 0.50, 1.0)
            : kind == 4 ? vec3(0.85, 0.42, 0.22) : vec3(0.45, 0.70, 1.0);
        vec3 rim = vec3(p / max(d, 1e-4), 0.0);
        float day = smoothstep(-0.35, 0.6, dot(rim, l)) + 0.8 * smoothstep(0.0, -0.7, l.z);
        float glow = exp(-(max(d, 1.0) - 1.0) / 0.015) * clamp(day, 0.0, 1.0) * smoothstep(1.13, 1.08, d) * (1.0 - disc);
        out_colour += vec4(shown(air * sun * glow * 0.55), glow * 0.45);
    }
    if (m.z > 0.5) {
        float t = -dot(axis.xy, p) / axis.z;
        vec3 q = vec3(p, t);
        vec2 r = ring(length(q), m.x);
        if (r.x > 0.0 && (d >= 1.0 || t > n.z)) {
            float along = dot(q, l);
            float shade = along < 0.0 && dot(q, q) - along * along < 1.0 ? 0.08 : 1.0;
            vec3 lin = mix(vec3(0.20, 0.13, 0.08), vec3(0.60, 0.50, 0.36), r.y) * sun
                * (0.25 + 1.1 * abs(dot(axis, l))) * shade * (1.0 - ship_shadow(gl_FragCoord.xy));
            out_colour = vec4(shown(lin), 1.0) * r.x + out_colour * (1.0 - r.x);
        }
    }
    return out_colour * m.w;
}

void main() {
    // The lower part of Home stands back for the words there.
    float low = 1.0 - 0.30 * f.views.x * smoothstep(0.62, 0.92, gl_FragCoord.y / f.screen.y);
    if (quad < 80) {
        float d = length(at);
        float a = smoothstep(1.0, 0.25, d) * (0.25 + 0.6 * hash1(float(quad) + 13.0)) * DIM;
        vec3 tone = mix(vec3(1.0, 0.90, 0.78), vec3(0.82, 0.88, 1.0), hash1(float(quad) + 29.0));
        colour = vec4(tone * a, a);
    } else if (quad == 80) {
        vec3 l = SUN, sun = sunlight();
        float there = smoothstep(-0.45, 0.05, l.z) * DIM;
        float d = length(at) * 0.46 / 0.155; // in the disc's radii
        if (d > 2.9 || there <= 0.0) discard;
        vec2 on = at * 0.46 / 0.155;
        vec4 g = land(on * 0.55 + vec2(f.screen.z / 900.0, 0.0)), h = land(on * 1.7 - vec2(0.0, f.screen.z / 720.0));
        float disc = smoothstep(1.025, 0.975, d);
        float cells = smoothstep(0.30, 0.75, h.x * 0.6 + g.b * 0.4);
        vec3 face = mix(vec3(0.95, 0.24, 0.01), vec3(1.0, 0.74, 0.22), cells) * (0.85 + 0.4 * h.a);
        face += vec3(0.9, 0.65, 0.30) * smoothstep(0.62, 0.82, h.b) * 0.7;
        face = mix(face, vec3(1.0, 0.95, 0.74), pow(max(1.0 - d * d, 0.0), 1.5) * 0.55);
        face += vec3(0.5, 0.25, 0.03) * smoothstep(0.75, 1.0, d);
        face *= mix(vec3(1.0), sun, 0.4);
        // The corona: a tight bright ring and a ragged reach, gone well before the quad's edge.
        float out_by = max(d - 1.0, 0.0);
        float tongue = land(vec2(atan(on.y, on.x) * 0.48, d * 0.22 - f.screen.z / 240.0)).x;
        float corona = (exp(-out_by * 9.0) * 0.65 + exp(-out_by * 2.4) * 0.45 * smoothstep(0.25, 0.8, tongue)) * smoothstep(2.9, 1.5, d) * (1.0 - disc);
        colour = vec4(face * disc + vec3(1.0, 0.52, 0.13) * corona, disc + corona * 0.45) * there;
    } else {
        int i = quad - 81;
        colour = world(i);
        // A coming world keeps its light; the rest stand back behind lists and apps.
        // Behind the time the sky stands back, so the figures always read.
        vec2 from = f.clock.xy * f.screen.xy, to = from + f.clock.zw * f.screen.xy;
        float out_by = length(max(max(from - gl_FragCoord.xy, gl_FragCoord.xy - to), 0.0));
        float hush = f.clock.z > 0.0 ? 1.0 - 0.55 * smoothstep(f.screen.x * 0.12, 0.0, out_by) * f.views.x : 1.0;
        colour.rgb *= (f.own[i * 2 + 1].w > 1.5 ? 1.0 : DIM) * low * hush;
        colour.a = min(colour.a, 1.0);
    }
}
