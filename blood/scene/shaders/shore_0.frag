#version 450
#extension GL_GOOGLE_include_directive : require
#extension GL_EXT_control_flow_attributes : require
#include "stage.glsl"
#include "shore_atlas.glsl"

// The Shore: a black beach at night. The sand, its pressed figures, the rocks, the clouds and the moon's face are baked
// (tools/shore_*.py), each light in its own channel; the sea, the wash with its foam, the wet sand and the water in the
// figures are worked out here. All places are art pixels, 1080 x 2340, y down. The ground is metres: x right, y away.
// own[0]: how far the art is shifted down, art px per screen px, lean x, lean y. own[1]: seconds, needs you, the age of
// the minute's change 0..1 (1: done), calm. own[2]: the moon's place x, y, light look 0..1, the low sun's share by day.
// own[3]: the row the words start at, how far a page is over the beach, working agents, the sun's side. own[4]: the digits
// shown now, before.
layout(location = 0) out vec4 colour;

const float REST = 5.35;    // where the wash's edge rests between waves
const float CYCLE = 16.0;
#define TIME f.own[1].x
#define DAY f.own[2].z
#define SUN f.own[2].w

// smoothstep the other way round; its edges in order, or a real GPU need not answer
float fall(float a, float b, float x) { return 1.0 - smoothstep(a, b, x); }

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

// noise(vec2(x, row)) for a whole row: the same value from the two hashes that count.
float noise_row(float x, float row) {
    float i = floor(x), k = fract(x);
    k = k * k * (3.0 - 2.0 * k);
    return mix(hash(vec2(i, row)), hash(vec2(i + 1.0, row)), k);
}

vec4 at(vec2 px) { return textureLod(baked, px / ATLAS, 0.0); }
vec4 tile(vec2 from, vec2 px) { return at(from + clamp(fract(px / WAVE_TILE) * WAVE_TILE, vec2(0.5), vec2(WAVE_TILE - 0.5))); }

// x folded back into 0..1080, so that a shifted picture has no seam
float folded(float x) {
    x = mod(x, 2160.0);
    return clamp(x > 1080.0 ? 2160.0 - x : x, 0.5, 1079.5);
}

// ---- the light: each colour is what a unit of baked light comes to, linear
vec3 by_hour(vec3 night, vec3 day, vec3 light) { return mix(mix(night, day, SUN), light, DAY); }
vec3 key_colour_now() { return by_hour(vec3(0.42, 0.45, 0.52), vec3(0.62, 0.54, 0.48), vec3(0.34, 0.46, 0.68)); }
vec3 sky_fill_now() { return by_hour(vec3(0.006, 0.009, 0.017), vec3(0.16, 0.20, 0.28), vec3(0.070, 0.115, 0.220)); }
vec3 sky_low_now() { return by_hour(vec3(0.0014, 0.0040, 0.0125), vec3(0.11, 0.12, 0.15), vec3(0.042, 0.072, 0.150)); }
vec3 sky_top_now() { return by_hour(vec3(0.0002, 0.0008, 0.0038), vec3(0.022, 0.032, 0.055), vec3(0.008, 0.017, 0.052)); }

// each by the hour, worked out once
vec3 key_colour_is;
vec3 sky_fill_is;
vec3 sky_low_is;
vec3 sky_top_is;
#define key_colour() key_colour_is
#define sky_fill() sky_fill_is
#define sky_low() sky_low_is
#define sky_top() sky_top_is

// Sea air lies on the horizon and takes its edge away, `off` art px either side of it.
vec3 haze_over(vec3 c, float off) {
    vec3 air = sky_low() * mix(0.22, 0.92, DAY) + vec3(0.020, 0.010, 0.012) * DAY;
    return mix(c, air, exp(-max(off, 0.0) / mix(7.0, 34.0, DAY)) * mix(0.14, 0.80, DAY));
}

// The sky at an art pixel above the horizon: gradient, the photographed cloud round the moon, its glow.
vec3 sky_at(vec2 p, float soft) {
    vec2 moon = f.own[2].xy;
    float night = 1.0 - max(DAY, SUN);
    float high = clamp((HORIZON - p.y) / 420.0, 0.0, 1.0);
    float from = length((p - moon) * vec2(1.0, 1.25));
    vec3 c = mix(sky_low() * mix(1.0, 0.20 + 0.25 * exp(-from / 300.0), night), sky_top() * mix(1.0, 0.6, night), pow(high, 0.6));
    float glow = exp(-from / 230.0);
    c += key_colour() * vec3(0.8, 0.95, 1.25) * (0.007 * glow + 0.06 * exp(-from / 44.0) + 0.22 * exp(-from / 19.0)) * (1.0 - 0.6 * SUN);
    // the cloud drifts, and keeps the place round the moon it was photographed in
    vec2 big = moon + (p - moon) * vec2(0.42, 0.55);
    vec2 q = vec2(big.x - (moon.x - 893.0) + 40.0 * sin(TIME * 0.0017453), big.y - (moon.y - 150.0) * 0.5);
    q = vec2(abs(q.x), clamp(q.y, 0.5, SKY_ROWS - 0.5));
    if (q.x > 1079.5) q.x = 2159.0 - q.x;
    vec2 cl = vec2(0.0);
    for (int i = 0; i < 5; i++) {
        vec2 off = i == 4 ? vec2(0.0) : vec2(i < 2 ? (i == 0 ? -7.0 : 7.0) : 0.0, i > 1 ? (i == 2 ? -5.0 : 5.0) : 0.0);
        cl += at(SKY_AT + clamp(q + off, vec2(0.5), vec2(1079.5, SKY_ROWS - 0.5))).rg * 0.2;
    }
    float body = smoothstep(0.12, 0.66 + 0.15 * soft, cl.r) * (1.0 - smoothstep(300.0, 375.0, p.y));
    body = max(body, f.sky.z * 0.8);
    // single clouds: dark bellies, the moon along the side of each that faces it
    vec2 to_moon = normalize(moon - p + 0.01) * 11.0;
    float open = body - smoothstep(0.12, 0.66 + 0.15 * soft, at(SKY_AT + clamp(q + to_moon * vec2(sign(p.x - moon.x + 0.01) * -1.0, 1.0), vec2(0.5), vec2(1079.5, SKY_ROWS - 0.5))).r);
    vec3 lit_cloud = c * 0.55 + sky_low() * 0.25 * cl.g
        + key_colour() * exp(-from / 260.0) * (0.004 + 0.36 * clamp(open * 2.0, 0.0, 1.0) + 0.11 * smoothstep(0.55, 0.95, cl.g));
    // at dusk the clouds have depth: slate bellies, pale tops, a little warmth in the low ones
    float tops = smoothstep(0.08, 0.75, cl.g), low = exp(-max(HORIZON - p.y, 0.0) / 150.0);
    vec3 dusk = sky_top() * 0.85 + sky_low() * (0.10 + 1.25 * tops) + vec3(0.050, 0.024, 0.024) * low * (0.3 + tops)
        + key_colour() * 0.20 * exp(-from / 165.0) * (0.15 + cl.g);
    lit_cloud = mix(lit_cloud, dusk, DAY);
    return haze_over(mix(c, lit_cloud, body), HORIZON - p.y);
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
    return 1.1 * (noise_row(x * 1.15 + k, 3.0) - 0.5) + 0.45 * (noise_row(x * 3.3 + k, 9.0) - 0.5)
        + 0.13 * (noise_row(x * 11.0 + k, 1.0) - 0.5);
}

float reach(float n) { return 4.80 + 0.40 * hash(vec2(mod(n, 225.0), 11.0)); }

// The edge's distance at x (the beach is nearer than it), and the nearest it has been lately (the wet sand's edge).
void wash(float x, out float edge, out float wet, out float dry_in) {
    float t = TIME + 0.35 * noise_row(x * 0.8, 2.0);
    float n = floor(t / CYCLE);
    if (t < cycle_start(n)) n -= 1.0;
    float u = (t - cycle_start(n)) / (cycle_start(n + 1.0) - cycle_start(n));
    float ran = lobes(x, n - 1.0);
    float shape = mix(ran, lobes(x, n), smoothstep(0.0, 0.16, u));
    float up = clamp(u / 0.30, 0.0, 1.0), back = clamp((u - 0.30) / 0.70, 0.0, 1.0);
    float to = reach(n);
    float line = u < 0.30 ? mix(REST, to, 1.0 - (1.0 - up) * (1.0 - up)) : mix(to, REST, pow(back, 1.3));
    edge = max(line + shape * 0.62, 4.72 + 0.12 * noise_row(x * 4.0, 6.0)); // never over the figures
    float last = reach(n - 1.0) + ran * 0.75;
    wet = u < 0.30 ? min(edge, mix(last, REST, u / 0.30 * 0.6)) : min(to + shape * 0.75, REST);
    dry_in = u < 0.30 ? 1.0 : 1.0 - 0.6 * back;
}

// ---- the minute: a tongue of water runs over each figure that changes and draws back
const float PLACE_X[4] = float[](-376.0, -158.0, 158.0, 376.0); // art px from the middle, as in shore_strokes.py

int digit_of(float told, int slot) {
    int n = (int(told) >> (12 - 4 * slot)) & 15;
    return n > 9 ? -1 : n;
}

bool turning(int i) { return f.own[1].z < 1.0 && i < 4 && digit_of(f.own[4].x, i) != digit_of(f.own[4].y, i); }

float tongue(vec2 g) {
    float age = f.own[1].z;
    if (age >= 1.0) return 99.0;
    float over = 0.0, ragged = 22.0 * (noise(g * 9.0) - 0.5);
    for (int i = 0; i < 4; i++)
        if (turning(i)) over = max(over, 1.0 - smoothstep(70.0, 165.0, abs(g.x * FOCAL / g.y - PLACE_X[i]) + ragged));
    if (over <= 0.0) return 99.0;
    float run = age < 0.38 ? 1.0 - pow(1.0 - age / 0.38, 2.0) : 1.0 - smoothstep(0.48, 1.0, age);
    float tip = REST - (REST - 2.62) * run * (0.35 + 0.65 * sqrt(over));
    return tip + 0.22 * (noise(vec2(g.x * 7.0, floor(f.own[4].x))) - 0.5) + 0.09 * (noise_row(g.x * 23.0, 4.0) - 0.5);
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

// One facet of the sea: which way it looks, and where in the sky that is.
struct Facet {
    vec3 view;
    vec2 slope;
    float lost, fres;
    vec2 sky;
};

Facet facet(vec2 g) {
    Facet w;
    w.view = normalize(vec3(g, -EYE));
    float foot = g.y / FOCAL;
    w.slope = slopes(g, foot * (1.0 + 0.12 * g.y), w.lost);
    vec3 n = normalize(vec3(-w.slope, 1.0));
    float facing = clamp(dot(n, -w.view), 0.02, 1.0);
    w.fres = 0.02 + 0.98 * pow(1.0 - facing, 5.0);
    vec3 r = reflect(w.view, n);
    r.z = abs(r.z) + 0.035 + 0.75 * sqrt(w.lost);
    w.sky = vec2(540.0 + FOCAL * r.x / r.y, HORIZON - FOCAL * r.z / r.y);
    w.sky = vec2(clamp(w.sky.x, 0.0, 1079.0), max(w.sky.y, 0.0));
    return w;
}

// `seen`: the sky at `w.sky`.
vec3 sea(vec2 p, vec2 g, Facet w, vec3 seen, out float spec) {
    vec3 view = w.view;
    vec2 s = w.slope;
    float lost = w.lost;
    vec3 c = seen * min(w.fres * 1.2, 0.8);
    c = mix(c, mix(sky_low(), sky_top(), 0.45) * mix(0.30, 0.85, max(DAY, SUN)), smoothstep(9.0, 26.0, g.y));
    c += vec3(0.0004, 0.0007, 0.0012) * (1.0 + DAY * 12.0);
    float envelope = lane(p.x, p.y);
    float near = fall(6.5, 14.0, g.y);
    // near the shore the waves themselves are resolved, and flash as they turn to the moon
    spec = min(glint(view, s * 1.25, 0.11), 2.5) * near * lit(p.x, p.y, 120.0);
    float spread_far = exp(-pow((p.x - path_x(p.y)) / (130.0 + 0.2 * (p.y - HORIZON)), 2.0));
    envelope = max(envelope, spread_far * 0.62 * exp(-(p.y - HORIZON) / 60.0));
    float fl = flakes(p, envelope);
    spec += fl * (0.05 + 9.0 * envelope * envelope) * (1.0 - 0.75 * near) * (0.45 + 0.9 * clamp(0.5 + 2.5 * s.y, 0.0, 1.0));
    // long swells roll in: their faces are black, their backs take the light
    float bend = 1.6 * noise(vec2(g.x * 0.23, g.y * 0.11)) + 0.5 * noise_row(g.x * 0.9, 4.0);
    float swell = 0.62 * sin(g.y * 1.55 + 4.0 * bend + TIME * 0.55) + 0.38 * sin(g.y * 0.62 + g.x * 0.22 + 2.0 * bend + TIME * 0.31);
    float rough = noise(vec2(g.x * 2.2, g.y * 3.0 - TIME * 0.9)) - 0.5;
    float back = smoothstep(0.05, 0.75, swell + 0.9 * rough), far = fall(18.0, 34.0, g.y);
    c *= mix(1.0, 0.35 + 1.1 * back, far);
    spec *= mix(1.0, 0.10 + 1.35 * back, far);
    // the water between the flashes still glows under the moon
    c += key_colour() * (0.050 * envelope * envelope + 0.006 * envelope) * clamp(0.6 - 3.0 * s.y, 0.1, 1.6) * mix(1.0, 0.3 + back, far);
    spec += flakes(p * vec2(1.0, 1.7), 0.20) * back * back * 0.30 * far * (1.0 - 0.8 * max(DAY, SUN));
    c += vec3(0.86, 0.92, 1.02) * flakes(p * vec2(1.3, 2.1) + 57.0, 0.16) * back * back * 0.10 * far;
    // a crest that has broken, here and there along one swell
    float crest = g.y - (10.2 + 1.3 * noise_row(g.x * 0.45, 2.0) + 0.5 * noise_row(g.x * 1.9, 9.0));
    float broken = smoothstep(0.38, 0.62, noise_row(g.x * 0.62, 31.0));
    float white = smoothstep(-0.55, -0.02, crest) * fall(0.0, 0.10, crest) * broken
        * smoothstep(0.30, 0.75, noise(g * vec2(9.0, 5.0)) * 0.65 + noise(g * vec2(27.0, 11.0)) * 0.35);
    c = mix(c, key_colour() * (0.20 + 0.75 * lane(p.x, p.y)), white);
    c *= 1.0 - 0.6 * broken * smoothstep(0.0, 0.12, crest) * fall(0.12, 0.8, crest);
    spec *= 1.0 - 0.85 * SUN;
    c += vec3(0.86, 0.92, 1.02) * spec * mix(1.0, 0.55, DAY);
    return c;
}

// The foam's noises: scale across and away, and a shift. Read in a loop kept as a loop, so noise is built once.
const vec3 GRAIN[8] = vec3[](vec3(6.0, 3.0, 0.0), vec3(10.0, 7.0, 0.0), vec3(38.0, 26.0, 0.0), vec3(2.1, 2.6, 5.0),
    vec3(7.0, 9.0, 23.0), vec3(17.0, 9.0, 0.0), vec3(62.0, 40.0, 0.0), vec3(4.0, 5.0, 41.0));

// Foam: a lace of white that rides the wash's front, thick and full of bubbles at its beach edge and opening into thin
// threads with dark water between them behind it. The net is in the wave tile's third channel; the bubbles are the path
// traced ones (tools/shore_scene.py), seen as the camera saw them with the front at rest.
vec4 foam(vec2 g, float s, float lies, float shift, float light) {
    if (s < -0.02) return vec4(0.0);
    float y = FOAM_REST + s;
    float row = HORIZON + FOCAL * EYE / y;
    vec4 t = vec4(0.5);
    if (row > FOAM_ROWS.x + 1.0 && row < FOAM_ROWS.y - 1.0)
        t = at(vec2(folded(540.0 + FOCAL * (g.x + shift) / y), FOAM_Y + row - FOAM_ROWS.x));
    // the lace lies by the wash's own front, so that the minute's tongue does not drag it out of shape
    vec2 w = vec2(g.x + shift, lies);
    float grain[8];
    [[dont_unroll]] for (int i = 0; i < 8; i++) grain[i] = noise(w * GRAIN[i].xy + GRAIN[i].z);
    float d = tile(WAVE_AT, w * vec2(170.0, 66.0) + vec2(5.0 * (grain[0] - 0.5), 0.0)).b;
    d += 0.07 * (grain[1] - 0.5) + 0.05 * (grain[2] - 0.5);
    float patchy = grain[3];
    float width = (0.24 * exp(-s / 0.55) + 0.085) * (0.60 + 0.8 * patchy);
    // each thread is thick at its heart and thins to a skin that the dark water shows through
    float net = 1.0 - smoothstep(width * 0.45, width + 0.07, d);
    net *= 1.0 - smoothstep(1.5, 3.0, s + 1.2 * (patchy - 0.5));
    float thick = grain[4];
    // the roll of froth along the very edge
    float roll = 1.0 - smoothstep(0.03, 0.14 + 0.24 * patchy * patchy, s + 0.09 * (grain[5] - 0.5));
    float fizz = grain[6];
    float a = max(net * (0.42 + 0.62 * thick + 0.20 * fizz), roll * (0.55 + 0.45 * fizz));
    // a thin skin of froth left in some of the cells
    float skin = smoothstep(0.45, 0.85, grain[7]) * exp(-s / 0.8) * (0.10 + 0.22 * fizz);
    a = max(a, skin);
    // bubbles left in the dark of the cells
    vec2 bub = w * vec2(38.0, 19.0), cell = floor(bub);
    float round_ = hash(cell), ring = length(fract(bub) - 0.5);
    a = max(a, step(0.66, round_) * fall(0.16, 0.46, ring) * exp(-s / 0.7) * 0.75);
    float body = max(net, roll);
    float white = (0.20 + 0.50 * body * body + 0.45 * exp(-s / 0.40) * roll) * (0.55 + 0.55 * thick + 0.5 * fizz)
        + 0.5 * t.r * t.r * t.a;
    vec3 c = key_colour() * white * mix(0.30 + 1.50 * light, 1.0, max(DAY, SUN)) + sky_fill() * 1.2;
    return vec4(c, min(a, 1.0) * smoothstep(-0.025, 0.045, s));
}

// The minute's tongue is only a skin of water: thin threads of lace with the dark showing between, and a bright lip.
// Drawn in the picture's own pixels, so that it does not streak where the ground comes near.
vec4 thin_lace(vec2 q, vec2 g, float s, float light) {
    float age = f.own[1].z;
    vec2 spots[6] = vec2[](q / 23.0, q / 19.0 + 40.0, q / 31.0, q / 53.0, g * vec2(17.0, 9.0), q / 6.0);
    float n[6];
    [[dont_unroll]] for (int i = 0; i < 6; i++) n[i] = noise(spots[i]);
    vec2 w = q * vec2(1.6, 2.7) + 14.0 * (vec2(n[0], n[1]) - 0.5) + vec2(0.0, -60.0 * age);
    float net = (1.0 - smoothstep(0.015, 0.11, tile(WAVE_AT, w).b)) * (0.30 + 0.70 * n[2]);
    float fine = (1.0 - smoothstep(0.01, 0.07, tile(WAVE_AT, w * 2.1 + 77.0).b)) * 0.45 * smoothstep(0.45, 0.8, n[3]);
    float lip = (1.0 - smoothstep(0.012, 0.06, s + 0.05 * (n[4] - 0.5))) * (0.55 + 0.45 * n[5]);
    float a = max(max(net, fine) * 0.78, lip * 0.9) * smoothstep(-0.02, 0.03, s) * (1.0 - 0.65 * smoothstep(0.52, 1.0, age));
    vec3 c = key_colour() * (0.42 + 0.45 * lip) * mix(0.30 + 1.50 * light, 1.0, max(DAY, SUN)) + sky_fill() * 1.2;
    return vec4(c, a);
}

float pooled = 0.0; // how much of this pixel is a figure's water
vec3 sand_light(vec2 t, float L) { return key_colour() * t.r * t.r * (0.007 + 0.085 * L * L) + sky_fill() * t.g * t.g * 0.03; }

// A figure's water: dark steel with small wind ripples lying across the view, in the ground's own perspective, and
// the moon broken on them; most of it in the figure that stands under the moon.
vec3 pool(vec2 p, vec2 g, float chief) {
    float wind = 1.0 + 1.5 * f.air.y;
    vec2 warp = vec2(noise(g * vec2(11.0, 8.0) + TIME * 0.12), noise(g * vec2(9.0, 13.0) - TIME * 0.10)) - 0.5;
    vec2 a = tile(WAVE_AT, g * vec2(250.0, 470.0) + warp * 12.0 + TIME * vec2(2.0, -5.0)).rg - 0.5;
    vec2 b = tile(WAVE_AT, g * vec2(560.0, 930.0) + warp * 8.0 - TIME * vec2(6.0, 5.0) + 173.0).rg - 0.5;
    float tilt = (a.g + 0.55 * b.g + 0.25 * a.r) * wind, side = a.r + 0.6 * b.r;
    float d = (p.x - path_x(p.y) - 12.0) / 220.0;
    float near = exp(-d * d) * (1.0 - 0.75 * max(DAY, SUN));
    float soft = noise(vec2(p.x / 95.0 + TIME * 0.03, p.y / 60.0));
    vec3 steel = vec3(0.80, 0.96, 1.20) * mix(key_colour(), sky_low() * 2.5 + key_colour() * 0.6, DAY);
    // the far end of each figure mirrors the darker, higher sky; bands of light and dark lie across it
    float ripple = smoothstep(-0.22, 0.24, tilt + 0.3 * side);
    // one figure holds the moon; the others lie calmer, each a little differently
    vec3 c = steel * (0.255 + 0.060 * near) * (0.65 + 0.70 * soft) * mix(0.20 + 0.85 * ripple, 0.35 + 1.65 * ripple * ripple, chief);
    // glints: the facets that turn to the moon
    float catches = tilt + 0.55 * side + 0.10 * (soft - 0.5);
    float need = mix(0.27, 0.11, near);
    c += vec3(0.85, 0.90, 1.0) * smoothstep(need, need + 0.10, catches) * (0.30 + 0.80 * near) * (1.0 - 0.6 * SUN)
        * mix(0.22, 0.75, chief);
    return c;
}

// The moon itself on the still water of one figure: an upright oval, its edge just shaken by the ripples.
// Where each digit's water holds it, in sprite pixels.
const vec2 GLINT[10] = vec2[](vec2(201, 181), vec2(146, 170), vec2(196, 140), vec2(173, 187), vec2(166, 188),
    vec2(194, 224), vec2(197, 228), vec2(176, 140), vec2(173, 178), vec2(196, 167));

// The figure standing nearest the moon's path, found once.
int chief = 3;
int chief_slot() {
    float best = 1e9;
    int slot = 3;
    for (int i = 0; i < 4; i++) {
        float d = abs(BOXES[i].x + 0.5 * SPRITE.x - path_x(1040.0));
        if (digit_of(f.own[4].x, i) >= 0 && d < best) { best = d; slot = i; }
    }
    return slot;
}

vec3 moon_oval(vec2 q, vec2 g, int n) {
    vec2 shake = tile(WAVE_AT, g * vec2(330.0, 600.0) + TIME * vec2(3.0, -6.0)).rg - 0.5;
    vec2 d = q - GLINT[n] + shake * vec2(14.0, 6.0);
    float r = length(d / vec2(25.0, 58.0));
    // short level slivers, as on the moon's path on the sea: close and bright in the middle, few and faint at the ends
    float ripple = 0.65 * noise(vec2(d.x / 17.0 + shake.r * 2.0, q.y / 4.6 - TIME * 1.6))
        + 0.35 * noise(vec2(d.x / 8.0, q.y / 2.8 + TIME * 2.3));
    float e = exp(-r * r * 1.1);
    float sliver = smoothstep(0.66 - 0.36 * e, 0.80 - 0.36 * e, ripple);
    return vec3(1.0, 1.03, 1.08) * e * (1.15 * sliver + 0.16) * (1.0 - 0.8 * max(DAY, SUN));
}

// A figure over the sand at p: the sprite of digit n at place `slot`.
void figure(inout vec3 c, vec2 p, int slot, int n, float kept) {
    if (n < 0 || kept <= 0.0) return;
    vec2 q = p - BOXES[slot];
    if (any(lessThan(q, vec2(0.5))) || any(greaterThan(q, SPRITE - 0.5))) return;
    int k = slot == 4 ? 40 : slot * 10 + n;
    vec2 from = vec2(float(k % 8) * SPRITE.x, FIGS + float(k / 8) * SPRITE.y);
    vec4 s = at(from + q);
    if (s.a <= 0.0) return;
    vec2 ragged = vec2(noise(p * 0.23), noise(p * 0.23 + 31.0)) - 0.5;
    s.b = at(from + clamp(q + ragged * 4.5, vec2(0.5), SPRITE - 0.5)).b;
    float L = lit(p.x, p.y, 170.0);
    float wet_sand = s.r / max(1.0 - s.b, 0.5), heap = s.g / max(1.0 - s.b, 0.5);
    float shine = wet_sand * wet_sand;
    // warm dark brown clumps, their lit faces turned to the moon; between and inside them nearly black
    vec3 brown = mix(vec3(1.0), vec3(1.40, 0.88, 0.46), 1.0 - smoothstep(0.35, 0.9, shine));
    vec3 ground = key_colour() * brown * shine * (0.42 + 0.80 * L) * mix(0.35, 1.0, heap) * (1.0 + 0.9 * DAY);
    ground += vec3(0.0016, 0.0009, 0.0005) * heap + sky_fill() * 0.04;
    if (s.b > 0.0) {
        vec2 g;
        g.y = FOCAL * EYE / max(p.y - HORIZON, 1.0);
        g.x = (p.x - 540.0) * g.y / FOCAL;
        bool chief = slot == chief;
        vec3 water = pool(p, g, chief ? 1.0 : 0.0);
        // how much water there is a little way off each side: the rim's shadow lies inside the far edge, and where
        // water meets sand there is a thin bright line
        float up = at(from + clamp(q - vec2(0.0, 7.0), vec2(0.5), SPRITE - 0.5)).b;
        float far_up = at(from + clamp(q - vec2(0.0, 15.0), vec2(0.5), SPRITE - 0.5)).b;
        water *= mix(0.12, 1.0, up) * mix(0.55, 1.0, far_up);
        float below = at(from + clamp(q + vec2(0.0, 3.0), vec2(0.5), SPRITE - 0.5)).b;
        float left = at(from + clamp(q - vec2(3.0, 0.0), vec2(0.5), SPRITE - 0.5)).b;
        float line = clamp(1.0 - min(below, mix(1.0, left, 0.6)), 0.0, 1.0) * s.b;
        water += key_colour() * line * (0.55 + 0.85 * L) * 1.3 * smoothstep(0.36, 0.68, noise(p * 0.055));
        if (chief) water += moon_oval(q, g, n) * smoothstep(0.55, 1.0, up);
        ground = mix(ground, water, s.b);
        pooled = max(pooled, s.b * s.a * kept);
    }
    c = mix(c, ground, s.a * kept);
}

// A small far lamp on the sea, and its broken path towards us.
void lamp(inout vec3 c, vec2 p, float x, vec3 hue, float much) {
    if (p.y > 620.0 || abs(p.x - x) > 60.0) return;
    float bob = 1.2 * sin(TIME * 0.9 + x);
    vec2 d = p - vec2(x, HORIZON - 4.0 + bob);
    c += hue * much * (fall(1.5, 5.0, length(d)) * 1.3 + 0.20 * exp(-length(d) / 9.0));
    float down = p.y - HORIZON - 2.0;
    if (down <= 0.0) return;
    float row = floor(down / 3.0);
    float sway = (noise(vec2(row * 0.7, TIME * 2.3 + x)) - 0.5) * (3.0 + down * 0.16);
    float dash = smoothstep(0.42, 0.8, noise(vec2(row * 1.3 + x, TIME * 3.1)));
    c += hue * much * dash * exp(-pow((p.x - x - sway) / (2.5 + down * 0.035), 2.0)) * exp(-down / 85.0) * 0.9;
}

void main() {
    key_colour_is = key_colour_now();
    sky_fill_is = sky_fill_now();
    sky_low_is = sky_low_now();
    sky_top_is = sky_top_now();
    vec2 p = vec2((gl_FragCoord.x - 0.5 * f.screen.x) * f.own[0].y + 540.0, gl_FragCoord.y * f.own[0].y - f.own[0].x);
    float words = f.own[3].x;
    float fade = 1.0 - smoothstep(words - 150.0, words + 20.0, p.y);
    fade *= 1.0 - smoothstep(ART_ROWS - 300.0, ART_ROWS - 10.0, p.y);
    // behind a page only a hint of the sea stays, at the very top
    float back = mix(1.0, 0.05 * (1.0 - smoothstep(90.0, 360.0, gl_FragCoord.y * f.own[0].y)), f.own[3].y);
    vec2 feet = vec2((f.counts.w - 0.5) * f.screen.x * f.own[0].y + 540.0, f.pet.x * f.screen.y * f.own[0].y - f.own[0].x);
    float tall = f.pet.y * f.screen.y * f.own[0].y * 0.68;
    // the sand under his feet stays in sight below the words' row, on his side only
    if (f.pet.w > 0.5) {
        float near_him = exp(-pow((p.x - feet.x) / (1.5 * tall), 2.0));
        fade = max(fade, near_him * (1.0 - smoothstep(feet.y + 0.35 * tall, feet.y + 1.25 * tall, p.y)));
    }
    if (fade <= 0.0 || p.y > ART_ROWS) { colour = vec4(0.0, 0.0, 0.0, 1.0); return; }
    chief = chief_slot();
    vec2 lean = f.own[0].zw;
    float rain = f.sky.x, snow = f.sky.y;
    float horizon = HORIZON + 1.5;
    vec3 c;

    // The sky is seen three ways, straight, in the wet sand and in the sea, and built in one place: every ground value
    // is found first, then the sky for each way that shows it, then the rest.
    bool above = p.y < horizon;
    vec2 q = p - lean * (above ? vec2(2.0, 1.0) : mix(vec2(2.0, 1.0), vec2(0.0), smoothstep(HORIZON, 1100.0, p.y)));
    vec2 g = vec2(0.0), gloss_at = vec2(0.0), gloss_slope = vec2(0.0);
    vec3 gloss_view = vec3(0.0);
    float edge = 0.0, minute = 0.0, front = 0.0, L = 0.0, soaked = 0.0, film = 0.0, wetted = 0.0, over = 0.0;
    bool beach = false;
    Facet water_at;
    if (!above) {
        g.y = FOCAL * EYE / max(q.y - HORIZON, 1.0);
        g.x = (q.x - 540.0) * g.y / FOCAL;

        float wet, drying;
        wash(g.x, edge, wet, drying);
        minute = tongue(g);
        float ax = g.x * FOCAL / g.y;
        float reached = ax + 60.0 * (noise(g * vec2(3.0, 1.0)) - 0.5);
        edge -= 0.62 * exp(-pow((reached - 505.0) / 105.0, 2.0)) + 0.30 * exp(-pow((reached + 300.0) / 75.0, 2.0))
            + 0.07 * (noise_row(g.x * 6.0, 13.0) - 0.5) - 0.04;
        front = min(edge, minute);

        // ---- the beach
        beach = g.y < front + 0.05;
        if (beach) {
            vec4 b = q.y > SAND_TOP + 0.5 ? at(vec2(q.x < 0.5 ? 0.5 : min(q.x, 1079.5), q.y - SAND_TOP)) : vec4(0.0);
            L = lit(q.x, q.y, 170.0);
            float grain = b.r * b.r;
            c = key_colour() * grain * grain * (0.004 + 0.055 * L * L) + sky_fill() * b.g * b.g * 0.02;
            // loose grains that flash
            vec2 cell = floor(q / 2.3);
            float h = hash(cell);
            if (h > 0.985) c += key_colour() * smoothstep(0.985, 1.0, h) * (0.03 + 0.55 * L * L)
                * (0.6 + 0.4 * sin(TIME * 1.7 + h * 900.0)) * (1.0 - 0.7 * DAY);
            // the figures and the colon; a changing one is smoothed away under its wave and pressed anew behind it. One
            // call in a loop kept as a loop: unrolled, the compiler builds the figure nine times over.
            [[dont_unroll]] for (int i = 0; i < 5; i++) {
                float told = f.own[4].x, gone = 1.0;
                if (turning(i) && f.own[1].z <= 0.46) {
                    told = f.own[4].y;
                    gone = 1.0 - smoothstep(0.22, 0.44, f.own[1].z);
                }
                int n = i < 4 ? digit_of(told, i) : digit_of(told, 0) < 0 && digit_of(told, 1) < 0 ? -1 : 0;
                figure(c, q, i, n, gone);
            }

            // the moon on the wet sand: the path tracer's ripples and grains under a moon at 985, moved with the moon,
            // and nearer us a way of broken light on the water lying in the ripples
            {
                vec2 at_bake = vec2(folded(q.x + 985.0 - f.own[2].x), q.y - SAND_TOP);
                float sheen = at_bake.y > 0.5 ? at(at_bake).b : 0.0;
                sheen = smoothstep(0.16, 0.85, sheen * sheen);
                float down = smoothstep(1150.0, 1235.0, q.y);
                float among = 1.0 - 0.8 * smoothstep(840.0, 900.0, q.y) * (1.0 - down);
                vec2 r1 = tile(WAVE_AT, g * vec2(170.0, 420.0) + TIME * vec2(2.0, 4.0)).rg - 0.5;
                vec2 r2 = tile(WAVE_AT, g * vec2(520.0, 1000.0) - TIME * vec2(3.0, 2.0) + 91.0).rg - 0.5;
                float tilt = r1.g + 0.6 * r2.g + 0.5 * r1.r;
                float way_x = path_x(q.y) - 110.0 - 0.45 * max(q.y - 1170.0, 0.0);
                float d = (q.x - way_x) / (60.0 + 0.30 * max(q.y - 1170.0, 0.0));
                float way = exp(-d * d) * down;
                float heart = exp(-pow((q.y - 1245.0) / 70.0, 2.0)) * way;
                float dash = smoothstep(0.27 - 0.20 * way, 0.31 - 0.17 * way, tilt + 0.25 * (noise(g * vec2(60.0, 40.0)) - 0.5));
                float open = (1.0 - pooled) * (1.0 - 0.85 * SUN) * (1.0 - 0.6 * DAY);
                c += key_colour() * open * (among * sheen * sheen * 0.45 + way * way * (dash * 0.9 + 0.012)
                    + heart * smoothstep(0.02, 0.10, tilt) * (0.5 + 1.4 * noise(g * vec2(45.0, 60.0))) + 0.10 * dash * exp(-d * d * 0.25) * down);
            }
            // just behind the wave the sand is soaked
            float just = minute < 90.0 ? smoothstep(-0.05, 0.1, g.y - minute) : 0.0;
            float after = 0.0;
            if (f.own[1].z > 0.46 && f.own[1].z < 1.0) {
                for (int i = 0; i < 4; i++)
                    if (turning(i)) after = max(after, (1.0 - smoothstep(70.0, 175.0, abs(g.x * FOCAL / g.y - PLACE_X[i]))) * (1.0 - smoothstep(0.75, 1.0, f.own[1].z)));
                after *= smoothstep(2.55, 3.0, g.y);
            }
            soaked = max(just, after) * (1.0 - pooled);
            // a thin sheet of water runs ahead of the foam: a mirror of the sky with a lobed, bright rim
            float reach_on = 0.20 + 0.22 * noise(vec2(g.x * 2.3, 8.0 + floor(TIME / CYCLE))) + 0.07 * noise_row(g.x * 9.0, 2.0);
            float ahead = front - g.y;
            film = fall(reach_on - 0.04, reach_on, ahead);
            wetted = max(soaked, film * (1.0 - pooled));
            if (wetted > 0.01) {
                gloss_view = normalize(vec3(g, -EYE));
                gloss_slope = (tile(WAVE_AT, g * vec2(230.0, 170.0) + TIME * vec2(2.0, 3.0)).rg - 0.5) * 0.09;
                vec3 r = reflect(gloss_view, normalize(vec3(-gloss_slope, 1.0)));
                vec2 sp = vec2(540.0 + FOCAL * r.x / r.y, HORIZON - FOCAL * abs(r.z) / r.y);
                gloss_at = vec2(clamp(sp.x, 0.0, 1079.0), clamp(sp.y, 0.0, 379.0));
            }
        } else c = vec3(0.0);
        over = smoothstep(-0.012, 0.016, g.y - front + 0.07 * (noise(g * vec2(9.0, 4.0)) - 0.5));
        if (over > 0.0) water_at = facet(g);
    }

    // one call, in a loop kept as a loop
    vec3 sky_straight = vec3(0.0), sky_gloss = vec3(0.0), sky_sea = vec3(0.0);
    [[dont_unroll]] for (int way = 0; way < 3; way++) {
        if (!(way == 0 ? above : way == 1 ? wetted > 0.01 : over > 0.0)) continue;
        vec3 seen = sky_at(way == 0 ? q : way == 1 ? gloss_at : water_at.sky, way == 0 ? 0.0 : way == 1 ? 0.6 : 1.0);
        if (way == 0) sky_straight = seen;
        else if (way == 1) sky_gloss = seen;
        else sky_sea = seen;
    }

    if (above) {
        c = sky_straight;
        if (rain <= 0.0) {
            vec2 cell = floor(q / 37.0);
            float h = hash(cell);
            if (h > 0.86) {
                vec2 star = (cell + 0.2 + 0.6 * vec2(hash(cell + 3.1), hash(cell + 7.7))) * 37.0;
                c += vec3(0.5, 0.58, 0.75) * fall(0.4, 1.7, length(q - star)) * pow(hash(cell + 1.3), 3.0)
                    * (0.7 + 0.3 * sin(TIME * (1.0 + h * 2.0) + h * 60.0)) * (1.0 - DAY) * (1.0 - SUN)
                    * (1.0 - smoothstep(250.0, 370.0, q.y)) * smoothstep(90.0, 220.0, length(q - f.own[2].xy));
            }
        }
        c = moon_disc(q, c);
    } else {
        if (beach) {
            if (wetted > 0.01) {
                vec3 gloss = sky_gloss * 0.5;
                gloss += key_colour() * min(glint(gloss_view, gloss_slope * 2.0, 0.09), 1.4) * (1.0 - 0.85 * SUN) * 0.30;
                c += gloss * soaked * 0.45 + key_colour() * film * (1.0 - pooled) * L * smoothstep(0.78, 0.92, noise(g * vec2(55.0, 30.0))) * 0.35;
            }
            // rain pits the dry sand
            if (rain > 0.0) {
                vec2 cell = floor(g * 34.0);
                vec2 d = fract(g * 34.0) - 0.3 - 0.4 * vec2(hash(cell), hash(cell + 9.0));
                c *= 1.0 - rain * 0.55 * fall(0.05, 0.22, length(d)) * step(hash(cell + 4.0), 0.6) * (1.0 - wetted);
            }
            if (f.pet.w > 0.5) {
                // the wet patch he stands on, his contact shadow, and the small prints he came by
                vec2 d = q - feet;
                vec2 e2 = d / (tall * vec2(1.15, 0.42));
                float grain = tile(WAVE_AT, g * vec2(300.0, 700.0) + TIME * vec2(2.0, 3.0)).g - 0.5;
                c += key_colour() * (1.0 - smoothstep(0.3, 1.0, length(e2))) * (0.020 + 0.11 * smoothstep(0.08, 0.2, grain)) * (1.0 - wetted * 0.5);
                c *= 1.0 - 0.85 * exp(-dot(d / (tall * vec2(0.42, 0.075)), d / (tall * vec2(0.42, 0.075))));
                for (int i = 1; i < 6; i++) {
                    float k = float(i);
                    vec2 step_at = feet + tall * vec2(0.30 * k + 0.02 * k * k, 0.04 * k + (mod(k, 2.0) - 0.5) * 0.14 + 0.03);
                    vec2 e = (q - step_at) / (tall * vec2(0.075, 0.032));
                    float print = fall(0.7, 1.3, length(e));
                    c *= 1.0 - 0.6 * print;
                    c += sky_fill() * 0.12 * fall(0.0, 0.5, abs(length(e - vec2(0.0, -0.35)) - 1.0)) * step(0.3, e.y);
                }
            }
        }

        // ---- the sea and the wash over it
        float light = lit(q.x, q.y, 130.0);
        float thin = minute < edge ? smoothstep(0.0, 0.45, edge - g.y) : 0.0;
        if (over > 0.0) {
            float spec;
            vec3 water = sea(q, g, water_at, sky_sea, spec);
            float s = g.y - front;
            // thin water over sand near the edge shows the dark sand through
            float deep = smoothstep(0.0, 1.6, s);
            water = mix(mix(c * 0.4, water, 0.45), water, deep);
            // between the lace the water is black, the more the nearer the front
            water *= mix(0.22, 1.0, smoothstep(0.2, 3.2, s));
            if (rain > 0.0 && g.y < 12.0) {
                vec2 cell = floor(g * 5.0);
                float age = fract(TIME * 1.1 + hash(cell));
                float ring = abs(length(fract(g * 5.0) - 0.5) - age * 0.45);
                water += key_colour() * rain * 0.12 * fall(0.0, 0.07, ring) * (1.0 - age);
            }
            if (q.y < ROCK_ROWS - 1.0) {
                float sway = 7.0 * (noise(vec2(q.x / 30.0, q.y / 3.5 - TIME * 1.3)) - 0.5);
                water *= 1.0 - 0.85 * at(ROCK_AT + vec2(clamp(q.x + sway, 0.5, 1079.0), q.y)).b;
            }
            c = mix(c, water, over * (1.0 - 0.28 * thin));
        }
        {
            float cyc = floor(TIME / CYCLE);
            vec4 fo = foam(g, g.y - front, g.y - edge, 0.9 * (hash(vec2(mod(cyc, 97.0), 2.0)) - 0.5), light);
            if (thin > 0.0) fo = mix(fo, thin_lace(q, g, g.y - front, light), thin);
            c = mix(c, fo.rgb, fo.a * (1.0 - pooled));
        }
        // the sea's far edge takes the air's colour
        c = haze_over(c, q.y - HORIZON);
    }

    // ---- the rocks and the headland, over sea and sky
    q = p - lean * vec2(4.0, 2.0);
    if (q.y > 0.5 && q.y < ROCK_ROWS - 0.5 && q.x < 1079.5) {
        vec4 r = at(ROCK_AT + vec2(max(q.x, 0.5), q.y));
        if (r.a > 0.0) {
            float away = 1.0 - smoothstep(382.0, 470.0, q.y);
            vec2 rc = ROCK_AT + vec2(max(q.x, 0.5), q.y);
            float lit_ = (r.r * 2.0 + at(rc + vec2(1.3, 0.0)).r + at(rc - vec2(1.3, 0.0)).r + at(rc + vec2(0.0, 1.3)).r
                + at(rc - vec2(0.0, 1.3)).r) / 6.0;
            float moon = lit_ * lit_, open = r.g * r.g * 0.25;
            vec3 rock = key_colour() * mix(0.012 * lit_ + 0.05 * moon + 0.30 * moon * moon * moon, 0.30 * moon, DAY)
                + sky_fill() * (open * 0.16 + 0.010);
            // the air over the far headland
            rock = mix(rock, mix(sky_low(), sky_top(), 0.25) * mix(0.25, 0.55, DAY), away * 0.22);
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

    // spray thrown up where the swell meets the foot of the point: a faint mist and fine drops that fly apart and are
    // soon gone, then it waits
    {
        float beat = TIME / 7.3, seed = mod(floor(beat), 225.0), age = fract(beat) / 0.22;
        vec2 from = vec2(228.0 + 150.0 * hash(vec2(seed, 3.0)), 452.0) - f.own[0].zw * vec2(4.0, 2.0);
        vec2 d = p - from;
        if (age < 1.0 && abs(d.x) < 70.0 && d.y < 6.0 && d.y > -80.0) {
            float high = 44.0 * sin(age * 3.14159) + 8.0, wide = 12.0 + 34.0 * age;
            vec2 q2 = vec2(d.x / wide, d.y / high);
            float body = exp(-q2.x * q2.x * 1.8) * smoothstep(-1.3, -0.1, q2.y) * fall(-0.1, 0.12, q2.y);
            // the drops ride the burst: specks off turned noise, so no rows show
            vec2 u = q2 * vec2(13.0, 17.0);
            u = vec2(0.80 * u.x - 0.60 * u.y, 0.60 * u.x + 0.80 * u.y) + 7.3 * seed;
            float drop = smoothstep(0.66, 0.90, noise(u) * 0.75 + 0.25 * noise(u.yx * 2.3 + 11.0));
            float much = body * (drop * 0.75 + 0.16 * noise(d / 9.0 + seed)) * (1.0 - age) * smoothstep(0.0, 0.12, age);
            c = mix(c, key_colour() * (0.30 + 1.2 * lit(p.x, p.y, 200.0)) + sky_fill(), much);
        }
    }

    // ---- boats: a warm lamp for each agent at work, one red one far out when you are asked
    int agents = int(f.own[3].z);
    [[dont_unroll]] for (int i = 0; i < agents + (f.own[1].y > 0.0 ? 1 : 0); i++) {
        float k = float(i);
        bool red = i >= agents;
        lamp(c, p, red ? 700.0 : 790.0 + 60.0 * k + 14.0 * sin(TIME * 0.02 + k * 2.0),
            red ? vec3(1.0, 0.012, 0.008) : vec3(1.0, 0.56, 0.16), red ? f.own[1].y * (1.05 + 0.25 * sin(TIME * 2.2)) : 0.55);
    }

    // ---- the words stand on black; behind a page the beach stands back
    c *= fade * back;
    // his red in the wet: feet first, right under his own, then the body, broken by the ripples
    if (f.pet.w > 0.5) {
        vec2 d = p - feet;
        if (d.y > 0.0 && d.y < 1.3 * tall && abs(d.x) < tall) {
            d.x += 5.0 * sin(d.y * 0.33 + TIME * 1.7) * smoothstep(4.0, 30.0, d.y);
            float body = 1.0 - smoothstep(0.65, 1.1, length((d - vec2(0.0, 0.52 * tall)) / (tall * vec2(0.54, 0.48))));
            float toes = 1.0 - smoothstep(0.6, 1.1, length(vec2(abs(d.x) - 0.19 * tall, d.y - 0.06 * tall) / (tall * vec2(0.11, 0.09))));
            float broken = 0.68 + 0.32 * smoothstep(-0.8, 0.8, sin(d.y * 0.55 + 2.0 * noise(p / 11.0) - TIME));
            float red = max(body * broken * (1.0 - 0.55 * smoothstep(0.45 * tall, 1.1 * tall, d.y)), toes);
            c = mix(c, vec3(0.17, 0.003, 0.002) * (1.0 - f.own[3].y), red * 0.92);
        }
    }
    c = srgb(c);
    c += (hash(gl_FragCoord.xy) - 0.5) / 255.0 * step(0.004, max(c.r, max(c.g, c.b)));
    colour = vec4(max(c, 0.0), 1.0);
}
