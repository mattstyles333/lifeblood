// Cast time: the time as four hollow digits of thick glass, part filled with red liquid, on a dark floor under one
// window. The glass is not worked out here: `tools/cast_bake.py` rendered each digit, and a capsule, once, and `baked`
// holds what a ray through it did. Shared by the half size pass (cast_1.frag: the room, the floor, every shadow and
// reflection) and the full one (cast_0.frag: the glass). `f.own`, filled by `Cast.frame` in ../cast.blood, pixels from
// the top left:
//   0..3  a digit's cell: centre, pixels a texel across and down
//   4     each digit's liquid surface, y
//   5     the surface's slope, its wave's height and phase, the floor's y
//   6     tilt x and y, night, cloud
//   7     rain, the pulse, the rain's clock, the bubbles' clock
//   8     the box the digits stand in: centre, half size
//   9     where the glass of Sessions stands: centre, half size
//   10    lying (Sessions), sunk (app sheet), there (0 on other pages), a digit's unit (ink height / 100)
//   15    the colon: its middle x, the upper and the lower drop's y, a drop's half width (0: none)
#include "stage.glsl"

// Places and UVs stay in full precision; colour sums say mediump.
precision highp float;
precision highp int;

#define UNIT max(f.own[10].w, 0.25)
#define FLOOR_Y f.own[5].w
#define TILT f.own[6].xy
#define NIGHT f.own[6].z
#define CLOUD f.own[6].w
#define RAIN f.sky.x
// ambience.blood: the other weathers and the music. All nothing draws what was always drawn: keep each use behind an `if`.
#define SNOW f.sky.y
#define OVERCAST f.sky.z
#define FOG f.sky.w
#define SUN f.air.x
#define WIND f.air.y
#define PLAY f.air.z
#define SWELL f.air.w
// How much of the music moves things: nothing with reduced motion, which keeps the colour alone.
#define MOTION (PLAY * (1.0 - f.counts.z))
#define PULSE f.own[7].y
#define WET_CLOCK f.own[7].z
// How far the glyph's outline is grown, in atlas texels: as the bake grew it.
const float FAT = 3.5;

// What is stored in the half size pass: the square root, so the dark keeps its steps.
mediump vec3 pack_light(mediump vec3 c) { return sqrt(max(c, 0.0) * 0.8); }
mediump vec3 unpack_light(mediump vec3 c) { return c * c * 1.25; }

// The wine, which turns to amber while music plays. `tuned` is 0 where red has to stay: what is asked of the owner.
const mediump vec3 AMBER = vec3(1.0, 0.20, 0.004);
const mediump vec3 RED_DEEP_ = vec3(0.024, 0.0, 0.0006);
const mediump vec3 RED_ = vec3(0.38, 0.0008, 0.003);
const mediump vec3 RED_HOT_ = vec3(1.0, 0.010, 0.006);
float tuned = 1.0;
mediump vec3 wine_of(mediump vec3 own, float share) { float k = PLAY * tuned; return k > 0.0 ? mix(own, AMBER * share, k) : own; }
#define RED_DEEP wine_of(RED_DEEP_, 0.030)
#define RED wine_of(RED_, 0.42)
#define RED_HOT wine_of(RED_HOT_, 1.0)

float hash(vec2 p) { return fract(sin(dot(p, vec2(41.31, 289.17))) * 43758.5453); }
float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
float sq(float x) { return x * x; }
float bump(float x, float at, float wide) { float a = (x - at) / wide; return exp(-a * a); }

// Warm white with a trace of rose.
mediump vec3 window_tone() {
    mediump vec3 day = mix(vec3(1.0, 0.76, 0.62), vec3(0.74, 0.76, 0.80), CLOUD);
    if (RAIN > 0.0) day = mix(day, vec3(0.42, 0.58, 0.86), RAIN);
    if (SNOW > 0.0) day = mix(day, vec3(0.70, 0.84, 1.0), SNOW);
    if (FOG > 0.0) day = mix(day, vec3(0.70, 0.74, 0.76), FOG);
    if (SUN > 0.0) day = mix(day, vec3(1.0, 0.70, 0.38), SUN);
    day = mix(day, vec3(0.34, 0.47, 0.80) * 0.7, NIGHT);
    if (PLAY > 0.0) day = mix(day, vec3(1.0, 0.40, 0.08), PLAY * 0.9);
    return day + day * f.own[14].rgb; // the season's light
}

// ---------------------------------------------------------------- the bake

const vec2 LIGHTS = vec2(448.0, 560.0), FIELDS = vec2(224.0, 280.0), BLUR = vec2(56.0, 70.0);
const int CAPSULE = 10;
const float LIGHT_MAX = 4.0;

struct Glass {
    float window, rim; // light mirrored and carried to the eye
    vec2 off;          // where the ray comes out on the wall, pixels
    float depth;       // half the way through the air inside, atlas texels
    float through;     // how much of the wall comes through
    float ink;         // 1 inside the outline
};

const Glass NOTHING = Glass(0.0, 0.0, vec2(0.0), 0.0, 1.0, 0.0);

vec2 lights_uv(int s, vec2 q) {
    q = clamp(q, vec2(0.3), CELL - 0.3);
    return (vec2(s % 6, s / 6) * LIGHTS + q * (LIGHTS.x / CELL.x)) / vec2(textureSize(baked, 0));
}
vec2 fields_uv(int s, vec2 q) {
    q = clamp(q, vec2(0.6), CELL - 0.6);
    return (vec2(float(s) * FIELDS.x, 2.0 * LIGHTS.y) + q * (FIELDS.x / CELL.x)) / vec2(textureSize(baked, 0));
}

// The glass of shape `s` at `q` of its cell (atlas texels from the top left), `scale` pixels a texel.
Glass shape(int s, vec2 q, vec2 scale) {
    if (any(lessThan(q, vec2(0.0))) || any(greaterThan(q, CELL))) return NOTHING;
    vec4 l = textureLod(baked, lights_uv(s, q), 0.0);
    vec4 d = textureLod(baked, fields_uv(s, q), 0.0);
    l *= l * LIGHT_MAX;
    // Two lights a little apart: the phone's lean slides the reflections from one to the other.
    float k = clamp(0.5 + TILT.x * 1.4 + 0.12 * sin(f.screen.z * 0.23), 0.0, 1.0);
    Glass g;
    g.window = mix(l.r, l.g, k);
    g.rim = mix(l.b, l.a, k);
    vec2 off = (d.rg * 255.0 - 128.0) / 2.0;
    g.off = vec2(off.x, -off.y) * scale;
    g.depth = d.b * 255.0 / 16.0;
    g.through = d.a * 255.0 / 252.0;
    g.ink = clamp(max(1.0 - g.through, g.depth * 0.5) * 3.0 + (l.r + l.b) * 2.0, 0.0, 1.0);
    return g;
}

// A capsule of any length: the bake's ends as they are and its middle drawn out. `p` from its centre, pixels.
vec2 capsule_cell(vec2 p, vec2 half_size, out vec2 scale) {
    float s = half_size.y / 32.0;
    float end = 34.0;
    float reach = max(half_size.x / s, end);
    float x = p.x / s;
    float a = abs(x);
    float inner = reach - end; // the drawn out part, texels
    float cell_x = a > inner ? (62.0 - end) + (a - inner) : a / max(inner, 1e-3) * (62.0 - end);
    scale = vec2(s);
    return vec2(64.0 + sign(x) * cell_x, 80.0 + p.y / s);
}

// ---------------------------------------------------------------- the places

float lying() { return f.own[10].x; }
float sunk() { return f.own[10].y; }

// The box the sculpture is in now, between standing, lying across the top and sunk to the bottom edge.
vec4 box_now() {
    vec4 b = mix(f.own[8], f.own[9], lying());
    vec4 low = vec4(f.screen.x * 0.5, f.screen.y - f.own[8].w * 0.70, f.own[8].zw * 0.74);
    return mix(b, low, sunk());
}

// How far the digits have gone for the glass of Sessions, which is the mark the interface puts over its title.
float vessel_share() { return lying() * (1.0 - sunk()); }

float floor_now() { return mix(FLOOR_Y, f.own[9].y + f.own[9].w, lying()) + sunk() * f.screen.y; }

// Digit `i` now: its cell's centre and pixels a texel, in the box it is in.
vec4 digit_place(int i) {
    vec4 b = box_now();
    vec2 k = b.zw / max(f.own[8].zw, vec2(1.0));
    float squeeze = mix(1.0, min(k.x, k.y), sunk());
    k = sunk() > 0.0 ? vec2(squeeze) : vec2(1.0);
    vec4 at = f.own[i];
    vec2 centre = mix(at.xy, b.xy + (at.xy - f.own[8].xy) * k, sunk());
    return vec4(centre, at.zw * k);
}

// Drop `j` of the colon, 0 the upper: its centre and half size, moved and shrunk with the digits.
vec4 drop_box(int j) {
    vec4 d = f.own[15];
    vec2 centre = vec2(d.x, j == 0 ? d.y : d.z);
    vec4 b = box_now();
    float k = mix(1.0, min(b.z / max(f.own[8].z, 1.0), b.w / max(f.own[8].w, 1.0)), sunk());
    if (sunk() > 0.0) centre = mix(centre, b.xy + (centre - f.own[8].xy) * k, sunk());
    else k = 1.0;
    return vec4(centre, vec2(1.04, 1.0) * d.w * k);
}

float level_of(int i) {
    vec4 at = digit_place(i);
    return at.y + (f.own[4][i] - f.own[i].y) * at.w / max(f.own[i].w, 1e-3);
}

// Which glyphs a place shows: the one now, the one before, how far between, and how much of it there is.
void glyphs(int i, out int now, out int before, out float k, out float here) {
    int shift = 12 - 4 * i;
    now = (int(f.digits.x) >> shift) & 15;
    before = (int(f.digits.y) >> shift) & 15;
    k = smoothstep(0.0, 1.0, f.digits.z);
    here = now <= 9 ? (before > 9 ? k : 1.0) : (before <= 9 ? 1.0 - k : 0.0);
    if (now > 9) now = before;
    if (before > 9) before = now;
    if (f.clock.z <= 0.0 || now > 9) here = 0.0;
}

// Distance to the nearest standing digit, pixels, below 0 inside: for shadows and the floor. `which` digit it is.
float sculpture(vec2 px, out int which) {
    float best = 1e4;
    which = 0;
    for (int i = 0; i < 4; i++) {
        int now, before;
        float k, here;
        glyphs(i, now, before, k, here);
        if (here <= 0.0) continue;
        vec4 at = digit_place(i);
        vec2 t = (px - at.xy) / at.zw;
        vec2 reach = abs(t) - CELL * 0.5;
        float out_by = max(reach.x, reach.y);
        float e;
        if (out_by > 0.0) e = out_by + 14.0;
        else {
            vec2 c = t / CELL + 0.5;
            float d = digit_distance(now, c);
            if (now != before && k < 1.0) d = mix(digit_distance(before, c), d, k);
            e = -d - FAT;
        }
        e = e * min(at.z, at.w) + (1.0 - here) * 200.0;
        if (e < best) { best = e; which = i; }
    }
    if (f.clock.z > 0.0 && f.own[15].w > 0.0)
        for (int j = 0; j < 2; j++) {
            vec4 d = drop_box(j);
            best = min(best, length(px - d.xy) - d.w);
        }
    return best;
}

// A small vessel at a mark: working sloshes, asking is full and beats, done is empty. A floor is a long shelf of glass.
// Returns its centre and half size.
vec4 mark_box(int i) {
    vec4 box = f.boxes[i] * f.screen.xyxy;
    vec4 m = vec4(box.xy + 0.5 * box.zw, 0.5 * box.zw);
    if (f.kinds[i].x > 5.5) {
        float h = max(m.w, f.screen.x * 0.026);
        m.y += h - m.w;
        m.w = h;
    } else if (m.z > m.w * 1.6) {
        // An agent's mark is a capsule at its left end; the words beside it stay on the dark.
        m.x -= m.z - m.w * 1.6;
        m.z = m.w * 1.6;
    }
    return m;
}

bool drawn_mark(int i) {
    float kind = f.kinds[i].x;
    return float(i) < f.counts.x && f.kinds[i].y > 0.004 && f.boxes[i].z > 0.0 && (kind > 5.5 || f.boxes[i].w > 0.0)
        && (kind < 2.5 || (kind > 3.5 && kind < 4.5) || kind > 5.5);
}

// How full a mark's vessel is, 0 empty to 1; below 0 none.
float mark_fill(int i) {
    float kind = f.kinds[i].x;
    return kind < 1.5 ? 0.72 : kind < 2.5 ? 0.50 : kind > 5.5 ? 0.42 : -1.0;
}
