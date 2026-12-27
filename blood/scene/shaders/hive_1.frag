#version 450
#extension GL_GOOGLE_include_directive : require
#include "hive.glsl"

// A figure's cells full of honey. At a new minute the old cells drain, their walls give way to the new figure's, and
// those fill from the foot and dome up.
layout(location = 0) in vec2 at;
layout(location = 1) flat in int slot;
layout(location = 0) out vec4 colour;

// Which patch of the atlas, or -1 for a figure the slot can't show (no first figure): the dark comb stands.
int patch_of(float digit) {
    int d = int(digit);
    return d < FIGURES[slot] ? FIRST[slot] + d : -1;
}

vec4 full_patch(int k) { return art(vec2(float(k % 18), 0.0) * PATCH.x + vec2(0.0, FILLED_Y + float(k / 18) * PATCH.y) + at); }

vec4 half_patch(int k) {
    vec2 in_half = clamp(at * HALF_PATCH / PATCH, vec2(0.5), HALF_PATCH - 0.5);
    return art(vec2(float(k % 36) * HALF_PATCH.x, HALF_Y + float(k / 36) * HALF_PATCH.y) + in_half);
}

// Honey standing to `level` of its cell (0 empty, 1 domed full) in figure `k`.
vec4 figure(int k, float level) {
    if (k < 0) return vec4(0.0);
    vec4 full = full_patch(k);
    if (level >= 1.0) return full;
    vec4 none = half_patch(k), where = half_patch(k + 29);
    // down the cell, 0 at its top
    float down = clamp((where.g - 0.5) / 0.9 + 0.5, 0.0, 1.0);
    // honey clings up the walls: the level is a curve, not a ruled line
    float surface = 1.0 - level * 1.08 - 0.16 * level * (1.0 - level) * 4.0 * (where.r - 0.5) * (where.r - 0.5) * 4.0;
    float honey = where.a > 0.3 ? smoothstep(surface - 0.04, surface + 0.04, down) : smoothstep(0.0, 1.0, level);
    vec4 c = mix(none, full, honey);
    c.rgb *= 0.72 + 0.28 * level;
    // the lit lip of the level
    if (where.a > 0.3 && level > 0.02)
        c.rgb += vec3(0.55, 0.30, 0.04) * where.a * exp(-pow((down - surface) / 0.06, 2.0));
    return c;
}

void main() {
    vec2 p = vec2(LEFT[slot], PATCH_TOP) + at;
    float through = f.own[4][slot];
    int now = patch_of(f.own[2][slot]), before = patch_of(f.own[3][slot]);
    vec4 c;
    float level = 1.0;
    int shown = now;
    if (through >= 1.0) {
        c = figure(now, 1.0);
    } else if (through < 0.44) {
        shown = before;
        level = 1.0 - smoothstep(0.0, 0.44, through);
        c = figure(before, level);
    } else if (through < 0.56) {
        level = 0.0;
        c = mix(figure(before, 0.0), figure(now, 0.0), smoothstep(0.44, 0.56, through));
    } else {
        level = smoothstep(0.56, 1.0, through);
        c = figure(now, level);
    }
    if (c.a <= 0.004) discard;
    c.rgb = dusk(c.rgb, c.a, p);
    // tilt slides a second highlight over the domes
    vec2 lean = f.own[1].xy;
    if (shown >= 0 && level >= 1.0 && dot(lean, lean) > 0.0004) {
        vec4 where = half_patch(shown + 29);
        if (where.a > 0.3) {
            vec2 n = (where.rg - 0.5) * 2.0;
            vec2 d = n - vec2(-0.30 + 0.55 * lean.x, -0.35 + 0.45 * lean.y);
            c.rgb += vec3(1.0, 0.86, 0.55) * exp(-dot(d, d) * 38.0) * where.a * min(length(lean) * 2.0, 0.8);
        }
    }
    c.rgb = breathe(c.rgb);
    // cold honey is duller
    c.rgb *= 1.0 - 0.14 * f.own[6].w;
    colour = c * shows(p);
}
