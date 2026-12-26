#version 450
#extension GL_GOOGLE_include_directive : require
#include "voyage.glsl"

layout(location = 0) in vec2 at;
layout(location = 1) flat in int quad;
layout(location = 2) flat in vec4 ball;
layout(location = 0) out vec4 colour;

vec3 lin_of(vec3 c) { return c * (c * 0.55 + c * c * 0.45 + 0.0) + c * c * 0.0; }

// The ring at `rr` radii from the planet's middle: how much is there, and its tone.
vec2 ring(float rr) {
    if (rr < 1.26 || rr > 2.34) return vec2(0.0);
    vec4 t = chart(RINGS, vec2((rr - 1.25) / 1.10, 0.5));
    return t.rg;
}

struct Skin { vec3 albedo; vec3 air; float gloss; vec2 slope; };

// `uv`: a half turn of the world one across, pole to pole one down.
Skin skin(int kind, vec2 uv, float seed, float r) {
    Skin s = Skin(vec3(0.2), vec3(0.0), 0.0, vec2(0.0));
    bool small = r < f.screen.x * 0.24;
    if (!MAPS) {
        s.albedo = kind == 3 ? vec3(0.02, 0.06, 0.14) : kind == 4 ? vec3(0.22, 0.08, 0.03) : kind == 1 ? vec3(0.06, 0.16, 0.26)
            : kind == 5 ? vec3(0.16) : vec3(0.30, 0.18, 0.09);
        return s;
    }
    if (kind == 2 || kind == 6 || kind == 1) { // bands: warm, pale, or the cold blue one
        float spin = f.screen.z / 3600.0 * 2.0;
        vec3 c = chart(GIANT, vec2(uv.x + 0.46 + spin, uv.y)).rgb;
        float grain = land(uv * vec2(7.0, 5.0) + seed).g - 0.5;
        float lum = dot(c, vec3(0.30, 0.56, 0.14));
        if (kind == 6) c = mix(c, vec3(1.03, 0.98, 0.86) * lum, 0.62) * 1.04;
        if (kind == 1) c = mix(vec3(0.07, 0.17, 0.30), vec3(0.62, 0.80, 0.85), smoothstep(0.1, 0.9, lum * 0.55 + chart(GIANT, vec2(uv.x * 0.5 + seed, uv.y)).g * 0.45));
        c *= 1.0 + grain * 0.14;
        s.albedo = c * c;
        s.air = kind == 1 ? vec3(0.45, 0.75, 1.0) : vec3(1.0, 0.70, 0.42);
    } else if (kind == 3) { // ocean and weather
        float spin = f.screen.z / 3600.0;
        vec2 p = vec2(uv.x + 0.55 + seed * 0.13 + spin, uv.y);
        vec4 t = small ? chart(OCEAN_SMALL, p) : chart(OCEANS, p);
        if (!small) t.rgb *= 0.94 + 0.12 * land(uv * vec2(9.0, 6.0)).g;
        if (CLOUDY || RAINY) t.rgb = mix(t.rgb, vec3(0.72), smoothstep(0.35, 0.75, land(uv * vec2(2.0, 1.0) + seed).b) * 0.7);
        s.albedo = t.rgb * t.rgb;
        s.gloss = t.a;
        s.air = vec3(0.24, 0.52, 1.0);
    } else { // rock: a moon, or a rust world
        vec2 p = vec2(uv.x + seed * 0.37 + f.screen.z / 3600.0, uv.y);
        vec4 t = small ? chart(MOON_SMALL, p) : chart(MOONS, p);
        s.slope = (t.ba - 0.5) / 0.34;
        float grain = land(uv * vec2(8.0, 6.0) + seed).g;
        float tone = t.r * (small ? 1.0 : 0.82 + 0.36 * grain);
        if (kind == 4) {
            float wide = land(uv * vec2(1.0, 1.0) + seed).r, dry = land(uv * vec2(4.0, 3.0) + seed * 2.0).r;
            vec3 c = mix(vec3(0.075, 0.026, 0.013), vec3(0.42, 0.17, 0.062), smoothstep(0.30, 0.70, wide * 0.6 + dry * 0.4));
            s.albedo = c * (0.20 + 1.75 * t.r);
            s.air = vec3(0.90, 0.46, 0.24);
            if (!small) {
                // Canyons: dark floors, one wall in the sun.
                vec2 one = vec2(1.5 / MOONS.z, 0.0);
                float cut = t.g;
                vec2 wall = vec2(chart(MOONS, p - one).g - chart(MOONS, p + one).g, chart(MOONS, p + one.yx * 2.0).g - chart(MOONS, p - one.yx * 2.0).g);
                s.slope += wall * 1.6;
                s.albedo *= 1.0 - 0.55 * cut;
            }
        } else {
            s.albedo = vec3(1.0, 0.99, 0.96) * tone * tone * 0.90;
        }
    }
    return s;
}

vec4 world(int i) {
    vec4 b = f.own[i * 2], m = f.own[i * 2 + 1];
    vec2 p = (gl_FragCoord.xy - b.xy) / b.z * vec2(1.0, -1.0);
    float px = 1.0 / b.z, d = length(p);
    int kind = int(b.w + 0.5);
    vec3 l = m.z < -0.5 ? normalize(vec3(-0.55, 0.52, 0.40)) : LIGHT, sun = sunlight();
    vec4 out_colour = vec4(0.0);
    float disc = clamp((1.0 - d) / px * 0.8 + 0.5, 0.0, 1.0);
    vec3 n = normalize(vec3(p, sqrt(max(1.0 - d * d, 0.0))));
    // The ring's plane, leaning; we look at it from below.
    float tilt = m.y;
    vec3 axis = normalize(vec3(sin(tilt), cos(tilt), -0.46));
    float ring_t = 0.0;
    vec2 rg = vec2(0.0);
    vec3 rq = vec3(0.0);
    if (m.z > 0.5) {
        ring_t = -dot(axis.xy, p) / axis.z;
        rq = vec3(p, ring_t);
        rg = ring(length(rq));
    }
    bool covered = rg.x > 0.9 && ring_t > n.z && d < 1.0;
    if (disc > 0.0 && !covered) {
        float ct = cos(tilt * 0.8), st = sin(tilt * 0.8);
        vec3 q = vec3(ct * n.x - st * n.y, st * n.x + ct * n.y, n.z);
        vec2 uv = vec2(atan(q.x, q.z) * 0.3183099, 0.5 - asin(clamp(q.y, -1.0, 1.0)) * 0.3183099);
        Skin s = skin(kind, uv, m.x, b.z);
        vec3 nn = n;
        if (s.slope != vec2(0.0)) {
            vec3 east = normalize(vec3(n.z, 0.0, -n.x)), north = cross(n, east);
            nn = normalize(n - (east * s.slope.x + north * s.slope.y) * 0.55);
        }
        float ndl = dot(nn, l), round_ndl = dot(n, l);
        bool air = dot(s.air, s.air) > 0.0;
        float lit = air ? smoothstep(-0.08, 0.30, round_ndl) * (0.10 + 0.90 * max(ndl, 0.0))
            : max(ndl, 0.0) * smoothstep(-0.02, 0.14, round_ndl);
        if (m.z > 0.5) {
            float along = -dot(axis, n) / dot(axis, l);
            if (along > 0.0) lit *= 1.0 - 0.95 * min(ring(length(n + along * l)).x * 1.3, 1.0);
        }
        lit *= 1.0 - 0.6 * ship_shadow(gl_FragCoord.xy) * step(f.screen.x * 0.3, b.z);
        vec3 lin = s.albedo * (sun * lit * 3.1 + vec3(0.0003, 0.0004, 0.0007));
        if (air) {
            // The thin air: a soft veil towards the lit limb, reddened where day ends.
            float limb = pow(max(1.0 - n.z, 0.0), 2.4);
            float day = smoothstep(-0.20, 0.55, round_ndl);
            lin = mix(lin, s.air * sun * day * 0.45, clamp(limb * 0.75, 0.0, 0.70));
            lin += s.air * vec3(0.10, 0.028, 0.008) * smoothstep(0.22, 0.0, abs(round_ndl - 0.03)) * (0.25 + limb);
        }
        if (s.gloss > 0.0) lin += sun * s.gloss * pow(max(dot(reflect(-l, n), vec3(0.0, 0.0, 1.0)), 0.0), 24.0) * 0.40;
        out_colour = vec4(shown(lin), 1.0) * disc;
    }
    // The bright thread of air just off the lit limb.
    if (d > 1.0 - px && d < 1.13 && kind != 5) {
        vec3 air = kind == 3 ? vec3(0.24, 0.52, 1.0) : kind == 1 ? vec3(0.45, 0.75, 1.0) : kind == 4 ? vec3(0.90, 0.46, 0.24) : vec3(1.0, 0.72, 0.45);
        float day = smoothstep(-0.25, 0.75, dot(vec3(p / max(d, 1e-4), 0.0), l));
        float thick = max(0.008, px * 1.5);
        float glow = (exp(-abs(d - 1.0) / thick) * 0.80 + exp(-max(d - 1.0, 0.0) / 0.022) * 0.09) * day * smoothstep(1.13, 1.07, d) * (1.0 - disc * 0.5);
        out_colour.rgb += shown(air * sun * glow * 0.75) * (1.0 - out_colour.a * 0.5);
        out_colour.a = max(out_colour.a, glow * 0.4);
    }
    if (rg.x > 0.0 && (d >= 1.0 || ring_t > n.z)) {
        float along = dot(rq, l);
        float shade = along < 0.0 ? mix(0.05, 1.0, smoothstep(0.99, 1.02, dot(rq, rq) - along * along)) : 1.0;
        vec3 c = mix(vec3(0.13, 0.08, 0.05), vec3(0.68, 0.55, 0.40), rg.y);
        c *= 0.90 + 0.20 * land(vec2(length(rq) * 3.0, atan(rq.x, rq.z) * 2.0)).a;
        vec3 lin = c * sun * (0.22 + 1.05 * abs(dot(axis, l))) * shade * (1.0 - 0.6 * ship_shadow(gl_FragCoord.xy));
        out_colour = vec4(shown(lin), 1.0) * rg.x + out_colour * (1.0 - rg.x);
    }
    return out_colour * clamp(m.w, 0.0, 1.0);
}

vec4 sun_disc() {
    vec3 l = SUN;
    float there = smoothstep(-0.55, -0.05, l.z) * DIM;
    vec2 on = at * (0.64 / 0.235); // in the disc's radii
    float d = length(on);
    if (d > 2.5 || there <= 0.0) return vec4(0.0);
    float disc = clamp((1.0 - d) * f.screen.x * 0.235 * 0.45 + 0.5, 0.0, 1.0);
    vec4 face = vec4(0.0);
    if (d < 1.02) {
        vec3 n = vec3(on, sqrt(max(1.0 - d * d, 0.0)));
        vec2 uv = on / (n.z + 1.25);
        float turn = f.screen.z / 3600.0 * 3.0;
        float a = chart(SUNS, uv * 0.72 + vec2(turn, 0.0)).r;
        float b = chart(SUNS, uv * 0.31 + vec2(0.37, turn)).r;
        float heat = clamp((MAPS ? a * 0.66 + b * 0.44 : 0.66) * 1.05 - 0.22 + pow(n.z, 2.0) * 0.12, 0.0, 1.0);
        vec3 c = mix(vec3(0.62, 0.17, 0.015), vec3(0.97, 0.50, 0.09), smoothstep(0.10, 0.52, heat));
        c = mix(c, vec3(1.0, 0.76, 0.34), smoothstep(0.52, 0.86, heat));
        c = mix(c, vec3(1.0, 0.93, 0.72), smoothstep(0.84, 1.0, heat));
        c *= 0.78 + 0.22 * smoothstep(0.0, 0.55, n.z);
        c += vec3(0.30, 0.13, 0.0) * pow(1.0 - n.z, 3.0);
        face = vec4(c, 1.0) * disc;
    }
    // A soft corona with a few reaching tongues, gone well before the quad's edge.
    float out_by = max(d - 1.0, 0.0);
    float tongue = chart(SUNS, vec2(atan(on.y, on.x) * 0.3183 * 2.0, d * 0.09 - f.screen.z / 3600.0 * 5.0)).b;
    float glow = (exp(-out_by * 22.0) * 0.75 + exp(-out_by * 7.0) * (0.04 + 0.24 * smoothstep(0.45, 0.8, tongue))) * smoothstep(2.5, 1.3, d);
    vec3 halo = mix(vec3(1.0, 0.36, 0.05), vec3(1.0, 0.72, 0.30), exp(-out_by * 14.0));
    face += vec4(halo * glow, glow * 0.35) * (1.0 - face.a);
    return face * there;
}

void main() {
    // Home's words stand on the night side: under the ship the worlds are lit only towards the lower right, on a
    // slanting terminator. The lists of Sessions have them quieter still.
    vec2 uv = gl_FragCoord.xy / f.screen.xy;
    float lit = smoothstep(-0.05, 0.24, (uv.x - 0.62) * 0.60 + (uv.y - 0.66) * 1.40);
    float words = smoothstep(0.38, 0.47, uv.y) * (1.0 - lit);
    float low = (1.0 - (0.88 + 0.06 * f.mood.x) * f.views.x * words) * (1.0 - 0.45 * f.views.y * smoothstep(0.10, 0.40, uv.y))
        * (1.0 - 0.55 * f.views.x * smoothstep(0.72, 0.92, uv.y)); // the dock and Search, without a band
    if (quad < 80) {
        float d = length(at);
        float a = smoothstep(1.0, 0.55, d) * (0.40 + 0.6 * hash1(float(quad) + 13.0)) * DIM;
        vec3 tone = mix(vec3(1.0, 0.90, 0.78), vec3(0.82, 0.88, 1.0), hash1(float(quad) + 29.0));
        colour = vec4(tone * a, a);
    } else if (quad == 80) {
        colour = sun_disc();
        if (colour.a <= 0.0) discard;
    } else if (quad < 87) {
        int i = quad - 81;
        colour = world(i);
        // A coming world keeps its light; the rest stand back behind lists and apps.
        bool coming = f.own[i * 2 + 1].z < -0.5;
        colour.rgb *= coming ? max(f.views.x, DIM) : DIM * low;
        colour.a = min(colour.a, 1.0);
    } else {
        vec2 p = at * 1.1;
        float d = length(p), cover = clamp((1.0 - d) * ball.z + 0.5, 0.0, 1.0);
        if (cover <= 0.0) discard;
        vec3 n = vec3(p, sqrt(max(1.0 - d * d, 0.0)));
        vec4 t = chart(MOON_SMALL, p * 0.12 + float(quad) * 0.173);
        vec3 tint = quad == 89 ? vec3(0.9, 0.52, 0.30) : quad == 91 ? vec3(0.95, 0.80, 0.60) : vec3(0.75, 0.72, 0.68);
        vec3 lin = tint * t.r * sunlight() * max(dot(n, normalize(vec3(-0.55, 0.52, 0.40))), 0.0) * 1.4 + 0.003;
        colour = vec4(shown(lin), 1.0) * cover * ball.w * DIM;
    }
}
