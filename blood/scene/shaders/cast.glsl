// Cast time: the time as four hollow digits of thick glass, part filled with red liquid, on a dark floor under one
// window. Shared by the half size pass (cast_1.frag: the room, the floor, every shadow and reflection) and the full one
// (cast_0.frag: the glass). `f.own`, filled by `Cast.frame` in ../cast.blood, pixels from the top left:
//   0..3  a digit's cell: centre, pixels a texel across and down
//   4     each digit's liquid surface, y
//   5     the surface's slope, its wave's height and phase, the floor's y
//   6     tilt x and y, night, cloud
//   7     rain, the pulse, the rain's clock, spare
//   8     the box the digits stand in: centre, half size
//   9     the low vessel of Sessions: centre, half size
//   10    lying (Sessions), sunk (app sheet), there (0 on other pages), a digit's unit (ink height / 100)
#include "stage.glsl"

#define UNIT f.own[10].w
#define FLOOR_Y f.own[5].w
#define TILT f.own[6].xy
#define NIGHT f.own[6].z
#define CLOUD f.own[6].w
#define RAIN f.own[7].x
#define PULSE f.own[7].y
#define WET_CLOCK f.own[7].z
// How far the glyph's outline is grown, in atlas texels: fat round strokes.
const float FAT = 3.5;

// What is stored in the half size pass: the square root, so the dark keeps its steps.
vec3 pack_light(vec3 c) { return sqrt(max(c, 0.0) * 0.8); }
vec3 unpack_light(vec3 c) { return c * c * 1.25; }

const vec3 RED_DEEP = vec3(0.055, 0.0, 0.002);
const vec3 RED = vec3(0.62, 0.004, 0.012);
const vec3 RED_HOT = vec3(1.0, 0.045, 0.03);

float hash(vec2 p) { return fract(sin(dot(p, vec2(41.31, 289.17))) * 43758.5453); }
float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
float sq(float x) { return x * x; }
float bump(float x, float at, float wide) { float a = (x - at) / wide; return exp(-a * a); }

// ---------------------------------------------------------------- the room

vec3 window_tone() {
    vec3 day = mix(vec3(1.0, 0.70, 0.46), vec3(0.72, 0.74, 0.78), CLOUD);
    return mix(day, vec3(0.30, 0.45, 0.80) * 0.7, NIGHT);
}

// ---------------------------------------------------------------- the shapes

float field(float glyph, vec2 q) {
    vec2 in_cell = clamp(q, vec2(0.5), CELL - 0.5);
    float v = textureLod(atlas, vec2((glyph * CELL.x + in_cell.x) / (CELL.x * 10.0), in_cell.y / CELL.y), 0.0).r;
    // Past the cell the distance goes on growing.
    return (0.5 - v) * 2.0 * SPREAD - FAT + length(q - in_cell);
}

// Distance and slope from four reads about the place; their mean is the distance, so the atlas's steps are smoothed.
vec3 sloped(float glyph, vec2 q) {
    float l = field(glyph, q - vec2(1.25, 0.0)), r = field(glyph, q + vec2(1.25, 0.0));
    float t = field(glyph, q - vec2(0.0, 1.25)), b = field(glyph, q + vec2(0.0, 1.25));
    return vec3(0.25 * (l + r + t + b), (r - l) * 1.2, (b - t) * 1.2);
}

float digit(int i, vec2 px, out vec2 g) {
    vec4 at = f.own[i];
    int shift = 12 - 4 * i;
    int now = (int(f.digits.x) >> shift) & 15, before = (int(f.digits.y) >> shift) & 15;
    g = vec2(0.0, -1.0);
    float k = smoothstep(0.0, 1.0, f.digits.z);
    // A place that empties keeps its old digit as it wears away; one that fills grows its new one.
    float gone = now <= 9 ? (before > 9 ? 1.0 - k : 0.0) : k;
    int glyph = now <= 9 ? now : before;
    if (glyph > 9 || gone >= 1.0 || f.clock.z <= 0.0) return 1e4;
    vec2 t = (px - at.xy) / at.zw;
    vec2 reach = abs(t) - CELL * 0.5;
    float out_by = max(reach.x, reach.y);
    if (out_by > 6.0) return (out_by + 6.0) * min(at.z, at.w);
    vec3 s = sloped(float(glyph), t + CELL * 0.5);
    s.x += 20.0 * gone;
    if (now != before && now <= 9 && before <= 9 && f.digits.z < 1.0) {
        s = mix(sloped(float(before), t + CELL * 0.5), s, k);
        s.x -= 5.0 * sin(3.14159 * k);
    }
    // Where the field is flat (the middle of a stroke, past its range) there is no way out, and none is made up.
    vec2 slope = s.yz / 3.0;
    g = normalize(slope / at.zw + vec2(1e-6)) * smoothstep(0.15, 0.75, length(slope));
    return s.x * min(at.z, at.w);
}

float rounded(vec2 p, vec2 half_size, float r, out vec2 g) {
    vec2 q = abs(p) - half_size + r;
    vec2 m = max(q, 0.0);
    float l = length(m);
    g = sign(p) * (l > 1e-4 ? m / l : (q.x > q.y ? vec2(1, 0) : vec2(0, 1)));
    return l + min(max(q.x, q.y), 0.0) - r;
}

// The nearest of the four digits, standing.
float nearest(vec2 px, out vec2 g, out int which) {
    float d = 1e4;
    which = 0;
    g = vec2(0.0, -1.0);
    for (int i = 0; i < 4; i++) {
        vec2 h;
        float e = digit(i, px, h);
        if (e < d) { d = e; g = h; which = i; }
    }
    return d;
}

float lying() { return f.own[10].x; }
float sunk() { return f.own[10].y; }

// The box the sculpture is in now, between standing, lying across the top and sunk to the bottom edge.
vec4 box_now() {
    vec4 b = mix(f.own[8], f.own[9], lying());
    vec4 low = vec4(f.screen.x * 0.5, f.screen.y * 0.925, f.own[8].zw * 0.55);
    return mix(b, low, sunk());
}

// From the window to where the digits stand.
vec2 standing(vec2 px, vec4 b) { return f.own[8].xy + (px - b.xy) * f.own[8].zw / max(b.zw, vec2(1.0)); }

// How far the change into the low vessel of Sessions has come.
float vessel_share() { return lying() * (1.0 - sunk()); }

float digits_at(vec2 px, out vec2 g, out int which) {
    vec4 b = box_now();
    float squeeze = min(b.z / f.own[8].z, b.w / f.own[8].w);
    return nearest(standing(px, b), g, which) * squeeze;
}

float vessel_at(vec2 px, out vec2 g) {
    vec4 b = box_now();
    return rounded(px - b.xy, b.zw, min(min(b.z, b.w), f.own[9].w) * 0.96, g);
}

// What casts the shadows and shows in the floor: the digits wear thin as the vessel fills out, never both whole.
float sculpture(vec2 px, out vec2 g, out int which) {
    float k = vessel_share();
    float d = 1e4;
    which = 0;
    g = vec2(0.0, -1.0);
    if (k < 1.0) d = digits_at(px, g, which) + k * k * UNIT * 14.0;
    if (k > 0.0) {
        vec2 h;
        vec4 b = box_now();
        float v = vessel_at(px, h) + (1.0 - k) * (1.0 - k) * min(b.z, b.w) * 1.05;
        if (v < d) { d = v; g = h; which = 0; }
    }
    return d;
}

struct Body {
    float d;       // to the outline, pixels, below 0 inside
    vec2 g;        // the way out
    float unit;    // a hundredth of the object's height, about
    float wall;    // the glass's thickness, pixels
    float level;   // the liquid's surface y; far below for none
    float centre;  // x the surface tips about
    float foot;    // the object's bottom y
    float pulse;   // 0..1: asking
    float agents;  // streams of bubbles
    float wave;    // extra wave of its own
    float soft;    // pixels out of focus
};

float level_of(int i) {
    vec4 b = box_now();
    float standing_y = b.y + (f.own[4][i] - f.own[8].y) * b.w / max(f.own[8].w, 1.0);
    return mix(standing_y, b.y + b.w * 0.12, lying() * (1.0 - sunk()));
}

// A small vessel at a mark: working sloshes, asking is full and beats, done is empty. A floor is a long bar of glass.
float mark_shape(int i, vec2 px, out vec2 g, out Body body) {
    vec4 box = f.boxes[i] * f.screen.xyxy;
    vec4 m = vec4(box.xy + 0.5 * box.zw, 0.5 * box.zw);
    float kind = f.kinds[i].x;
    bool shelf = kind > 5.5;
    vec2 half_size = m.zw;
    if (shelf) half_size.y = max(half_size.y, f.screen.x * 0.020);
    // An agent's mark is a capsule at its left end; the words beside it stay on the dark.
    else if (half_size.x > half_size.y * 1.6) {
        m.x -= half_size.x - half_size.y * 1.6;
        half_size.x = half_size.y * 1.6;
    }
    float round_by = shelf ? half_size.y * 0.75 : min(half_size.x, half_size.y) * 0.96;
    float d = rounded(px - m.xy, half_size, round_by, g);
    float u = half_size.y / (shelf ? 17.0 : 27.0);
    body.d = d; body.g = g; body.unit = u; body.wall = u * (shelf ? 4.0 : 3.6);
    body.centre = m.x; body.foot = m.y + half_size.y; body.agents = 0.0; body.soft = 0.0;
    body.pulse = kind < 1.5 ? PULSE : 0.0;
    body.wave = kind < 2.5 && kind > 1.5 ? u * 4.0 * sin(f.screen.z * 2.1 + float(i)) : 0.0;
    body.level = kind < 1.5 ? m.y - half_size.y * 0.42
        : kind < 2.5 ? m.y + half_size.y * 0.02
        : shelf ? m.y + half_size.y * 0.10 : 1e6;
    return d;
}

bool drawn_mark(int i) {
    float kind = f.kinds[i].x;
    return float(i) < f.counts.x && f.kinds[i].y > 0.004
        && (kind < 2.5 || (kind > 3.5 && kind < 4.5) || kind > 5.5);
}

float floor_now() { return mix(FLOOR_Y, f.own[9].y + f.own[9].w, lying()) + sunk() * f.screen.y; }

