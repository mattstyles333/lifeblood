// Shared by the land's shaders. `Frame` mirrors the struct of that name in world.blood.
layout(set = 0, binding = 0, std140) uniform FrameBlock {
    mat4 clip;
    vec3 eye;     float ripple;      // seconds, back to 0 after ten times tau
    vec3 right;   float loop_length;
    vec3 up;      float lamps;       // how many are lit
    vec3 ahead;   float spare_b;
    vec3 toward;  mediump float stars;
    mediump vec3 glow;    mediump float sun;
    mediump vec3 zenith;  float haze;
    mediump vec3 horizon; mediump float snow; // winter, autumn and spring (year.blood), 0 on a plain day
    mediump vec3 low;     mediump float turn;
    mediump vec3 high;    mediump float fresh;
    uint first_row, spare_f, spare_g, spare_h;
    vec4 gusts[4];                   // x, z, radius of the front, power
} f;

const float TAU = 6.28318530718;
// The land repeats every so many units along z, and so must everything drawn on it: noise by its lattice, waves by whole turns.
const float LOOP = 512.0;
const float WATER = -58.0;
// Moves the whole picture up by this much of half its height, like the rising front of a camera: more land, and upright
// things stay upright. wind.blood knows it as a slope.
const float LENS = 0.30;

vec4 place(vec3 at) {
    vec4 p = f.clip * vec4(at, 1.0);
    p.y += LENS * p.w;
    p.z = p.w - 2.0; // no far edge
    return p;
}

// Mirrors `stream` in terrain.blood.
float stream(float z) {
    float turn = TAU * z / LOOP;
    return 8.0 * sin(turn) + 3.2 * sin(2.0 * turn + 1.3) - 17.0 + 15.0 * sin(5.0 * turn + 0.7) + 6.0 * sin(8.0 * turn + 2.0);
}

vec4 hash4(vec4 x, vec4 y) {
    vec4 a = fract(x * 0.1031), b = fract(y * 0.1030), c = fract(x * 0.0973);
    vec4 d = a * (b + 33.33) + b * (c + 33.33) + c * (a + 33.33);
    return fract((a + b + 2.0 * d) * (c + d));
}

// `hash4` of the four corners of a cell. They share two columns and two rows, so each is turned over once.
vec4 corners(vec2 cell, float laps) {
    vec4 at = mod(vec4(cell, cell + 1.0), laps);
    vec2 x = at.xz + 211.0, y = at.yw + 17.0;
    vec4 a = fract(x * 0.1031).xyxy, b = fract(y * 0.1030).xxyy, c = fract(x * 0.0973).xyxy;
    vec4 d = a * (b + 33.33) + b * (c + 33.33) + c * (a + 33.33);
    return fract((a + b + 2.0 * d) * (c + d));
}

// Smooth noise in 0..1 and its slope along x and y. It repeats every `laps` cells, both ways.
vec3 noised(vec2 p, float laps) {
    vec2 i = floor(p), t = p - i;
    vec4 h = corners(i, laps);
    vec2 u = t * t * t * (t * (t * 6.0 - 15.0) + 10.0), du = 30.0 * t * t * (t * (t - 2.0) + 1.0);
    float kx = h.y - h.x, ky = h.z - h.x, kk = h.x - h.y - h.z + h.w;
    return vec3(h.x + kx * u.x + ky * u.y + kk * u.x * u.y, du * (vec2(kx, ky) + kk * u.yx));
}

float noise(vec2 p, float laps) {
    vec2 i = floor(p), t = p - i;
    vec4 h = corners(i, laps);
    t = t * t * (3.0 - 2.0 * t);
    vec2 row = mix(h.xz, h.yw, t.x);
    return mix(row.x, row.y, t.y);
}

// The same at an angle to the axes, so its cells don't line up with the coarser ones. `p` still repeats after `laps`.
vec3 askew(vec2 p, float laps) {
    vec3 n = noised(vec2(p.x + p.y, p.y - p.x), laps);
    return vec3(n.x, n.y - n.z, n.y + n.z);
}

// A drift that never starts over: once round a circle in the time `ripple` takes. Nobody sees the way it turns.
vec2 drift(float size) { return size * vec2(cos(0.1 * f.ripple), sin(0.1 * f.ripple)); }

// The horizon without its red: that stays low in the sky and out of the shade.
// Colours are worked out in half floats (mediump). Positions, directions, noise and high powers stay full.
mediump vec3 cool() { return min(f.horizon, f.horizon.b * vec3(0.66, 0.84, 1.0)); }

// The colour of air in the shade: the light of the whole sky, more blue than the horizon alone.
mediump vec3 shade_air() {
    mediump vec3 c = mix(f.zenith * 1.25, cool(), 0.42);
    return mix(c, vec3(dot(c, vec3(0.25, 0.60, 0.15))), 0.25);
}

// The sky without its sun, moon, clouds and stars.
mediump vec3 sky(vec3 ray) {
    float h = max(ray.y, 0.0);
    mediump vec3 c = mix(f.zenith, cool(), exp(-h * 9.0));
    c = mix(c, f.horizon, exp(-h * 16.0));
    float near_light = max(dot(ray, f.toward), 0.0);
    float close = near_light * near_light;
    close *= close; close *= close; close *= close; // to the 16th
    float closer = close * close; closer *= closer; closer *= closer; // to the 128th
    return c + f.glow * (0.055 * close + 0.13 * closer) * exp(-h * 7.0);
}

// What far things fade to: that air, gold towards the sun.
mediump vec3 hazy(vec3 ray) {
    float near_light = max(dot(ray, f.toward), 0.0);
    near_light *= near_light; near_light *= near_light; near_light *= near_light;
    return shade_air() * 0.86 + f.glow * (0.012 + 0.085 * near_light * near_light * near_light);
}

// The far hills themselves, under all that air.
mediump vec3 far_hill() {
    mediump vec3 c = f.zenith * 0.50 + f.horizon * 0.06 + f.low * f.glow * 0.05;
    if (f.snow > 0.0) c = mix(c, shade_air() * 0.95 + f.glow * 0.07, 0.30 * f.snow);
    return c;
}

// Filmic curve, sRGB, and just enough noise to hide the steps of 8-bit colour.
vec4 finish(mediump vec3 c, vec2 pixel) {
    c *= 0.62;
    c = clamp((c * (2.51 * c + 0.03)) / (c * (2.43 * c + 0.59) + 0.14), 0.0, 1.0);
#ifdef LAND_LOOK
    // Land's sRGB curve: three square roots instead of a power, off by 0.13 of an 8-bit step at most.
    mediump vec3 r2 = sqrt(c), r4 = sqrt(r2), r8 = sqrt(r4);
    c = mix(12.92 * c, 0.654571 * r2 + 0.698447 * r4 - 0.331157 * r8 - 0.022370 * c, step(0.0031308, c));
#else
    c = mix(12.92 * c, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
#endif
    float grain = fract(52.9829189 * fract(dot(pixel, vec2(0.06711056, 0.00583715))));
    return vec4(c + (grain - 0.5) / 255.0, 1.0);
}
