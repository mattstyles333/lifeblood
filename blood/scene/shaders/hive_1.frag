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
    vec2 from = k < HALF_MOST ? HALF_AT + vec2(float(k % HALF_ROW), float(k / HALF_ROW)) * HALF_PATCH
        : HALF_REST_AT + vec2(float(k - HALF_MOST) * HALF_PATCH.x, 0.0);
    return art(from + in_half);
}

// Honey in figure `k` when the figure is `t` of the way through draining or filling: 0 and 1 are the ends. Each cell
// has its own level, a moment after its neighbours, with a surface that hangs on the walls.
vec4 figure(int k, float t, bool draining) {
    if (k < 0) return vec4(0.0);
    vec4 full = full_patch(k);
    if (draining ? t <= 0.0 : t >= 1.0) return full;
    vec4 none = half_patch(k), where = half_patch(k + 29);
    // from the cell's middle, 1 at about its wall; the middle itself names the cell
    vec2 off = (where.rg - 0.5) * 64.0;
    vec2 seed = vec2(LEFT[slot], PATCH_TOP) + at - off;
    vec2 n = off / 28.0;
    float lag = 0.5 + 0.5 * sin(seed.x * 0.097 + seed.y * 0.061);
    float u = smoothstep(0.0, 1.0, clamp((t - 0.42 * lag) / 0.58, 0.0, 1.0));
    float level = draining ? 1.0 - u : u;
    float moving = sin(3.14159 * level);
    // down the cell, 0 at its top
    float down = clamp(off.y / 57.6 + 0.5, 0.0, 1.0);
    float x = clamp(n.x, -1.0, 1.0);
    // thick honey: a deep curve that climbs both walls, each cell leaning its own way
    float surface = 1.07 - 1.14 * level - 0.38 * sqrt(moving) * (x * x - 0.35)
        + 0.12 * moving * x * sin(seed.x * 0.31 + seed.y * 0.17);
    float honey = smoothstep(surface - 0.06, surface + 0.06, down);
    // what it leaves on the walls on the way out, and takes to them first on the way in
    float film = (draining ? 0.62 : 0.30) * moving * smoothstep(0.45, 0.90, dot(n, n))
        * smoothstep(surface - 0.75, surface - 0.20, down);
    honey = mix(smoothstep(0.0, 1.0, level), max(honey, film), smoothstep(0.10, 0.40, where.a));
    vec4 c = mix(none, full, honey);
    c.rgb *= 0.74 + 0.26 * level;
    // the lit lip of the surface
    float lip = (down - surface - 0.02) / 0.085;
    c.rgb += vec3(0.42, 0.23, 0.03) * where.a * moving * exp(-lip * lip);
    return c;
}

void main() {
    vec2 p = vec2(LEFT[slot], PATCH_TOP) + at;
    float through = f.own[4][slot];
    int now = patch_of(f.own[2][slot]), before = patch_of(f.own[3][slot]);
    vec4 c;
    bool still = through >= 1.0;
    int shown = now;
    if (still) {
        c = figure(now, 1.0, false);
    } else if (through < 0.46) {
        shown = before;
        c = figure(before, through / 0.46, true);
    } else if (through < 0.54) {
        c = mix(figure(before, 1.0, true), figure(now, 0.0, false), smoothstep(0.46, 0.54, through));
    } else {
        c = figure(now, (through - 0.54) / 0.46, false);
    }
    if (c.a <= 0.004) discard;
    c.rgb = dusk(c.rgb, c.a, p);
    // tilt slides a second highlight over the domes
    vec2 lean = f.own[1].xy;
    if (shown >= 0 && still && dot(lean, lean) > 0.0004) {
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
