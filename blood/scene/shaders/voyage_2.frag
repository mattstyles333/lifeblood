#version 450
#extension GL_GOOGLE_include_directive : require
#include "voyage.glsl"

// The ship: ivory enamel and steel, a glass canopy and a warm engine. Marched as a solid, seen straight on.
layout(location = 0) in vec2 at;
layout(location = 1) flat in vec4 pose;
layout(location = 2) flat in int quad;
layout(location = 0) out vec4 colour;

float ellipsoid(vec3 p, vec3 r) {
    float k0 = length(p / r), k1 = length(p / (r * r));
    return k0 * (k0 - 1.0) / max(k1, 1e-4);
}
float box(vec3 p, vec3 b, float r) {
    vec3 q = abs(p) - b + r;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r;
}
// A cone along x from `a` (radius ra) to `b` (radius rb).
float cone(vec3 p, float a, float b, float ra, float rb) {
    float h = clamp((p.x - a) / (b - a), 0.0, 1.0);
    return (length(vec3(p.x - mix(a, b, h), p.yz)) - mix(ra, rb, h)) * 0.95;
}

// Distance and what it is: 1 enamel, 2 steel, 3 the dark of the cockpit and vents, 4 the engine's glow.
vec2 map(vec3 p) {
    vec2 m = vec2(ellipsoid(p - vec3(-0.02, -0.04, 0.0), vec3(1.04, 0.47, 0.60)), 1.0);
    m.x = max(m.x, -(length((p - vec3(-0.1, 0.52, 0.0)) * vec3(1.0, 1.3, 1.0)) - 0.46)); // the cockpit's well
    float d = cone(p - vec3(0.0, -0.05, 0.0), 0.90, 1.34, 0.25, 0.045);
    if (d < m.x) m = vec2(d, 2.0);
    vec3 q = p - vec3(-0.1, 0.355, 0.0);
    d = length(vec2(length(q.xz) - 0.50, q.y)) - 0.048; // the collar
    if (d < m.x) m = vec2(d, 2.0);
    q = p - vec3(-1.05, -0.04, 0.0);
    d = max(length(q.yz) - 0.27, abs(q.x) - 0.13) - 0.015;
    d = max(d, -(max(length(q.yz) - 0.19, abs(q.x + 0.14) - 0.09)));
    if (d < m.x) m = vec2(d, 2.0);
    d = length(q - vec3(-0.04, 0.0, 0.0)) - 0.16;
    if (d < m.x) m = vec2(d, 4.0);
    q = vec3(p.x + 0.42 + abs(p.z) * 0.45, p.y + 0.14 + abs(p.z) * 0.10, abs(p.z) - 0.68);
    d = box(q, vec3(0.26, 0.038, 0.30), 0.036); // wings, swept
    if (d < m.x) m = vec2(d, 1.0);
    q = p - vec3(-0.80, 0.42, 0.0);
    q.x += q.y * 0.55;
    d = box(q, vec3(0.17, 0.27, 0.034), 0.033); // the fin
    if (d < m.x) m = vec2(d, 1.0);
    return m;
}

// What a mirror on the ship sees, towards `d` as the screen has it: black, the sun, the lit worlds below and a soft
// window of light before and above.
vec3 around(vec3 d, vec3 sun) {
    vec3 c = vec3(0.012, 0.013, 0.018);
    float s = max(dot(d, key(0.45)), 0.0);
    c += sun * (pow(s, 40.0) * 1.6 + pow(s, 5.0) * 0.30);
    c += vec3(0.34, 0.20, 0.10) * (1.0 - smoothstep(-0.75, 0.05, d.y));
    c += vec3(0.60, 0.58, 0.55) * smoothstep(0.55, 0.98, dot(d, normalize(vec3(-0.35, 0.60, 0.72))));
    c += vec3(0.16, 0.15, 0.15) * smoothstep(-0.1, 0.5, d.y) * max(d.z, 0.0);
    return c;
}

mat3 turned(float yaw, float pitch, float roll) {
    float cy = cos(yaw), sy = sin(yaw), cp = cos(pitch), sp = sin(pitch), cr = cos(roll), sr = sin(roll);
    mat3 y = mat3(cy, 0.0, -sy, 0.0, 1.0, 0.0, sy, 0.0, cy);
    mat3 x = mat3(1.0, 0.0, 0.0, 0.0, cp, sp, 0.0, -sp, cp);
    mat3 z = mat3(cr, sr, 0.0, -sr, cr, 0.0, 0.0, 0.0, 1.0);
    return z * x * y;
}

void main() {
    mat3 m = turned(pose.x, pose.y, pose.z), back = transpose(m);
    float px = 1.0 / pose.w;
    vec3 ro = back * vec3(at, 3.0), rd = back * vec3(0.0, 0.0, -1.0);
    vec3 l = back * key(0.45), sun = sunlight();
    float dim = quad >= 6 ? 1.0 - 0.6 * f.views.z : DIM;
    vec4 out_colour = vec4(0.0);
    // Before the pilot only the canopy's patch: elsewhere the pass behind them has drawn the same.
    vec3 dome = m * vec3(-0.1, 0.355, 0.0);
    if (quad == 7 && any(greaterThan(abs(at - dome.xy), vec2(0.62, 0.74)))) discard;

    // The engine's flame behind it, in the screen's own plane.
    vec3 jet = m * vec3(-1.0, 0.0, 0.0), mouth = m * vec3(-1.20, -0.04, 0.0);
    vec2 along = at - mouth.xy;
    float reach = max(length(jet.xy), 0.2);
    vec2 ahead = jet.xy / reach;
    float s = dot(along, ahead), off = abs(dot(along, vec2(-ahead.y, ahead.x)));
    float flicker = 0.92 + 0.08 * sin(f.screen.z * 21.0 + float(quad) * 2.0) * sin(f.screen.z * 13.0);
    float burn = 1.0 - 0.7 * f.mood.x; // it idles while you are asked
    float wide = 0.10 + 0.04 * clamp(s, 0.0, 1.0);
    float flame = s > -0.05 ? exp(-off * off / (wide * wide)) * exp(-max(s, 0.0) * 0.85 / (burn + 0.1)) * flicker * 1.3 : 0.0;
    float core = s > -0.05 ? exp(-off * off / (wide * wide * 0.30)) * exp(-max(s, 0.0) * 1.6 / (burn + 0.1)) * 1.4 : 0.0;
    flame *= smoothstep(-0.05, 0.08, s) * (1.0 - smoothstep(1.5, 1.9, length(at)));

    // March only what a ray can touch.
    float t = 1.2, nearest = 1e3;
    vec2 hit = vec2(-1.0);
    // The hull, wings and fin lie inside this box: a ray that misses it is not marched, the others start at it.
    vec3 inv = 1.0 / (rd + 1e-5);
    vec3 one = (vec3(-1.27, -0.55, -1.02) - ro) * inv, two = (vec3(1.38, 0.73, 1.02) - ro) * inv;
    vec3 enter = min(one, two), leave = max(one, two);
    float from = max(max(enter.x, enter.y), enter.z), to = min(min(leave.x, leave.y), leave.z);
    if (from < to) {
        t = max(t, from);
        for (int i = 0; i < 56; i++) {
            vec3 p = ro + rd * t;
            vec2 h = map(p);
            nearest = min(nearest, h.x);
            if (h.x < px * 0.35) { hit = vec2(t, h.y); break; }
            t += h.x * 0.85;
            if (t > to) break;
        }
    }
    float cover = hit.x > 0.0 ? 1.0 : clamp(1.0 - nearest / px, 0.0, 1.0);
    if (cover > 0.0 && hit.x < 0.0) { hit = vec2(t, 0.0); }
    if (hit.x > 0.0 && hit.y > 0.5) {
        vec3 p = ro + rd * hit.x;
        vec2 e = vec2(1.0, -1.0) * 0.004;
        vec3 n = normalize(e.xyy * map(p + e.xyy).x + e.yyx * map(p + e.yyx).x + e.yxy * map(p + e.yxy).x
            + e.xxx * map(p + e.xxx).x);
        int what = int(hit.y + 0.5);
        // Before the pilot: all but the well they sit in and the far side of its collar.
        if (quad == 7 && p.y > 0.12 && length(p.xz - vec2(-0.1, 0.0)) < 0.57 && (p.z < 0.12 || length((p - vec3(-0.1, 0.52, 0.0)) * vec3(1.0, 1.3, 1.0)) < 0.475))
            cover = 0.0;
        vec3 v = -rd, up = back * vec3(0.0, 1.0, 0.0);
        // Crevices and the underside stay dark: how open it is a short way out.
        float open_to = clamp(map(p + n * 0.16).x / 0.16, 0.0, 1.0) * 0.65 + 0.35;
        float diffuse = max(dot(n, l), 0.0);
        float under = smoothstep(-0.9, 0.5, dot(n, up));
        float rim = pow(1.0 - max(dot(n, v), 0.0), 3.0);
        vec3 lin;
        if (what == 1) {
            vec3 albedo = vec3(0.86, 0.83, 0.71);
            // Panel seams with a lit lip, rivets standing along them, and the vent on the side.
            float seam = min(abs(p.x - 0.52), min(abs(p.x + 0.60), abs(p.y + 0.17)));
            albedo *= 1.0 - 0.62 * (1.0 - smoothstep(0.003, 0.010 + px * 0.6, seam));
            albedo *= 1.0 + 0.22 * (1.0 - smoothstep(0.0, px * 1.2, abs(seam - 0.020)));
            vec2 rivet = vec2(abs(p.x - 0.52) - 0.060, mod(p.y, 0.13) - 0.065);
            float stud = (1.0 - smoothstep(0.018, 0.024, length(rivet))) * step(abs(p.y), 0.32) * step(p.x, 0.75);
            albedo *= 1.0 + stud * clamp(-(rivet.x - rivet.y) * 34.0, -0.45, 0.45);
            vec2 vent = vec2(p.x - 0.10, p.y + 0.29);
            if (abs(vent.x) < 0.17 && abs(vent.y) < 0.085 && p.z > 0.0) albedo *= 0.12 + 0.88 * step(0.45, fract(vent.y * 17.0));
            // Long in service: cloudy enamel, dirt run back from the seams, and chips down to the steel along them.
            vec4 age = land(vec2(p.x * 0.55, p.y * 0.9 + p.z * 0.7) + 0.21);
            float streak = land(vec2(p.x * 0.22, (p.y + p.z) * 3.2)).b;
            albedo *= 0.88 + 0.22 * age.r;
            albedo *= 1.0 - 0.22 * smoothstep(0.55, 0.85, streak) * (1.0 - smoothstep(0.0, 0.55, p.y + 0.1));
            albedo *= 1.0 - 0.20 * (1.0 - smoothstep(0.0, 0.09, seam)) * age.g;
            float near_seam = 1.0 - smoothstep(0.0, 0.075, seam) + smoothstep(0.55, 0.95, abs(p.z) + max(-p.x - 0.6, 0.0));
            float chip = smoothstep(0.70, 0.76, land(p.xy * 2.6 + p.z * 1.7).g * 0.75 + near_seam * 0.22);
            albedo = mix(albedo, vec3(0.20, 0.19, 0.18), chip);
            albedo *= 0.95 + 0.10 * age.a;
            // The cockpit's inside.
            if (length((p - vec3(-0.1, 0.52, 0.0)) * vec3(1.0, 1.3, 1.0)) < 0.475) albedo = vec3(0.05, 0.035, 0.03);
            lin = albedo * (sun * diffuse * 1.35 * (0.5 + 0.5 * open_to) + (vec3(0.035, 0.034, 0.040) + vec3(0.13, 0.12, 0.11) * under) * open_to);
            vec3 r = reflect(-v, n);
            lin += around(m * r, sun) * (0.13 + 0.62 * rim + 0.25 * chip) * open_to;
            lin += sun * (pow(max(dot(r, l), 0.0), 30.0) * 0.32 + pow(max(dot(r, l), 0.0), 220.0) * 2.2) * (1.0 - 0.7 * chip) * open_to;
        } else if (what == 2) {
            // Brushed steel: what it mirrors, drawn out round the ship's length.
            float around_it = atan(p.z, p.y + 0.05);
            vec4 g = land(vec2(p.x * 0.35, around_it * 3.0));
            vec3 r = reflect(-v, normalize(n + (vec3(0.0, p.y + 0.05, p.z)) * (g.g - 0.5) * 0.35));
            lin = vec3(0.50, 0.49, 0.47) * (around(m * r, sun) * 1.35 + sun * diffuse * 0.25 + 0.015) * (0.80 + 0.40 * g.g) * open_to;
        } else if (what == 4) {
            lin = mix(vec3(1.6, 0.62, 0.14), vec3(2.2, 1.9, 1.5), 1.0 - smoothstep(0.0, 0.11, length((p - vec3(-1.09, -0.04, 0.0)).yz))) * flicker * burn + 0.05;
        } else {
            lin = vec3(0.004);
        }
        // A warm edge where the sun gets round it.
        lin += sun * rim * 0.75 * smoothstep(-0.25, 0.55, dot(n, l)) * open_to * (what == 4 ? 0.0 : 0.6);
        lin += vec3(0.9, 0.35, 0.08) * (1.0 - smoothstep(-1.15, -0.55, p.x)) * max(-n.x, 0.0) * burn;
        out_colour = vec4(shown(lin), 1.0) * cover;
    }
    // The flame shows where the hull doesn't hide it.
    vec3 hot = mix(vec3(1.0, 0.40, 0.07), vec3(1.0, 0.80, 0.48), flame);
    hot = mix(hot, vec3(1.0, 0.98, 0.92), min(core, 1.0));
    flame = min(max(flame, core * smoothstep(-0.05, 0.08, s)), 1.0);
    core = min(core, 1.0);
    if (quad == 7) flame = 0.0; // it was laid behind already
    out_colour += vec4(hot * flame, flame * 0.7) * (1.0 - out_colour.a);

    // The canopy: a glass dome on the collar. Clear over its pilot; a bright edge and one window of light, high up.
    vec2 q = (at - dome.xy) / vec2(0.54, 0.66);
    float rr = length(q);
    if (rr < 1.0 + px * 2.0 && quad != 6) {
        vec3 n = vec3(q, sqrt(max(1.0 - rr * rr, 0.0)));
        float above = smoothstep(-0.02, 0.03, dot(back * n, vec3(0.0, 1.0, 0.0)));
        float inside = clamp((1.0 - rr) * 0.54 / px + 0.5, 0.0, 1.0);
        float edge = smoothstep(0.78, 1.0, rr);
        // The window of light: a short thick arc near the top, on the sun's side.
        float turn = atan(q.x, q.y);
        float shine = (1.0 - smoothstep(0.015, 0.075, abs(rr - 0.82))) * (1.0 - smoothstep(0.10, 0.42, abs(turn - 0.72)));
        float lit = max(dot(normalize(q + 1e-4), SUNWARD), 0.0);
        float a = clamp(edge * edge * (0.28 + 0.62 * lit) + (1.0 - smoothstep(0.0, 0.030, abs(rr - 0.975))) * 0.45 + shine * 0.85, 0.0, 0.92)
            * above * inside;
        vec3 tone = mix(vec3(0.62, 0.64, 0.68), sun, lit * edge);
        tone = mix(tone, vec3(1.0, 0.98, 0.95), shine);
        out_colour = vec4(tone * a, a) + out_colour * (1.0 - a);
    }
    if (out_colour.a <= 0.002 && out_colour.r <= 0.002) discard;
    colour = vec4(out_colour.rgb * dim, out_colour.a * (quad == 5 ? 1.0 - smoothstep(0.7, 1.0, f.own[12].x) : 1.0));
    if (quad == 5) colour.rgb *= 1.0 - smoothstep(0.7, 1.0, f.own[12].x);
}
