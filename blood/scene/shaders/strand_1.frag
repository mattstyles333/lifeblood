#version 450
#extension GL_GOOGLE_include_directive : require
precision highp float;
precision highp int;
#include "strand.glsl"
#include "strand_light.glsl"
#include "strand_digits.glsl"
// Poured red resin: a flattened round section turned along its way. Black red where it is deep, light going through
// where it is thin, and under a hard clear coat the thin reflections of long lamps.
layout(location = 0) in vec2 place;
layout(location = 1) in vec4 cross_;
layout(location = 2) in vec3 way;
layout(location = 3) in vec4 along; // worked out at the strip's points (strand_1.vert)
layout(location = 4) in vec4 runs;
layout(location = 5) in vec3 thread_at;
layout(location = 6) in vec3 thread_on;
layout(location = 7) in vec2 rim_on;
layout(location = 0) out vec4 colour; // premultiplied

const float FLAT = 0.28; // thickness to width

float sq(float v) { return v * v; }

// A long thin lamp seen in the coat: a band of a great circle, square to `square_to`, about `toward`.
float lamp(vec3 r, vec3 square_to, vec3 toward, float thin, float from) {
    return exp(-sq(dot(r, normalize(square_to)) / thin)) * smoothstep(from, from + 0.35, dot(r, normalize(toward)));
}

void main() {
    float d = cross_.x, a = cross_.y, turn = cross_.z, s = cross_.w, day = daylight();
    float c = along.w, sn = runs.w, b = a * FLAT;
    float wide = sqrt(a * a * c * c + b * b * sn * sn);
    if (way.z > 0.5) {
        float soft = 0.022 + 0.01 * clamp(place.y / HIGH, 0.0, 1.0);
        float in_ = 1.0 - smoothstep(-soft, soft, abs(d) - wide);
        if (in_ <= 0.0) discard;
        float ink = ink_at(place, PIXEL) * f.views.x;
        float alpha = day * (0.52 + 0.20 * window_light(place)) * in_ * (1.0 - ink) * smoothstep(0.0, 0.4, s) * (1.0 - smoothstep(8.6, 9.0, s));
        colour = vec4(vec3(0.02, 0.0, 0.004) * alpha, alpha);
        return;
    }
    float cover = clamp((wide - abs(d)) / PIXEL + 0.5, 0.0, 1.0);
    if (cover <= 0.0) discard;

    // Where the ray through this pixel meets the turned section: front and back.
    float x = clamp(d, -wide * 0.998, wide * 0.998);
    float ia = 1.0 / (a * a), ib = 1.0 / (b * b);
    float qa = sn * sn * ia + c * c * ib, qb = 2.0 * x * c * sn * (ia - ib), qc = x * x * (c * c * ia + sn * sn * ib) - 1.0;
    float root = sqrt(max(qb * qb - 4.0 * qa * qc, 0.0));
    float z = (-qb + root) / (2.0 * qa);
    float through_ = root / qa; // how much resin the ray crosses
    float u = c * x + sn * z, v = -sn * x + c * z;
    vec2 own_ = normalize(vec2(u * ia, v * ib));
    vec2 n2 = vec2(c * own_.x - sn * own_.y, sn * own_.x + c * own_.y); // across the screen, toward the eye
    vec2 across = vec2(-way.y, way.x);
    float t = TIME;
    // It was poured: slow swells along it, so that no light in it is a ruled line.
    float swell = along.x;
    n2 = normalize(n2 + vec2(0.05 * swell * n2.y, 0.0));
    vec3 n = normalize(vec3(across * n2.x, max(n2.y, 0.02)) + vec3(way.xy * 0.05 * along.y, 0.0));
    vec3 r = normalize(vec3(2.0 * n.z * n.xy, 2.0 * n.z * n.z - 1.0) + vec3(f.mood.zw * 0.25, 0.0));
    float edge = clamp(1.0 - n.z, 0.0, 1.0);

    // Body: black red to the heart, the light that got through burning only where there is little to cross.
    float thin = exp(-through_ / 0.012);
    float lit_run = along.z;
    vec3 key = normalize(mix(vec3(-0.70, -0.35, 0.62), vec3(0.72, -0.45, 0.52), day));
    float wrap = clamp(dot(n, key), 0.0, 1.0);
    float other = clamp(dot(n, normalize(vec3(-key.x, -key.y * 0.3, 0.30))), 0.0, 1.0);
    vec3 col = vec3(0.0026, 0.0, 0.0003);
    col += vec3(0.022, 0.0002, 0.0010) * (wrap * wrap * wrap) * (0.2 + 0.8 * lit_run);
    col += vec3(0.40, 0.0020, 0.006) * thin * (0.06 + 0.94 * lit_run * lit_run);
    col += vec3(0.20, 0.0012, 0.005) * sq(sq(sq(other))) * lit_run;
    col += vec3(0.16, 0.0008, 0.003) * (edge * edge * edge) * (0.25 + 0.75 * lit_run);
    // By day the sun is in it: the side toward the window glows red all the way.
    col += day * (vec3(0.055, 0.0003, 0.0016) + vec3(0.30, 0.0028, 0.005) * sq(wrap) + vec3(0.14, 0.001, 0.003) * thin);

    // Each working agent is a warm light going down inside it.
    float agents = f.counts.y;
    for (float i = 0.0; i < min(agents, 8.0); i += 1.0) {
        float at = 9.0 * fract(t * 0.045 + i / max(agents, 1.0) + 0.13);
        col += vec3(0.45, 0.010, 0.010) * exp(-sq((s - at) / 0.22)) * sq(n.z) * 0.6;
    }

    vec3 white = int(f.who.z) == PET_SNOW ? vec3(0.87, 0.93, 1.0) : mix(vec3(1.0, 0.86, 0.82), vec3(1.0, 0.78, 0.55), day);
    float big = smoothstep(1.5 * PIXEL, 0.018, wide);
    // The clear coat: long lamps, each a hair of light lying exactly where the turning face mirrors it, broken as it
    // runs, with the red it leaves beside it.
    vec3 lamps[3] = vec3[](key,
        normalize(mix(vec3(0.82, -0.10, 0.25), vec3(-0.55, 0.45, 0.45), day)),
        normalize(mix(vec3(0.15, -0.75, 0.55), vec3(0.95, 0.05, 0.20), day)));
    for (int l = 0; l < 3; l++) {
        // cos and sin of atan(h.z, x) - turn, without the angle: only their ratio counts below
        vec3 h = lamps[l] + vec3(0.0, 0.0, 1.0);
        float hx = dot(h.xy, across) + 0.03 * swell * length(h);
        float cu = hx * c + h.z * sn, su = h.z * c - hx * sn;
        vec2 at = vec2(a * a * cu, b * b * su) / sqrt(a * a * cu * cu + b * b * su * su);
        float lateral = c * at.x - sn * at.y;
        float from = d - lateral;
        float run = smoothstep(l == 0 ? 0.20 : 0.55, l == 0 ? 0.75 : 0.90, runs[l]);
        float thick = PIXEL * (0.7 + 3.2 * run) * big * (l == 0 ? 1.0 : 0.7);
        // past four widths a gaussian adds nothing
        float spread = 0.16 * wide + 2.0 * PIXEL;
        if (abs(from) < 4.0 * spread)
            col += vec3(0.20, 0.0013, 0.005) * exp(-sq(from / spread)) * (0.08 + 0.92 * run * run) * (l == 0 ? 1.0 : 0.6) * big;
        if (abs(from) < 4.0 * max(thick, PIXEL * 0.6))
            col = mix(col, white * (l == 0 ? 0.95 : 0.55), exp(-sq(from / max(thick, PIXEL * 0.6))) * smoothstep(0.02, 0.30, run) * big);
    }
    // Threads drawn out in the pour: fine lines of the light inside, each at its own place across the face.
    float u_face = u / a;
    for (int i = 0; i < 3; i++) {
        float at = thread_at[i];
        if (abs(u_face - at) > 0.18) continue; // exp(-16): nothing
        col += vec3(0.16, 0.0010, 0.004) * exp(-sq((u_face - at) / 0.045)) * thread_on[i] * big;
    }
    // The rims of the flat face catch a red line each; they cross where it turns over.
    for (float e = -1.0; e < 2.0; e += 2.0) {
        float from = d - e * a * c * 0.94, front = e * sn;
        if (abs(from) > 4.0 * (PIXEL * 1.6 + a * 0.025)) continue;
        float on = rim_on[int(e * 0.5 + 0.5)];
        col += vec3(front > -0.1 ? 0.60 : 0.20, 0.0028, 0.008) * exp(-sq(from / (PIXEL * 1.6 + a * 0.025))) * on * big;
    }

    // Low on the page, from a little under his shelf, it is dark: nothing bright runs between the things there.
    col *= 1.0 - 0.82 * smoothstep(HIS_FEET * HIGH + 0.17, HIS_FEET * HIGH + 0.27, place.y) * f.views.x;

    // Under his feet: the shadow of his weight, and himself red in the gloss.
    if (HIS_KIND > 0.5 && HIS_ROOM > 0.0) {
        float tall = HIS_TALL * HIGH;
        vec2 q = (place - vec2(HIS_X, HIS_FEET * HIGH)) / tall;
        float on = HIS_ROOM * f.views.x;
        col *= 1.0 - 0.85 * exp(-sq(q.x / 0.42) - sq((q.y - 0.02) / 0.09)) * on;
        // His own colour, upside down in the coat: feet, then the round of him, rippled as the face bends.
        vec2 m = (q - vec2(0.04 * swell, 0.22)) / vec2(0.30, 0.17);
        float him = (1.0 - smoothstep(0.35, 1.10, length(m))) * on * (HIS_KIND < 1.5 ? 1.0 : 0.35);
        col += vec3(0.11, 0.003, 0.002) * him * (0.3 + 0.7 * n.z) * (0.75 + 0.25 * sin(q.y * 34.0));
    }
    vec3 done = encode(col);
    float grain = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715)))) - 0.5;
    colour = vec4(done + grain / 255.0 * step(0.004, done.r), 1.0) * cover;
}
