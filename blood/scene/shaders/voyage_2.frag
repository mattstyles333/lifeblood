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
    vec3 l = back * SUN, sun = sunlight();
    float dim = quad >= 6 ? 1.0 - 0.6 * f.views.z : DIM;
    vec4 out_colour = vec4(0.0);

    // The engine's flame behind it, in the screen's own plane.
    vec3 jet = m * vec3(-1.0, 0.0, 0.0), mouth = m * vec3(-1.20, -0.04, 0.0);
    vec2 along = at - mouth.xy;
    float reach = max(length(jet.xy), 0.2);
    vec2 ahead = jet.xy / reach;
    float s = dot(along, ahead), off = abs(dot(along, vec2(-ahead.y, ahead.x)));
    float flicker = 0.92 + 0.08 * sin(f.screen.z * 21.0 + float(quad) * 2.0) * sin(f.screen.z * 13.0);
    float burn = 1.0 - 0.7 * f.mood.x; // it idles while you are asked
    float wide = 0.11 + 0.05 * clamp(s, 0.0, 1.0);
    float flame = s > -0.05 ? exp(-off * off / (wide * wide)) * exp(-max(s, 0.0) * 3.2 / (burn + 0.1)) * flicker : 0.0;
    flame *= smoothstep(-0.05, 0.08, s) * smoothstep(1.9, 1.3, length(at));

    // March only what a ray can touch.
    float t = 1.2, nearest = 1e3;
    vec2 hit = vec2(-1.0);
    if (length(at) < 1.55) {
        for (int i = 0; i < 56; i++) {
            vec3 p = ro + rd * t;
            vec2 h = map(p);
            nearest = min(nearest, h.x);
            if (h.x < px * 0.35) { hit = vec2(t, h.y); break; }
            t += h.x * 0.85;
            if (t > 4.8) break;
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
        vec3 albedo = what == 1 ? vec3(0.78, 0.70, 0.55) : what == 2 ? vec3(0.36, 0.36, 0.37) : vec3(0.03);
        float gloss = what == 1 ? 0.5 : 1.0;
        if (what == 1) {
            // Panel seams, rivets along them, and the vent on the side.
            float seam = min(abs(p.x - 0.52), min(abs(p.x + 0.60), abs(p.y + 0.17)));
            albedo *= 1.0 - 0.45 * smoothstep(0.012 + px * 0.5, 0.004, seam);
            float dot_at = length(vec2(abs(abs(p.x - 0.52) - 0.055), mod(p.y, 0.15) - 0.075));
            albedo *= 1.0 - 0.4 * smoothstep(0.022, 0.012, dot_at) * step(abs(p.y), 0.3);
            vec2 v = vec2(p.x - 0.10, p.y + 0.29);
            if (abs(v.x) < 0.17 && abs(v.y) < 0.085 && p.z > 0.0) albedo *= 0.22 + 0.78 * step(0.45, fract(v.y * 17.0));
            // The cockpit's inside.
            if (length((p - vec3(-0.1, 0.52, 0.0)) * vec3(1.0, 1.3, 1.0)) < 0.475) albedo = vec3(0.05, 0.035, 0.03);
        }
        float diffuse = max(dot(n, l), 0.0);
        vec3 v = -rd, r = reflect(-v, n);
        float spec = pow(max(dot(r, l), 0.0), what == 2 ? 24.0 : 60.0) * gloss;
        float rim = pow(max(1.0 - max(dot(n, v), 0.0), 0.0), 3.0);
        vec3 up = back * vec3(0.0, 1.0, 0.0), front = back * vec3(0.3, -0.4, 0.85);
        // A soft fill from before it, and the warmth of what it passes coming up from below.
        vec3 lin = albedo * (sun * diffuse * 1.35 + vec3(0.10, 0.095, 0.10) + vec3(0.20, 0.17, 0.14) * max(dot(n, front), 0.0)
            + vec3(0.14, 0.07, 0.035) * max(-dot(n, up), 0.0));
        lin += sun * spec * 0.6 + sun * rim * 0.22 * smoothstep(-0.3, 0.6, dot(n, l));
        if (what == 2) lin += vec3(0.20, 0.17, 0.14) * pow(max(dot(r, up), 0.0), 2.0);
        if (what == 4) lin = vec3(1.6, 0.75, 0.25) * flicker * burn + 0.05;
        lin += vec3(0.9, 0.35, 0.08) * smoothstep(-0.55, -1.15, p.x) * max(-n.x, 0.0) * burn;
        out_colour = vec4(shown(lin), 1.0) * cover;
    }
    // The flame shows where the hull doesn't hide it.
    vec3 hot = mix(vec3(1.0, 0.42, 0.08), vec3(1.0, 0.92, 0.72), flame * flame);
    if (quad == 7) flame = 0.0; // it was laid behind already
    out_colour += vec4(hot * flame, flame * 0.7) * (1.0 - out_colour.a);

    // The canopy: a glass dome on the collar. Nearly nothing in the middle, bright at its edge, one window of light.
    vec3 c = m * vec3(-0.1, 0.355, 0.0);
    vec2 q = (at - c.xy) / 0.52;
    float rr = length(q);
    if (rr < 1.0 + px * 2.0 && quad != 6) {
        vec3 n = vec3(q, sqrt(max(1.0 - rr * rr, 0.0)));
        float above = smoothstep(-0.02, 0.03, dot(back * n, vec3(0.0, 1.0, 0.0)));
        float inside = clamp((1.0 - rr) * 0.52 / px + 0.5, 0.0, 1.0);
        float fres = pow(max(1.0 - n.z, 0.0), 3.0);
        vec3 ls = SUN;
        float glint = pow(max(dot(n, normalize(vec3(ls.x, abs(ls.y) + 0.5, 0.7))), 0.0), 60.0);
        float band = smoothstep(0.05, 0.0, abs(rr - 0.80)) * smoothstep(0.2, 0.8, dot(normalize(q + 1e-4), vec2(-0.6, 0.8))) * 0.45;
        float a = clamp(0.08 + fres * 0.85 + glint * 0.9 + band * 1.3 + smoothstep(0.035, 0.0, abs(rr - 0.975)) * 0.35, 0.0, 0.95) * above * inside;
        vec3 tone = mix(vec3(0.55, 0.52, 0.50), sun, clamp(glint + band + fres * 0.5, 0.0, 1.0));
        out_colour = vec4(tone * a, a) + out_colour * (1.0 - a);
    }
    if (out_colour.a <= 0.002 && out_colour.r <= 0.002) discard;
    colour = vec4(out_colour.rgb * dim, out_colour.a * (quad == 5 ? 1.0 - smoothstep(0.7, 1.0, f.own[12].x) : 1.0));
    if (quad == 5) colour.rgb *= 1.0 - smoothstep(0.7, 1.0, f.own[12].x);
}
