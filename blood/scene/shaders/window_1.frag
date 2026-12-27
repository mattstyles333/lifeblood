#version 450
#extension GL_GOOGLE_include_directive : require
#include "window.glsl"

// A run: the clear wandering track it has cut through the fog, beads left in it, and the heavy drop at its head.

layout(location = 0) in vec2 place;
layout(location = 1) flat in vec4 run;
layout(location = 2) flat in float seed;
layout(location = 0) out vec4 colour;

void main() {
    float head = run.x, start = run.y, r = run.z, left = run.w;
    float x0 = fract(seed * 0.61803399) * 1080.0;
    float track = x0 + 5.0 * sin(place.y * 0.031 + seed * 1.7) + 2.6 * sin(place.y * 0.087 + seed * 3.1);
    float dx = place.x - track;

    // the track: narrower than the drop, of uneven width, misting over again far behind the head
    float half_wide = r * 0.52 * (0.7 + 0.6 * noise2(vec2(seed, place.y / 17.0)));
    float along = smoothstep(start - 2.0, start + 26.0, place.y) * step(place.y, head);
    float fresh = 0.35 + 0.65 * exp(-max(head - place.y, 0.0) / 260.0);
    float clear = clamp(half_wide - abs(dx) + 0.5, 0.0, 1.0) * along * fresh;
    vec3 through = sharp_street(place + vec2(dx * -2.5, 0.0)) * mix(0.78, 0.62, DAY);
    // its walls catch a little light
    vec3 near = blurred(SOFT, place);
    float wall = smoothstep(0.45, 1.0, abs(dx) / max(half_wide, 0.5));
    // one wall of the track faces the lamp and catches a thread of it
    through += (near * 0.35 + mix(0.016, 0.05, DAY) * step(dx, 0.0) * (0.4 + noise2(vec2(seed, place.y / 9.0)))) * wall;
    float alpha = clear * 0.85;
    vec3 col = through;

    // beads it left behind, unequal and unevenly apart
    float step_at = floor(place.y / 23.0);
    float h = hash(vec2(seed, step_at));
    float br = r * (0.16 + 0.34 * hash(vec2(step_at, seed + 3.0)));
    vec2 b = vec2(dx - (h - 0.5) * r, place.y - (step_at + 0.25 + 0.5 * hash(vec2(seed + 9.0, step_at))) * 23.0) / br;
    float bead = h > 0.45 ? clamp((1.0 - length(b)) * br + 0.5, 0.0, 1.0) * along * step(place.y, head - 2.0 * r) : 0.0;

    // the head: a sagging drop, fat below
    vec2 u = vec2(dx, place.y - head) / r;
    u.y /= u.y < 0.0 ? 1.75 : 1.1;
    float d = length(u);
    float drop = clamp((1.0 - d) * r + 0.5, 0.0, 1.0) * step(0.02, left);

    vec2 n = drop > 0.0 ? u : b;
    float cover = max(drop, bead);
    if (cover > 0.0) {
        float rr = clamp(dot(n, n), 0.0, 1.0);
        vec3 lit = blurred(MID, place - n * vec2(150.0, 190.0)) * (1.0 - 0.85 * smoothstep(0.5, 1.0, rr));
        float crescent = smoothstep(0.3, 0.75, n.y) * (1.0 - smoothstep(0.65, 0.95, sqrt(rr)));
        float spark = exp(-(pow((n.x + 0.3) / 0.18, 2.0) + pow((n.y + 0.42) / 0.16, 2.0)));
        vec3 gleam = blurred(WIDE, place - vec2(0.0, 60.0)) + near * 0.5 + mix(0.004, 0.02, DAY);
        lit += gleam * mix(vec3(1.0, 0.86, 0.66), vec3(0.85, 0.93, 1.0), DAY) * (crescent * 3.0 + spark * 6.0);
        col = mix(col, lit, cover);
        alpha = max(alpha, cover);
    }

    alpha *= left * (1.0 - smoothstep(1066.0, 1080.0, place.y));
    col *= mix(mix(0.25, 1.0, smoothstep(-80.0, 330.0, place.y)), 1.0, DAY);
    colour = vec4(shown(col * SHOWN) * alpha, alpha);
}
