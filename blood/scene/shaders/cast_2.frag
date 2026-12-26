#version 450
#extension GL_GOOGLE_include_directive : require
#include "cast.glsl"
#define HAS_SQ
#include "bedside.glsl"
// Cast at the bedside: the four digits barely lit warm brown from the upper left, a little red at the foot of each.

const vec2 INK_REACH = vec2(57.0, 66.0);
const vec3 WARM = vec3(0.80, 0.60, 0.40);
const vec3 WINE = vec3(0.27, 0.010, 0.008);
const vec3 WINE_TOP = vec3(0.54, 0.060, 0.040);

void digit(vec2 px, int i, inout vec4 c) {
    int now, before;
    float k, here;
    glyphs(i, now, before, k, here);
    if (here <= 0.0) return;
    vec4 at = f.own[i];
    vec2 q = (px - at.xy) / at.zw + CELL * 0.5;
    if (any(greaterThan(abs(q - CELL * 0.5), INK_REACH))) return;
    Glass g = shape(now, q, at.zw);
    float texel = min(at.z, at.w);
    float d = digit_distance(now, q / CELL) + FAT; // texels, above 0 inside
    float inside = clamp(d * texel + 0.5, 0.0, 1.0);
    if (inside <= 0.0) return;
    // Which way the edge faces: towards the window it catches more.
    vec2 n = vec2(digit_distance(now, (q + vec2(2.0, 0.0)) / CELL) - digit_distance(now, (q - vec2(2.0, 0.0)) / CELL),
        digit_distance(now, (q + vec2(0.0, 2.0)) / CELL) - digit_distance(now, (q - vec2(0.0, 2.0)) / CELL));
    float toward = dot(normalize(n + vec2(1e-4)), vec2(0.62, 0.78));
    float facing = 0.34 + 0.66 * sq(max(toward, 0.0)) + 0.20 * sq(max(-toward, 0.0));
    float line = bump(d - 1.1, 1.0) * facing;
    float second = bump(d - 6.5, 1.3) * sq(max(toward, 0.0)) * 0.34;
    float glint = min(g.window, 1.2) * 0.13 + min(g.rim, 1.2) * 0.075;
    vec3 col = WARM * (line * 0.82 + second + glint * step(1.0, d) + 0.018 * smoothstep(16.0, 0.0, d));
    float level = at.y + 51.0 * at.w;
    float wet = smoothstep(-1.0, 1.0, px.y - level) * smoothstep(3.0, 5.0, d);
    float deep = clamp((px.y - level) / (12.0 * at.w), 0.0, 1.0);
    col = mix(col, WINE * (0.55 + 0.75 * bump(deep - 0.75, 0.45)), wet * 0.95);
    col += WINE_TOP * bump(px.y - level, max(1.3 * at.w, 1.5)) * smoothstep(3.0, 5.0, d);
    lay(c, min(col, vec3(1.0)), inside * here);
}

// The two dots between hours and minutes, where they stand in one row.
void dot_at(vec2 px, vec2 m, float r, inout vec4 c) {
    float d = r - length(px - m);
    if (d < -1.0) return;
    vec2 n = normalize(px - m + vec2(1e-4));
    float facing = 0.34 + 0.66 * sq(max(dot(n, vec2(-0.62, -0.78)), 0.0));
    vec3 col = WARM * bump(d - r * 0.10, r * 0.09) * facing;
    float level = m.y + r * 0.35;
    col = mix(col, WINE * 0.8, smoothstep(-1.0, 1.0, px.y - level) * step(r * 0.2, d));
    col += WINE_TOP * bump(px.y - level, 1.8) * step(r * 0.2, d);
    lay(c, col, clamp(d + 0.5, 0.0, 1.0));
}

void main() {
    vec2 px = gl_FragCoord.xy;
    vec4 c = vec4(0.0, 0.0, 0.0, layer == 0 ? 1.0 : 0.0);
    if (layer == 0) {
        for (int i = 0; i < 4; i++) digit(px, i, c);
        if (abs(f.own[0].y - f.own[2].y) < 1.0 && int(f.digits.x) >> 12 <= 9) {
            float x = 0.5 * (f.own[1].x + f.own[2].x);
            float u = f.own[1].w;
            dot_at(px, vec2(x, f.own[1].y - 24.0 * u), 12.0 * u, c);
            dot_at(px, vec2(x, f.own[1].y + 28.0 * u), 12.0 * u, c);
        }
        // What the red gives back to the floor.
        vec2 p = vec2((px.x - f.own[8].x) / (f.own[8].z * 1.1), (px.y - f.own[5].w - 6.0) / (f.screen.x * 0.018));
        if (p.y > -0.3) c.rgb += WINE * 0.16 * exp(-sq(p.x) * 2.0 - sq(p.y));
    } else {
        pet_dim(px, 0.34, 0.48, c);
        // Warm him: the room has no blue in it at night.
        lay(c, vec3(0.20, 0.055, 0.0), step(1e-4, f.pet.w) * 0.34 * (1.0 - smoothstep(0.35, 0.75, length((px - ANCHOR) / TALL - vec2(0.0, -0.5)))));
    }
    colour = c;
}
