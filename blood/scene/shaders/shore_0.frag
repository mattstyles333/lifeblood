#version 450
#extension GL_GOOGLE_include_directive : require
#include "stage.glsl"
#include "shore_atlas.glsl"

// The Shore: a black beach at night. The sand, its pressed figures, the rocks, the clouds and the moon's face are baked
// (tools/shore_*.py), each light in its own channel; the sea, the wash with its foam, the wet sand and the water in the
// figures are worked out here. All places are art pixels, 1080 x 2340, y down. The ground is metres: x right, y away.
// own[0]: how far the art is shifted down, art px per screen px, lean x, lean y. own[1]: seconds, needs you, the age of
// the minute's change 0..1 (1: done), calm. own[2]: the moon's place x, y, light look 0..1, the low sun's share by day.
// own[3]: the row the words start at, how much shows behind a page, working agents, the sun's side. own[4]: the digits
// shown now, before.
layout(location = 0) out vec4 colour;

const float REST = 5.55;    // where the wash's edge rests between waves
const float CYCLE = 16.0;
#define TIME f.own[1].x
#define DAY f.own[2].z
#define SUN f.own[2].w

float hash(vec2 p) {
    vec3 q = fract(p.xyx * vec3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}

float noise(vec2 p) {
    vec2 i = floor(p), k = fract(p);
    k = k * k * (3.0 - 2.0 * k);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), k.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + 1.0), k.x), k.y);
}

vec4 at(vec2 px) { return textureLod(baked, px / ATLAS, 0.0); }
vec4 tile(vec2 from, vec2 px) {
    float size = from == FOAM_AT ? FOAM_TILE : WAVE_TILE;
    return at(from + clamp(fract(px / size) * size, vec2(0.5), vec2(size - 0.5)));
}

// ---- the light: each colour is what a unit of baked light comes to, linear
vec3 by_hour(vec3 night, vec3 day, vec3 light) { return mix(mix(night, day, SUN), light, DAY); }
vec3 key_colour() { return by_hour(vec3(0.42, 0.44, 0.48), vec3(0.62, 0.54, 0.48), vec3(0.46, 0.60, 0.82)); }
vec3 sky_fill() { return by_hour(vec3(0.010, 0.0115, 0.015), vec3(0.16, 0.20, 0.28), vec3(0.17, 0.27, 0.44)); }
vec3 sky_low() { return by_hour(vec3(0.0042, 0.0050, 0.0068), vec3(0.11, 0.12, 0.15), vec3(0.11, 0.17, 0.28)); }
vec3 sky_top() { return by_hour(vec3(0.0007, 0.0009, 0.0015), vec3(0.022, 0.032, 0.055), vec3(0.028, 0.050, 0.100)); }

// The sky at an art pixel above the horizon: gradient, the photographed cloud round the moon, its glow.
vec3 sky_at(vec2 p, float soft) {
    vec2 moon = f.own[2].xy;
    float high = clamp((HORIZON - p.y) / 420.0, 0.0, 1.0);
    vec3 c = mix(sky_low() * mix(1.0, 0.25 + 0.9 * exp(-abs(p.x - moon.x) / 260.0), 1.0 - max(DAY, SUN)), sky_top(), pow(high, 0.6));
    float from = length((p - moon) * vec2(1.0, 1.25));
    float glow = exp(-from / 230.0);
    c += key_colour() * (0.030 * glow + 0.11 * exp(-from / 48.0) + 0.25 * exp(-from / 19.0)) * (1.0 - 0.6 * SUN);
    // the cloud drifts, and keeps the place round the moon it was photographed in
    vec2 q = vec2(p.x - (moon.x - 893.0) + 40.0 * sin(TIME * 0.0017453), p.y - (moon.y - 150.0) * 0.5);
    q = vec2(abs(q.x), clamp(q.y, 0.5, SKY_ROWS - 0.5));
    if (q.x > 1079.5) q.x = 2159.0 - q.x;
    vec2 cl = at(SKY_AT + clamp(q, vec2(0.5), vec2(1079.5, SKY_ROWS - 0.5))).rg;
    float body = smoothstep(0.08 - 0.05 * soft, 0.95 + 0.3 * soft, cl.r) * (1.0 - 0.8 * smoothstep(300.0, 378.0, p.y));
    body = max(body, f.sky.z * 0.8);
    // lit only near the moon, from behind: dark bellies, blazing silver on the thin edges beside it
    float near = exp(-from / 135.0);
    float thin = 4.0 * body * (1.0 - body);
    vec3 lit = sky_low() * (0.10 + 0.55 * cl.g) * mix(1.0, 2.0, DAY) + key_colour() * (cl.g * cl.g * (0.45 * glow * glow * glow + 0.03 * DAY)
        + 0.30 * near * (1.0 - cl.r * 0.7));
    return mix(c, lit, body) + key_colour() * thin * thin * near * 0.22 * (1.0 - 0.7 * SUN);
}

vec3 moon_disc(vec2 p, vec3 behind) {
    vec2 q = (p - f.own[2].xy) / 46.0 + 0.5;
    if (any(lessThan(q, vec2(0.0))) || any(greaterThan(q, vec2(1.0)))) return behind;
    vec4 m = at(MOON_AT.xy + 1.0 + q * (MOON_AT.zw - 2.0));
    return mix(behind, vec3(1.05, 1.08, 1.12) * m.r * mix(1.0, 0.55, SUN) + behind * 0.2, m.a * (1.0 - 0.75 * SUN));
}

vec3 moon_dir() {
    vec2 m = f.own[2].xy;
    return normalize(vec3((m.x - 540.0) / FOCAL, 1.0, (HORIZON - m.y) / FOCAL));
}

// The water's slopes at a ground place: three sizes of wave, each fading where a pixel can't hold it.
vec2 slopes(vec2 g, float foot, out float lost) {
    vec2 s = vec2(0.0);
    lost = 0.0;
    float sizes[3] = float[](9.0, 2.6, 0.73);
    float much[3] = float[](0.16, 0.17, 0.13);
    vec2 goes[3] = vec2[](vec2(0.04, -0.22), vec2(-0.09, -0.16), vec2(0.07, -0.08));
    for (int i = 0; i < 3; i++) {
        float keep = 1.0 - smoothstep(0.6, 2.4, foot * 140.0 / sizes[i]);
        vec2 uv = (g + goes[i] * TIME) / sizes[i] * WAVE_TILE + float(i) * 171.0;
        if (keep > 0.0) s += (tile(WAVE_AT, uv).rg - 0.5) * 2.857 * much[i] * keep;
        lost += much[i] * much[i] * (1.0 - keep);
    }
    return s;
}

// The moon on moving water: how much of its light this facet throws at us.
float glint(vec3 view, vec2 slope, float spread) {
    vec3 n = normalize(vec3(-slope, 1.0));
    vec3 r = reflect(view, n);
    r.z = abs(r.z);
    vec3 m = moon_dir();
    vec3 d = r - m;
    return exp(-(d.x * d.x * 2.6 + d.z * d.z) / (spread * spread)) * 0.0022 / (spread * spread);
}

// The moon's path: the narrow way its light comes back off anything wet, widening towards us.
float path_x(float y) { return f.own[2].x - 0.04 * (y - HORIZON); }
float lane(float x, float y) {
    float w = 40.0 + 0.19 * max(y - HORIZON, 0.0), d = (x - path_x(y)) / w;
    return exp(-d * d);
}
// how much of the moon reaches a place: by night it falls fast to near nothing at the sides; by day it is even
float lit(float x, float y, float wide) {
    float d = (x - path_x(y)) / (wide + 0.12 * max(y - HORIZON, 0.0));
    return mix(exp(-d * d), 0.35, 0.85 * max(DAY, SUN));
}

// ---- the wash
float cycle_start(float n) { return n * CYCLE + 3.2 * hash(vec2(mod(n, 225.0), 5.0)); }

float lobes(float x, float n) {
    float k = mod(n, 225.0) * 17.3;
    return 1.1 * (noise(vec2(x * 1.15 + k, 3.0)) - 0.5) + 0.45 * (noise(vec2(x * 3.3 + k, 9.0)) - 0.5)
        + 0.13 * (noise(vec2(x * 11.0 + k, 1.0)) - 0.5);
}

float reach(float n) { return 4.62 + 0.55 * hash(vec2(mod(n, 225.0), 11.0)); }

// The edge's distance at x (the beach is nearer than it), and the nearest it has been lately (the wet sand's edge).
void wash(float x, out float edge, out float wet, out float dry_in) {
    float t = TIME + 0.35 * noise(vec2(x * 0.8, 2.0));
    float n = floor(t / CYCLE);
    if (t < cycle_start(n)) n -= 1.0;
    float u = (t - cycle_start(n)) / (cycle_start(n + 1.0) - cycle_start(n));
    float shape = mix(lobes(x, n - 1.0), lobes(x, n), smoothstep(0.0, 0.16, u));
    float up = clamp(u / 0.30, 0.0, 1.0), back = clamp((u - 0.30) / 0.70, 0.0, 1.0);
    float to = reach(n);
    float line = u < 0.30 ? mix(REST, to, 1.0 - (1.0 - up) * (1.0 - up)) : mix(to, REST, pow(back, 1.3));
    edge = line + shape * 0.75;
    float last = reach(n - 1.0) + lobes(x, n - 1.0) * 0.75;
    wet = u < 0.30 ? min(edge, mix(last, REST, u / 0.30 * 0.6)) : min(to + shape * 0.75, REST);
    dry_in = u < 0.30 ? 1.0 : 1.0 - 0.6 * back;
}

// ---- the minute: a tongue of water runs over each figure that changes and draws back
const float PLACE_X[4] = float[](-364.0, -159.0, 139.0, 344.0); // art px from the middle, as in shore_strokes.py

int digit_of(float told, int slot) {
    int n = (int(told) >> (12 - 4 * slot)) & 15;
    return n > 9 ? -1 : n;
}

bool turning(int i) { return f.own[1].z < 1.0 && i < 4 && digit_of(f.own[4].x, i) != digit_of(f.own[4].y, i); }

float tongue(vec2 g) {
    float age = f.own[1].z;
    if (age >= 1.0) return 99.0;
    float over = 0.0;
    for (int i = 0; i < 4; i++)
        if (turning(i)) over = max(over, 1.0 - smoothstep(70.0, 165.0, abs(g.x * FOCAL / g.y - PLACE_X[i]) + 22.0 * (noise(g * 9.0) - 0.5)));
    if (over <= 0.0) return 99.0;
    float run = age < 0.40 ? 1.0 - pow(1.0 - age / 0.40, 2.0) : 1.0 - smoothstep(0.52, 1.0, age);
    float tip = REST - (REST - 2.62) * run * (0.35 + 0.65 * sqrt(over));
    return tip + 0.22 * (noise(vec2(g.x * 7.0, floor(f.own[4].x))) - 0.5) + 0.09 * (noise(vec2(g.x * 23.0, 4.0)) - 0.5);
}

// ---- what is drawn

vec3 srgb(vec3 c) {
    c = max(c, 0.0);
    // a soft shoulder, so that only the glints reach white
    c = c / (1.0 + max(c - 0.6, 0.0) * 0.8);
    return pow(c, vec3(1.0 / 2.2));
}

// Glitter, from wave slopes read in the picture's own perspective: tiny and dense at the horizon, longer and larger
// towards the shore, two sets of waves crossing so that each facet lights and goes out again.
float flakes(vec2 p, float envelope) {
    float down = max(p.y - HORIZON, 0.5);
    float u = (p.x - path_x(p.y)) / (2.6 + 0.050 * down);
    float v = log(1.0 + 0.020 * down) / 0.020;
    vec2 a = tile(WAVE_AT, vec2(u * 2.6, v * 3.1) + TIME * vec2(5.0, 9.0)).rg - 0.5;
    vec2 b = tile(WAVE_AT, vec2(u * 3.7, v * 2.3) - TIME * vec2(7.0, 4.0) + 211.0).rg - 0.5;
    float tilt = a.g + b.g + 0.45 * (a.r + b.r);
    float need = mix(0.66, -0.04, envelope);
    return smoothstep(need, need + 0.14, tilt);
}

vec3 sea(vec2 p, vec2 g, out float spec) {
    vec3 view = normalize(vec3(g, -EYE));
    float foot = g.y / FOCAL;
    float lost;
    vec2 s = slopes(g, foot * (1.0 + 0.12 * g.y), lost);
    vec3 n = normalize(vec3(-s, 1.0));
    float facing = clamp(dot(n, -view), 0.02, 1.0);
    float fres = 0.02 + 0.98 * pow(1.0 - facing, 5.0);
    vec3 r = reflect(view, n);
    r.z = abs(r.z) + 0.035 + 0.75 * sqrt(lost);
    vec2 sp = vec2(540.0 + FOCAL * r.x / r.y, HORIZON - FOCAL * r.z / r.y);
    vec3 c = sky_at(vec2(clamp(sp.x, 0.0, 1079.0), max(sp.y, 0.0)), 1.0) * min(fres * 1.2, 0.8);
    c = mix(c, mix(sky_low(), sky_top(), 0.45) * 0.85, smoothstep(9.0, 26.0, g.y));
    c += vec3(0.0004, 0.0007, 0.0012) * (1.0 + DAY * 12.0);
    float envelope = lane(p.x, p.y);
    float near = smoothstep(14.0, 6.5, g.y);
    // near the shore the waves themselves are resolved, and flash as they turn to the moon
    spec = min(glint(view, s * 1.25, 0.11), 2.5) * near * lit(p.x, p.y, 120.0);
    float spread_far = exp(-pow((p.x - path_x(p.y)) / (130.0 + 0.2 * (p.y - HORIZON)), 2.0));
    envelope = max(envelope, spread_far * 0.62 * exp(-(p.y - HORIZON) / 60.0));
    float fl = flakes(p, envelope);
    spec += fl * (0.05 + 3.2 * envelope * envelope) * (1.0 - 0.75 * near) * (0.45 + 0.9 * clamp(0.5 + 2.5 * s.y, 0.0, 1.0));
    // the water between the flashes still glows under the moon
    c += key_colour() * (0.10 * envelope * envelope + 0.012 * envelope) * clamp(0.6 - 3.0 * s.y, 0.1, 1.6);
    spec *= 1.0 - 0.85 * SUN;
    c += vec3(0.86, 0.92, 1.02) * spec * mix(1.0, 0.55, DAY);
    return c;
}

// Foam over water: `s` metres seaward of its front edge. Returns colour and cover.
vec4 foam(vec2 g, float s, float carried, float light) {
    // light: 0..1, how far into the moon's path
    vec2 uv = vec2(g.x, (g.y - carried) * 0.75 + s * 0.12) * 330.0;
    vec4 a = tile(FOAM_AT, uv + (tile(FOAM_AT, uv * 0.21).b - 0.5) * 70.0);
    vec4 b = tile(FOAM_AT, uv * 1.35 + 431.0);
    float patchy = noise(vec2(g.x * 2.1, (g.y - carried) * 1.3)) * 0.65 + noise(vec2(g.x * 6.3, g.y * 3.1)) * 0.35;
    // thick at the front, thinning to broken strands behind
    float wide = mix(0.34, 0.02, smoothstep(0.0, 2.4, s)) * (0.45 + 1.1 * patchy) + 0.60 * exp(-s / 0.10);
    float lace = 1.0 - smoothstep(wide * 0.55, wide + 0.035, a.r);
    lace *= 1.0 - smoothstep(2.0, 3.4, s + (patchy - 0.5) * 1.6);
    // bubbles: holes in the thick of it, and loose ones beside the strands
    lace *= 0.50 + 0.50 * smoothstep(0.10, 0.60, b.g);
    // the front is piled bubbles with holes among them
    float pile = exp(-s / (0.05 + 0.16 * patchy * patchy));
    lace = max(lace, pile * smoothstep(0.02, 0.30, b.g + 0.6 * patchy - 0.25));
    lace *= 1.0 - 0.85 * pile * (1.0 - smoothstep(0.03, 0.22, b.r + 0.1 * a.r)) * step(0.022, s);
    float loose = smoothstep(0.55, 0.9, b.g) * (1.0 - smoothstep(wide, wide + 0.3, a.r)) * exp(-s / 1.4) * patchy;
    float cover = clamp(lace + 0.7 * loose, 0.0, 1.0);
    float bead = 0.62 + 0.55 * b.g + 0.25 * (a.b - 0.5) + 0.25 * exp(-s / 0.07);
    vec3 c = (key_colour() * (0.045 + 1.45 * light * light + 0.20 * light) + sky_fill() * 0.9) * bead * mix(1.0, 0.45, smoothstep(0.1, 1.0, s));
    float rim = exp(-pow((s - 0.030) / 0.026, 2.0));
    c += key_colour() * rim * (0.16 + 4.0 * light * light + 0.4 * light) * (0.6 + 0.6 * b.g);
    cover = max(cover, rim * 0.95);
    return vec4(c, cover * 0.94);
}

float pooled = 0.0; // how much of this pixel is a figure's water
vec3 sand_light(vec2 t, float L) { return key_colour() * t.r * t.r * (0.030 + 0.40 * L) + sky_fill() * t.g * t.g * 0.07; }

// A figure's water: a mirror of the same sky, on a nearly flat surface that stirs very slowly. Each ripple tips the
// reflected ray up or down, so what it shows is drawn out sideways and shimmers. No thresholds anywhere in it.
vec3 pool(vec2 p, vec2 g) {
    vec2 one = tile(WAVE_AT, vec2(g.x * 120.0, g.y * 330.0) + TIME * vec2(1.6, -2.4)).rg - 0.5;
    vec2 two = tile(WAVE_AT, vec2(g.x * 260.0, g.y * 900.0) - TIME * vec2(2.9, 1.3) + 137.0).rg - 0.5;
    vec2 slope = one * 0.75 + two * 0.40;
    slope *= 1.0 + 2.0 * f.air.y;
    // The sky is read through a surface held so that the moon stands in the third figure; a tilt walks it about.
    vec2 moon = f.own[2].xy, hot = vec2(path_x(1010.0) + 12.0, 1008.0) + f.own[0].zw * vec2(26.0, 14.0);
    vec2 sp = moon + vec2(p.x - hot.x + slope.x * 70.0, (hot.y - p.y) * 1.05 + slope.y * 190.0);
    sp = vec2(clamp(sp.x, 0.5, 1079.0), min(sp.y, HORIZON - 2.0));
    // what the mirror sees: the moon's halo, the cloud it lights, and dark sky away from both
    float away = length((sp - moon) * vec2(0.62, 1.0));
    vec2 cl = at(SKY_AT + clamp(vec2(sp.x * 0.7 + 190.0, 190.0 + 0.55 * (sp.y - moon.y)), vec2(0.5), vec2(1079.5, SKY_ROWS - 0.5))).rg;
    float cloud = smoothstep(0.0, 1.0, cl.r) * (0.4 + 0.9 * cl.g);
    vec3 c = key_colour() * (0.085 + 0.36 * exp(-away / 230.0) + 0.19 * cloud + 0.13 * exp(-away / 70.0)) + sky_fill() * 1.5;
    // each ripple leans towards the light or away from it
    c *= clamp(1.0 + 3.4 * slope.y + 1.2 * slope.x, 0.25, 2.3);
    vec2 m = (sp - moon) / vec2(19.0, 25.0);
    float d2 = dot(m, m);
    c += vec3(0.95, 0.98, 1.05) * (3.2 * exp(-d2 * d2) + 0.55 * exp(-d2 / 5.0)) * (1.0 - 0.85 * SUN);
    // and the moon's broken column under and over it, ripple by ripple
    float column = exp(-pow((sp.x - moon.x) / 40.0, 2.0));
    float caught = max(slope.y * 3.0 - 0.15, 0.0);
    c += key_colour() * column * caught * caught * 2.2 * (1.0 - 0.8 * SUN);
    return c;
}

// A figure over the sand at p: the sprite of digit n at place `slot`.
void figure(inout vec3 c, vec2 p, vec2 g, int slot, int n, float kept) {
    float L = lit(p.x, p.y, 170.0);
    if (n < 0 || kept <= 0.0) return;
    vec2 q = p - BOXES[slot];
    if (any(lessThan(q, vec2(0.5))) || any(greaterThan(q, SPRITE - 0.5))) return;
    int k = slot == 4 ? 40 : slot * 10 + n;
    vec2 from = vec2(float(k % 8) * SPRITE.x, FIGS + float(k / 8) * SPRITE.y);
    vec4 s = at(from + q);
    if (s.a <= 0.0) return;
    int kk = k;
    vec2 light = vec2(float(kk % 13) * LOW.x, LIGHTS + float(kk / 13) * LOW.y);
    vec2 t = at(light + clamp(q * LOW / SPRITE, vec2(0.5), LOW - 0.5)).rg;
    vec3 ground = sand_light(t, L);
    // the beach's own grain, which the smaller picture can't hold
    float row = p.y - SAND_TOP;
    float fine = at(vec2(p.x, row)).r, broad = 0.25 * (at(vec2(p.x - 2.5, row - 2.5)).r + at(vec2(p.x + 2.5, row - 2.5)).r
        + at(vec2(p.x - 2.5, row + 2.5)).r + at(vec2(p.x + 2.5, row + 2.5)).r);
    ground *= clamp(1.0 + 1.7 * (fine - broad) / max(broad, 0.08), 0.35, 2.2);
    // the water's edge wanders among the grains
    vec2 ragged = vec2(noise(p / 5.0), noise(p / 5.0 + 31.0)) - 0.5;
    float wet = at(from + clamp(q + ragged * 3.2, vec2(0.5), SPRITE - 0.5)).b;
    if (wet > 0.0) {
        vec3 water = pool(p, g);
        // the far wall stands in the mirror just under its edge
        float under = q.y > 12.0 ? at(from + q - vec2(0.0, 11.0)).b : 0.0;
        water *= mix(0.16, 1.0, smoothstep(0.0, 1.0, under));
        // the near edge: a bright hair where the water climbs the sand
        float lip = q.y < SPRITE.y - 5.0 ? at(from + q + vec2(0.0, 3.0)).b : 0.0;
        water += key_colour() * (0.10 + 0.9 * L) * clamp(s.b - lip, 0.0, 1.0) * noise(p / 3.0);
        ground = mix(ground, water, smoothstep(0.0, 1.0, wet));
        pooled = max(pooled, wet * s.a * kept);
    }
    float below = max(at(from + q + vec2(0.0, 7.0)).b, max(at(from + q + vec2(0.0, 13.0)).b, at(from + q + vec2(0.0, 19.0)).b));
    ground *= 1.0 - 0.35 * clamp(below - s.b, 0.0, 1.0);
    // the wet edge: a dark hair of soaked sand round the water
    float round_it = max(max(at(from + q + vec2(5.0, 0.0)).b, at(from + q - vec2(5.0, 0.0)).b),
        max(at(from + q + vec2(0.0, 4.0)).b, at(from + q - vec2(0.0, 4.0)).b));
    float ring = clamp(round_it - s.b, 0.0, 1.0);
    ground *= 1.0 - 0.25 * ring;
    // fine crumbs round the rim, some catching the light behind them on their tops
    vec2 gp = p + 4.0 * vec2(noise(p / 9.0 + 5.0), noise(p / 9.0 + 13.0));
    float crumb = noise(gp / vec2(3.6, 2.8)), over_it = noise((gp - vec2(0.0, 2.2)) / vec2(3.6, 2.8));
    float crown = max(crumb - over_it - 0.05, 0.0) * smoothstep(0.35, 0.85, noise(p / 13.0 + 3.0));
    float band = max(ring, clamp(max(at(from + q + vec2(9.0, 0.0)).b, at(from + q - vec2(9.0, 0.0)).b) - s.b, 0.0, 1.0));
    ground += key_colour() * band * crown * (0.05 + 1.1 * L) * (1.0 - wet);
    c = mix(c, ground, s.a * kept);
}

// A small far lamp on the sea, and its broken path towards us.
void lamp(inout vec3 c, vec2 p, float x, vec3 hue, float much) {
    if (p.y > 620.0 || abs(p.x - x) > 60.0) return;
    float bob = 1.2 * sin(TIME * 0.9 + x);
    vec2 d = p - vec2(x, HORIZON - 4.0 + bob);
    c += hue * much * (smoothstep(5.0, 1.5, length(d)) * 1.3 + 0.20 * exp(-length(d) / 9.0));
    float down = p.y - HORIZON - 2.0;
    if (down <= 0.0) return;
    float row = floor(down / 3.0);
    float sway = (noise(vec2(row * 0.7, TIME * 2.3 + x)) - 0.5) * (3.0 + down * 0.16);
    float dash = smoothstep(0.42, 0.8, noise(vec2(row * 1.3 + x, TIME * 3.1)));
    c += hue * much * dash * exp(-pow((p.x - x - sway) / (2.5 + down * 0.035), 2.0)) * exp(-down / 85.0) * 0.9;
}

void main() {
    vec2 p = vec2((gl_FragCoord.x - 0.5 * f.screen.x) * f.own[0].y + 540.0, gl_FragCoord.y * f.own[0].y - f.own[0].x);
    float words = f.own[3].x;
    float fade = 1.0 - smoothstep(words - 75.0, words - 4.0, p.y + 0.02 * (540.0 - p.x));
    if (fade <= 0.0 || p.y > ART_ROWS) { colour = vec4(0.0, 0.0, 0.0, 1.0); return; }
    vec2 lean = f.own[0].zw;
    float rain = f.sky.x, snow = f.sky.y;
    float horizon = HORIZON + 1.5;
    vec3 c;

    if (p.y < horizon) {
        vec2 q = p - lean * vec2(2.0, 1.0);
        c = sky_at(q, 0.0);
        if (rain <= 0.0) {
            vec2 cell = floor(q / 37.0);
            float h = hash(cell);
            if (h > 0.86) {
                vec2 star = (cell + 0.2 + 0.6 * vec2(hash(cell + 3.1), hash(cell + 7.7))) * 37.0;
                c += vec3(0.5, 0.58, 0.75) * smoothstep(1.7, 0.4, length(q - star)) * pow(hash(cell + 1.3), 3.0)
                    * (0.7 + 0.3 * sin(TIME * (1.0 + h * 2.0) + h * 60.0)) * (1.0 - DAY) * (1.0 - SUN)
                    * (1.0 - smoothstep(250.0, 370.0, q.y)) * smoothstep(90.0, 220.0, length(q - f.own[2].xy));
            }
        }
        c = moon_disc(q, c);
    } else {
        vec2 q = p - lean * mix(vec2(2.0, 1.0), vec2(0.0), smoothstep(HORIZON, 1100.0, p.y));
        vec2 g;
        g.y = FOCAL * EYE / max(q.y - HORIZON, 1.0);
        g.x = (q.x - 540.0) * g.y / FOCAL;

        float edge, wet, drying;
        wash(g.x, edge, wet, drying);
        float minute = tongue(g);
        float front = min(edge, minute);

        // ---- the beach
        if (g.y < front + 0.05) {
            vec4 b = q.y > SAND_TOP + 0.5 ? at(vec2(q.x < 0.5 ? 0.5 : min(q.x, 1079.5), q.y - SAND_TOP)) : vec4(0.0);
            float L = lit(q.x, q.y, 170.0);
            c = sand_light(b.rg, L);
            // the figures and the colon; a changing one is smoothed away under its wave and pressed anew behind it
            for (int i = 0; i < 4; i++) {
                if (turning(i)) {
                    bool after = f.own[1].z > 0.46;
                    float gone = after ? 1.0 : 1.0 - smoothstep(0.22, 0.44, f.own[1].z);
                    figure(c, q, g, i, digit_of(after ? f.own[4].x : f.own[4].y, i), gone);
                } else figure(c, q, g, i, digit_of(f.own[4].x, i), 1.0);
            }
            figure(c, q, g, 4, digit_of(f.own[4].x, 0) < 0 && digit_of(f.own[4].x, 1) < 0 ? -1 : 0, 1.0);

            // wet sand: dark, and a mirror of the sky and the moon
            float damp = smoothstep(-0.10, 0.12, g.y - wet + 0.28 * (noise(g * vec2(5.0, 3.0)) - 0.5) + 0.10) * drying;
            damp = max(damp, smoothstep(0.55, 0.12, front - g.y));
            float just = minute < 90.0 ? smoothstep(-0.05, 0.1, g.y - minute) : 0.0;
            float after = 0.0;
            if (f.own[1].z > 0.46 && f.own[1].z < 1.0) {
                for (int i = 0; i < 4; i++)
                    if (turning(i)) after = max(after, (1.0 - smoothstep(70.0, 175.0, abs(g.x * FOCAL / g.y - PLACE_X[i]))) * (1.0 - smoothstep(0.75, 1.0, f.own[1].z)));
                after *= smoothstep(2.55, 3.0, g.y);
            }
            damp = max(damp, max(just, after));
            // where Bloody stands the sand is wet too
            vec2 feet = vec2((f.counts.w - 0.5) * f.screen.x * f.own[0].y + 540.0, f.pet.x * f.screen.y * f.own[0].y - f.own[0].x);
            float tall = f.pet.y * f.screen.y * f.own[0].y * 0.68;
            float his = 0.0;
            if (f.pet.w > 0.5) {
                his = exp(-dot((q - feet) / vec2(170.0, 70.0), (q - feet) / vec2(170.0, 70.0)));
                damp = max(damp, his * 0.8);
            }
            damp = max(damp, 0.55 * smoothstep(0.62, 0.82, noise(g * vec2(1.6, 0.9) + 3.0)) * smoothstep(3.6, 4.8, g.y));
            if (damp > 0.01) {
                vec3 view = normalize(vec3(g, -EYE));
                float lost;
                vec2 s = (tile(WAVE_AT, g * vec2(420.0, 300.0)).rg - 0.5) * 0.10
                    + (tile(WAVE_AT, g * 1500.0 + 97.0).rg - 0.5) * 0.10;
                vec3 r = reflect(view, normalize(vec3(-s, 1.0)));
                vec2 sp = vec2(540.0 + FOCAL * r.x / r.y, HORIZON - FOCAL * abs(r.z) / r.y);
                float mirror = 0.04 + 0.7 * pow(1.0 - clamp(-view.z, 0.0, 1.0), 3.0);
                vec3 gloss = sky_at(vec2(clamp(sp.x, 0.0, 1079.0), clamp(sp.y, 0.0, 379.0)), 0.6) * mirror * 1.3;
                gloss += key_colour() * min(glint(view, s * 2.2, 0.075), 1.4) * (1.0 - 0.85 * SUN) * 0.7;
                gloss += key_colour() * lit(q.x, q.y, 110.0) * 0.035;
                c = mix(c, c * 0.18 + gloss, damp * 0.92 * (1.0 - pooled));
            }
            // the moon drawn down the wet sand: one broken streak, ripple by ripple and grain by grain
            {
                vec2 a = tile(WAVE_AT, vec2(q.x * 0.55, q.y * 2.6) + vec2(TIME * 1.5, 0.0)).rg - 0.5;
                vec2 bb = tile(WAVE_AT, vec2(q.x * 1.6, q.y * 6.0) - vec2(TIME * 2.0, TIME) + 91.0).rg - 0.5;
                float w = 24.0 + 0.085 * (q.y - HORIZON);
                float d = (q.x - path_x(q.y) + 70.0 * a.x + 30.0 * bb.x) / w;
                float broken = smoothstep(-0.12, 0.42, a.y + bb.y);
                float grain = clamp(0.25 + 3.0 * b.r * b.r, 0.0, 1.6);
                float film = max(damp, 0.45 + 0.55 * smoothstep(0.3, 0.7, noise(vec2(q.x / 90.0, q.y / 26.0))));
                c += key_colour() * exp(-d * d) * (0.05 + 2.6 * broken * broken) * grain * film * 0.9 * (1.0 - pooled) * (1.0 - 0.85 * SUN) * (1.0 - 0.75 * DAY);
            }
            // the film's lip just ahead of the foam: a thin dark line, then a bright one
            float ahead = front - g.y - 0.11 * (noise(g * vec2(9.0, 4.0)) - 0.5) - 0.05 * (noise(g * 27.0) - 0.5);
            c *= 1.0 - 0.85 * exp(-pow((ahead - 0.040) / 0.032, 2.0));
            // rain pits the dry sand
            if (rain > 0.0) {
                vec2 cell = floor(g * 34.0);
                vec2 d = fract(g * 34.0) - 0.3 - 0.4 * vec2(hash(cell), hash(cell + 9.0));
                c *= 1.0 - rain * 0.55 * smoothstep(0.22, 0.05, length(d)) * step(hash(cell + 4.0), 0.6) * (1.0 - damp);
            }
            if (f.pet.w > 0.5) {
                // his contact shadow, his dim reflection below him, and the small prints he came by
                vec2 d = q - feet;
                c *= 1.0 - 0.75 * exp(-dot(d / (tall * vec2(0.34, 0.085)), d / (tall * vec2(0.34, 0.085))));
                vec2 m = vec2(d.x + 3.0 * sin(d.y * 0.35 + TIME * 1.7), d.y - tall * 0.30) / (tall * vec2(0.25, 0.32));
                c += vec3(0.11, 0.003, 0.005) * smoothstep(1.3, 0.2, length(m)) * step(2.0, d.y)
                    * (0.7 + 0.3 * sin(d.y * 1.1));
                for (int i = 1; i < 6; i++) {
                    float k = float(i);
                    vec2 step_at = feet + tall * vec2(0.30 * k + 0.02 * k * k, 0.04 * k + (mod(k, 2.0) - 0.5) * 0.14 + 0.03);
                    vec2 e = (q - step_at) / (tall * vec2(0.075, 0.032));
                    float print = smoothstep(1.3, 0.7, length(e));
                    c *= 1.0 - 0.6 * print;
                    c += sky_fill() * 0.12 * smoothstep(0.5, 0.0, abs(length(e - vec2(0.0, -0.35)) - 1.0)) * step(0.3, e.y);
                }
            }
        } else c = vec3(0.0);

        // ---- the sea and the wash over it
        float over = smoothstep(-0.012, 0.016, g.y - front + 0.11 * (noise(g * vec2(9.0, 4.0)) - 0.5) + 0.05 * (noise(g * 27.0) - 0.5));
        if (over > 0.0) {
            float spec;
            vec3 water = sea(q, g, spec);
            float s = g.y - front;
            // thin water over sand near the edge shows the dark sand through
            float deep = smoothstep(0.0, 1.6, s);
            vec3 below = c * 0.4;
            water = mix(mix(below, water, 0.45), water, deep);
            float light = lit(q.x, q.y, 130.0);
            vec4 fo = vec4(0.0);
            if (s < 3.5 && front < REST + 0.6) fo = foam(g, s, front, light);
            water = mix(water, fo.rgb, fo.a);
            // older foam left floating farther out, and a second thin line
            float older = g.y - (REST + 2.2 + 1.5 * noise(vec2(g.x * 0.7, floor(TIME / 29.0))) - mod(TIME * 0.11, 1.0));
            if (older > 0.0 && older < 1.6) {
                vec4 o = foam(g + 7.0, older + 0.25, mod(TIME * 0.11, 1.0), light);
                water = mix(water, o.rgb, o.a * 0.6);
            }
            // one low wave rolls in before each wash: a dark face, a bright torn lip, white water where it has broken
            {
                float n = floor(TIME / CYCLE);
                if (TIME < cycle_start(n)) n -= 1.0;
                float next = cycle_start(n + 1.0);
                float go = 1.0 - (next - TIME) / 10.0, seed = mod(n + 1.0, 225.0);
                if (go > 0.0) {
                    float line = mix(17.0, 6.6, go) + 1.1 * (noise(vec2(g.x * 0.45 + seed * 7.0, 2.0)) - 0.5)
                        + 0.25 * (noise(vec2(g.x * 1.9, seed)) - 0.5);
                    float column = (q.x - 540.0) * line / FOCAL;
                    float high = 0.36 * smoothstep(0.0, 0.3, go) * smoothstep(1.0, 0.8, go)
                        * (0.45 + 0.9 * noise(vec2(column * 0.6 + seed * 3.0, 5.0)));
                    float low_row = HORIZON + FOCAL * EYE / line, top_row = HORIZON + FOCAL * (EYE - high) / line;
                    float torn = noise(vec2(q.x / 13.0, q.y / 4.0 - TIME * 2.0)) * 0.6 + noise(vec2(q.x / 4.0, q.y / 2.0 + TIME * 3.0)) * 0.4;
                    float crest_row = top_row + 9.0 * (noise(vec2(q.x / 23.0, TIME * 1.3 + seed)) - 0.5) + 7.0 * (torn - 0.5);
                    float tall = max(low_row - crest_row, 1.0), at_face = (q.y - crest_row) / tall;
                    float some = smoothstep(0.01, 0.09, high);
                    // the face stands against the moon: near black at its foot, thinner water glowing under the lip
                    float face = smoothstep(-0.03, 0.08, at_face) * (1.0 - smoothstep(0.85, 1.35, at_face)) * some;
                    vec3 dark = sky_low() * 0.20 + key_colour() * light * 0.16 * pow(clamp(1.0 - at_face, 0.0, 1.0), 3.0);
                    water = mix(water, dark, face * (0.35 + 0.45 * noise(vec2(column * 2.3 + seed, g.y * 3.0))));
                    float lip = exp(-pow((q.y - crest_row) / (1.0 + 0.045 * tall), 2.0)) * some * smoothstep(0.15, 0.6, noise(vec2(column * 2.6 + seed, 1.0)) + 0.2);
                    water = mix(water, key_colour() * (0.07 + 2.4 * light * light + 0.25 * light) * (0.5 + 1.0 * torn) + sky_fill(), clamp(lip * (0.55 + torn), 0.0, 0.96));
                    float broke = smoothstep(0.45, 0.68, noise(vec2(column * 0.8 + seed * 11.0, 9.0)) + 0.35 * smoothstep(0.55, 0.9, go));
                    float wash_row = (q.y - crest_row) / (tall * (1.15 + 0.5 * torn));
                    float white = broke * some * smoothstep(-0.25, 0.1, wash_row) * smoothstep(1.25, 0.5, wash_row) * smoothstep(0.22, 0.6, torn + 0.3 * (1.0 - wash_row));
                    vec4 lace = tile(FOAM_AT, vec2(column, g.y * 0.8 - TIME * 0.5) * 520.0);
                    white *= smoothstep(0.55, 0.08, lace.r - 0.35 * (1.0 - wash_row)) * (0.35 + 0.65 * lace.g);
                    water = mix(water, (key_colour() * (0.06 + 1.9 * light * light + 0.2 * light) + sky_fill()) * (0.6 + 0.9 * torn), clamp(white * 1.5, 0.0, 0.95));
                }
            }
            if (rain > 0.0 && g.y < 12.0) {
                vec2 cell = floor(g * 5.0);
                float age = fract(TIME * 1.1 + hash(cell));
                float ring = abs(length(fract(g * 5.0) - 0.5) - age * 0.45);
                water += key_colour() * rain * 0.12 * smoothstep(0.07, 0.0, ring) * (1.0 - age);
            }
            if (q.y < ROCK_ROWS - 1.0) {
                float sway = 7.0 * (noise(vec2(q.x / 30.0, q.y / 3.5 - TIME * 1.3)) - 0.5);
                water *= 1.0 - 0.85 * at(ROCK_AT + vec2(clamp(q.x + sway, 0.5, 1079.0), q.y)).b;
            }
            c = mix(c, water, over);
        }
        // the sea's far edge takes the air's colour
        c = mix(c, sky_low() * 0.55, exp(-(q.y - HORIZON) / 3.0) * 0.45);
    }

    // ---- the rocks and the headland, over sea and sky
    vec2 q = p - lean * vec2(4.0, 2.0);
    if (q.y > 0.5 && q.y < ROCK_ROWS - 0.5 && q.x < 1079.5) {
        vec4 r = at(ROCK_AT + vec2(max(q.x, 0.5), q.y));
        if (r.a > 0.0) {
            float away = 1.0 - smoothstep(382.0, 470.0, q.y);
            float moon = r.r * r.r, open = r.g * r.g * 0.25;
            vec3 rock = key_colour() * moon * mix(0.16, 0.30, DAY) + sky_fill() * open * 0.16;
            // the air over the far headland
            rock = mix(rock, mix(sky_low(), sky_top(), 0.25) * 0.55, away * 0.22);
            if (snow > 0.0) rock = mix(rock, sky_fill() * 1.2 + key_colour() * moon * 2.0,
                snow * smoothstep(0.05, 0.17, open + moon * 0.4) * smoothstep(0.35, 0.65, noise(q / 3.0)));
            c = mix(c, rock, smoothstep(0.0, 1.0, r.a));
        }
        // surf breaking round their feet
        if (r.a < 0.9 && q.y > HORIZON + 8.0) {
            float deep = 3.0 + (q.y - HORIZON) * 0.06;
            vec2 wob = vec2(14.0 * (noise(q / 17.0 + TIME * 0.4) - 0.5), 0.0);
            float base = at(ROCK_AT + clamp(q - vec2(0.0, deep) + wob, vec2(0.5), vec2(1079.0, ROCK_ROWS - 1.0))).a * (1.0 - r.a);
            float torn = noise(vec2(q.x / 7.0, q.y / 3.0) + vec2(TIME * 0.9, 0.0)) * 0.6 + noise(q / 2.3 - TIME * 0.6) * 0.4;
            c = mix(c, (key_colour() * (0.17 + 0.5 * lane(q.x, q.y)) + sky_fill()) * (0.5 + 1.3 * torn), base * smoothstep(0.38, 0.72, torn) * (0.2 + 0.8 * smoothstep(HORIZON + 25.0, HORIZON + 190.0, q.y)));
        }
    }

    // spray thrown up where the swell meets the foot of the point: it leaps, hangs and falls, then waits
    {
        float beat = TIME / 7.3, seed = floor(beat), age = fract(beat) / 0.42;
        vec2 from = vec2(228.0 + 150.0 * hash(vec2(seed, 3.0)), 452.0) - f.own[0].zw * vec2(4.0, 2.0);
        vec2 d = p - from;
        if (age < 1.0 && abs(d.x) < 90.0 && d.y < 12.0 && d.y > -110.0) {
            float high = 62.0 * sin(age * 3.14159) + 8.0, wide = 14.0 + 40.0 * age;
            vec2 q2 = vec2(d.x / wide, d.y / high);
            float body = exp(-q2.x * q2.x * 1.6) * smoothstep(-1.25, -0.2, q2.y) * smoothstep(0.18, -0.06, q2.y);
            float drops = noise(vec2(d.x / 3.0, d.y / 3.0 + age * 14.0) + seed) * 0.6 + noise(d / 9.0 - vec2(0.0, age * 6.0) * 2.0 + seed) * 0.4;
            float much = body * smoothstep(0.42, 0.85, drops + 0.25 * body) * (1.0 - age * age);
            c = mix(c, key_colour() * (0.30 + 1.2 * lit(p.x, p.y, 200.0)) + sky_fill(), clamp(much * 1.3, 0.0, 0.85));
        }
    }

    // ---- boats: a warm lamp for each agent at work, one red one far out when you are asked
    int agents = int(f.own[3].z);
    for (int i = 0; i < agents; i++) {
        float k = float(i);
        lamp(c, p, 790.0 + 60.0 * k + 14.0 * sin(TIME * 0.02 + k * 2.0), vec3(1.0, 0.56, 0.16), 0.55);
    }
    if (f.own[1].y > 0.0) lamp(c, p, 700.0, vec3(1.0, 0.012, 0.008), f.own[1].y * (1.05 + 0.25 * sin(TIME * 2.2)));

    // ---- the words stand on black; behind a page the beach stands back
    c *= fade * f.own[3].y;
    c = srgb(c);
    c += (hash(gl_FragCoord.xy) - 0.5) / 255.0 * step(0.004, max(c.r, max(c.g, c.b)));
    colour = vec4(max(c, 0.0), 1.0);
}
