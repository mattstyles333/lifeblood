#version 450
#extension GL_GOOGLE_include_directive : require
#include "stage.glsl"

// Desert: dunes, the time cut from sandstone standing in the crest. The dune and the stones are path traced offline
// (tools/desert_*.py) with each light in its own channel; here they are coloured by the hour, the figures throw their
// shadows by the real sun, and the sand moves. All places are art pixels, 1080 x 2340, y down.
// own[0]: how far the art is shifted down, art px per screen px, lean x, lean y. own[1]: seconds, needs you, the
// minute's change 0..1, calm. own[2]: the sun's direction (x right, y away, z up), how much of the light is the
// morning's. own[3]: moon 0..1, light look 0..1, the row the words start at, how much shows behind a page.
// own[4]: working agents, the clock shown.
layout(location = 0) out vec4 colour;

const vec2 ATLAS = vec2(2160.0, 2640.0);
const float FOCAL = 6600.0, CAM_Z = 0.92, HORIZON = 632.0, AWAY = 20.0;
const float TOP = 430.0, BOTTOM = 1750.0;
const vec2 SPRITE = vec2(270.0, 420.0);
const float FOOT = 370.0;
const float SLOT[5] = float[](150.0, 372.0, 708.0, 925.0, 540.0); // four figures, the colon
const float FEET[5] = float[](924.0, 944.0, 971.0, 996.0, 956.0);

float hash(vec2 p) {
    vec3 q = fract(p.xyx * vec3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}

float noise2(vec2 p) {
    vec2 i = floor(p), k = fract(p);
    k = k * k * (3.0 - 2.0 * k);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), k.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + 1.0), k.x), k.y);
}

float fbm(vec2 p) {
    return noise2(p) * 0.55 + noise2(p * 2.13 + 7.1) * 0.29 + noise2(p * 4.41 + 3.7) * 0.16;
}

// The far dune's crest, and how high the row of feet stands across the screen.
float crest_row(float x) {
    const float XS[9] = float[](-500.0, -40.0, 130.0, 330.0, 520.0, 720.0, 900.0, 1150.0, 1600.0);
    const float YS[9] = float[](960.0, 850.0, 700.0, 640.0, 585.0, 540.0, 575.0, 680.0, 700.0);
    for (int i = 1; i < 9; i++)
        if (x <= XS[i]) return mix(YS[i - 1], YS[i], smoothstep(0.0, 1.0, (x - XS[i - 1]) / (XS[i] - XS[i - 1])) * 0.5
            + 0.5 * clamp((x - XS[i - 1]) / (XS[i] - XS[i - 1]), 0.0, 1.0));
    return 700.0;
}

float ridge_row(float x) {
    return x < 150.0 ? mix(890.0, 924.0, clamp((x + 60.0) / 210.0, 0.0, 1.0))
        : x < 925.0 ? 924.0 + (x - 150.0) * 0.093 : 996.0 + (x - 925.0) * 0.1;
}

// ---- the light of the hour: 'dusk' is the low sun, 'moon' the night, 'day' the light look

vec3 ramp5(float x, vec3 a, vec3 b, vec3 c, vec3 d, vec3 e) {
    vec3 r = mix(vec3(0.0), a, clamp(x / 0.02, 0.0, 1.0));
    r = mix(r, b, clamp((x - 0.02) / 0.04, 0.0, 1.0));
    r = mix(r, c, clamp((x - 0.06) / 0.07, 0.0, 1.0));
    r = mix(r, d, clamp((x - 0.13) / 0.11, 0.0, 1.0));
    return mix(r, e, clamp((x - 0.24) / 0.22, 0.0, 1.0));
}

#define MOON f.own[3].x
#define DAY f.own[3].y

vec3 pick(vec3 dusk, vec3 moon, vec3 day) {
    return mix(mix(dusk, moon, MOON), day, DAY) / 255.0;
}

vec3 sand_colour(float lit, float open) {
    vec3 c = ramp5(lit, pick(vec3(30, 9, 2), vec3(5, 7, 13), vec3(40, 16, 6)),
        pick(vec3(88, 30, 7), vec3(17, 23, 39), vec3(96, 46, 17)),
        pick(vec3(170, 72, 18), vec3(44, 56, 82), vec3(170, 94, 40)),
        pick(vec3(226, 118, 36), vec3(82, 100, 138), vec3(214, 134, 66)),
        pick(vec3(255, 178, 94), vec3(182, 200, 232), vec3(238, 172, 102)));
    return c + open * pick(vec3(40, 17, 9), vec3(8, 13, 27), vec3(62, 40, 32));
}

vec3 haze_colour() { return pick(vec3(96, 46, 24), vec3(24, 30, 48), vec3(150, 108, 84)); }

vec3 glow_colour() { return pick(vec3(240, 130, 48), vec3(120, 142, 190), vec3(236, 176, 116)); }

vec3 sky_colour(vec2 p) {
    float toward = exp(-pow((p.x - 700.0 + 900.0 * f.own[2].x) / 640.0, 2.0));
    float low = smoothstep(120.0, 690.0, p.y);
    vec3 top = pick(vec3(0.0), vec3(0.0), vec3(12, 17, 34));
    vec3 mid = pick(vec3(26, 16, 18), vec3(7, 10, 20), vec3(58, 52, 66));
    vec3 foot = pick(vec3(118, 58, 30) * (0.6 + 0.55 * toward), vec3(26, 34, 56), vec3(168, 116, 82));
    vec3 c = mix(top, mid, smoothstep(0.05, 0.6, low));
    return mix(c, foot, smoothstep(0.45, 1.0, low));
}

float stars(vec2 p, float time) {
    vec2 cell = floor(p / 46.0);
    float h = hash(cell);
    if (h < 0.66) return 0.0;
    vec2 at = (cell + 0.15 + 0.7 * vec2(hash(cell + 3.1), hash(cell + 7.7))) * 46.0;
    float big = pow(hash(cell + 11.3), 5.0);
    float twinkle = 0.78 + 0.22 * sin(time * (0.7 + 2.0 * hash(cell + 2.0)) + h * 40.0);
    return smoothstep(1.6 + 1.8 * big, 0.3, length(p - at)) * (0.45 + 0.9 * big) * twinkle;
}

// Sand blown off the far crest: a plume that leaves the edge and climbs away downwind, lit from behind.
float veil(vec2 p, float time) {
    float crest = crest_row(p.x);
    float up = crest - p.y;
    if (up < -26.0 || up > 360.0) return 0.0;
    // the wind carries it left and up: sample along lines that climb to the upper left
    vec2 q = vec2(p.x + time * 46.0, up - (760.0 - p.x) * 0.17);
    float roll = fbm(vec2(q.x / 190.0, q.y / 80.0 - time * 0.12));
    float streak = fbm(vec2(q.x / 170.0, q.y / 14.0 + 0.9 * roll));
    float puff = fbm(vec2(q.x / 46.0, q.y / 24.0));
    float tall = 20.0 + 190.0 * roll * roll * smoothstep(900.0, 250.0, p.x);
    float body = up > 0.0 ? exp(-up / tall) : exp(up / 9.0);
    float along = smoothstep(-60.0, 200.0, p.x) * smoothstep(900.0, 560.0, p.x);
    float thick = body * along * clamp(streak * 1.35 + puff * 0.75 - 0.62, 0.0, 1.15);
    // it is sand: fine dark and bright specks, dense low down, single grains at the fringe
    vec2 g = vec2(p.x + time * 190.0, p.y + (p.x + time * 190.0) * 0.17);
    float speck = noise2(vec2(g.x / 5.0, g.y / 1.8));
    float lone = step(0.965, hash(floor(vec2(g.x / 6.0, g.y / 2.6)))) * body * along * smoothstep(0.35, 0.7, streak);
    return thick * (0.45 + 1.1 * speck) + lone * 0.5;
}

// ---- the stones

int figure(int slot) {
    int shift = 12 - 4 * slot;
    float z = f.own[1].z;
    int n = (int(z < 0.5 ? f.digits.y : f.digits.x) >> shift) & 15;
    return n > 9 ? -1 : n;
}

vec4 sprite(int n, vec2 q) {
    if (n < 0 || any(lessThan(q, vec2(0.5))) || any(greaterThan(q, SPRITE - 0.5))) return vec4(0.0);
    vec2 from = vec2(float(n % 4) * SPRITE.x, (BOTTOM - TOP) + float(n / 4) * SPRITE.y);
    return textureLod(baked, (from + q) / ATLAS, 0.0);
}

// How much of the sun the figures keep from a point of the sand at p.
float shadow(vec2 p, float time) {
    vec3 sun = f.own[2].xyz;
    float most = 0.0;
    for (int i = 0; i < 6; i++) {
        int slot = i < 4 ? i : 4;
        int n = i < 4 ? figure(i) : (figure(0) < 0 && figure(1) < 0 ? -1 : 6 + i);
        if (n < 0) continue;
        float row = FEET[slot];
        if (p.y < row - 30.0) continue;
        float zr = CAM_Z - (row - HORIZON) * AWAY / FOCAL;
        float away = (CAM_Z - zr) * FOCAL / max(p.y - HORIZON, 1.0);
        float t = (AWAY - away) / sun.y;
        if (t < -0.05 || t > 22.0) continue;
        t = max(t, 0.0);
        float gx = (p.x - 540.0) * away / FOCAL;
        vec2 q = vec2((gx + sun.x * t) * FOCAL / AWAY + 540.0 - SLOT[slot] + 0.5 * SPRITE.x, FOOT - sun.z * t * FOCAL / AWAY);
        // the edge softens the farther it falls
        float soft = 1.0 + 1.1 * t;
        if (abs(q.x - 0.5 * SPRITE.x) > 0.5 * SPRITE.x + soft || q.y < -soft || q.y > SPRITE.y + soft) continue;
        float cover = 0.0;
        cover += sprite(n, q + vec2(-soft, soft * 0.5)).a + sprite(n, q + vec2(soft, -soft * 0.5)).a;
        cover += sprite(n, q).a;
        // under the sand the block carries on
        if (q.y > 352.0) cover = max(cover, 3.0 * sprite(n, vec2(q.x, 350.0)).a);
        most = max(most, cover / 3.0 * clamp(1.2 - t / 19.0, 0.0, 1.0));
    }
    return most;
}

vec3 stone_colour(vec4 s, vec2 p) {
    vec3 v = s.rgb * s.rgb * 1.2;
    float morning = f.own[2].w;
    float key = mix(v.r, v.g, morning);
    // brown-grey weathered sandstone, well under the sand
    vec3 sun = pick(vec3(255, 160, 92), vec3(120, 146, 196), vec3(246, 196, 150));
    vec3 sky = pick(vec3(116, 84, 80), vec3(44, 58, 92), vec3(150, 136, 146));
    vec3 rock = pick(vec3(210, 180, 160), vec3(188, 184, 190), vec3(208, 182, 166));
    vec3 lin = rock * rock * (pow(sun, vec3(2.2)) * pow(key, 1.12) * mix(2.3, 1.7, MOON) + pow(sky, vec3(2.2)) * v.b * mix(0.42, 0.55, DAY));
    return pow(max(lin, 0.0), vec3(1.0 / 2.2));
}

// ---- moving sand

// Grains streaming low over the ground, left with the wind.
float grains(vec2 p, float time, float cell, float speed) {
    vec2 q = vec2(p.x + time * speed, p.y - p.x * 0.19);
    vec2 size = vec2(cell * 4.0, cell);
    vec2 i = floor(q / size);
    float h = hash(i);
    if (h < 0.6) return 0.0;
    vec2 d = q - (i + vec2(0.3 + 0.4 * hash(i + 1.7), 0.2 + 0.6 * hash(i + 5.3))) * size;
    return smoothstep(1.7, 0.3, abs(d.y)) * smoothstep(9.0 * hash(i + 2.2) + 3.0, 0.0, abs(d.x)) * (h - 0.6) * 2.5;
}

void main() {
    float time = f.own[1].x;
    vec2 p = vec2((gl_FragCoord.x - 0.5 * f.screen.x) * f.own[0].y + 540.0, gl_FragCoord.y * f.own[0].y - f.own[0].x);
    float words = f.own[3].z;
    float fade = 1.0 - smoothstep(words - 170.0, words + 150.0, p.y + 0.02 * (540.0 - p.x));
    if (p.y > BOTTOM || fade <= 0.0) { colour = vec4(0.0, 0.0, 0.0, 1.0); return; }
    vec2 lean = f.own[0].zw;

    // ---- sky
    vec2 sky_at = p - lean * vec2(5.0, 3.0);
    vec3 c = sky_colour(sky_at);
    if (sky_at.y < 640.0) {
        float s = stars(sky_at + vec2(time * 0.35, 0.0), time) * (1.0 - smoothstep(260.0, 600.0, sky_at.y)) * (1.0 - DAY);
        c += s * mix(vec3(0.62, 0.58, 0.54), vec3(0.72, 0.8, 0.95), MOON);
    }

    // ---- the ground
    float cover = 0.0, depth = 1.0;
    float near = 0.0;
    vec2 at = p - lean * vec2(2.0, 1.0);
    if (at.y > TOP + 0.5 && at.y < BOTTOM - 0.5) {
        vec2 uv = vec2(clamp(at.x, 0.5, 1079.5), at.y - TOP);
        vec2 where = textureLod(baked, (uv + vec2(1080.0, 0.0)) / ATLAS, 0.0).rg;
        cover = where.r;
        depth = where.g / max(cover, 0.004);
        depth *= depth; // kept as a square root
        if (cover > 0.0) {
            vec4 v = textureLod(baked, uv / ATLAS, 0.0);
            v = v * v * 0.5;
            float sun = mix(mix(v.r, v.g, f.own[2].w), v.b, MOON);
            float open = v.a;
            float away = depth * 60.0;
            near = 1.0 - smoothstep(22.0, 27.0, away);
            float lit = sun * mix(1.6, 0.72, MOON);
            // grain at the screen's own sharpness, coarser near by; a few bright faces that glint
            float grain = noise2(at / 2.1) - 0.5 + 0.6 * (hash(floor(at / 1.6)) - 0.5);
            lit *= 1.0 + mix(0.22, 0.30, near) * grain + 0.16 * (fbm(at / vec2(150.0, 46.0)) - 0.5);
            // the slope turns from the sun as it falls towards us
            lit *= 1.0 - 0.42 * smoothstep(1100.0, 1680.0, at.y);
            lit *= 1.0 - 0.20 * (1.0 - near);
            float shade = near > 0.0 && at.y > 890.0 ? near * shadow(at, time) : 0.0;
            lit *= 1.0 - 0.86 * shade;
            vec3 sand = sand_colour(lit, open * (1.0 - 0.4 * shade));
            float glint = step(0.9975, hash(floor(at / 2.0) + 17.0)) * step(0.1, lit) * (0.5 + 0.5 * sin(time * 1.7 + 40.0 * hash(floor(at / 2.0))));
            sand += glint * 0.28 * glow_colour();
            // the air between: the far dune stands back in it, most where the ground is low
            float far = smoothstep(23.0, 34.0, away);
            float low = smoothstep(crest_row(at.x) - 40.0, ridge_row(at.x), at.y);
            far = max(far, (1.0 - near) * smoothstep(900.0, 300.0, at.x) * smoothstep(700.0, 760.0, at.y));
            sand = mix(sand, haze_colour(), far * (0.18 + 0.55 * low));
            // the edge of the far crest catches the sun from behind
            float edge = exp(-abs(at.y - crest_row(at.x) - 3.0) / 4.0) * smoothstep(720.0, 330.0, at.x) * (1.0 - near);
            sand += edge * 0.45 * glow_colour();
            c = mix(c, sand, cover);
        }
    }

    // ---- dust hanging behind the figures, and the plume off the far crest
    float behind = 1.0 - near * cover;
    float hang = exp(-pow((p.y - ridge_row(p.x) + 110.0) / 120.0, 2.0));
    if (hang > 0.02) hang *= 0.35 + 0.9 * fbm(vec2((p.x + time * 24.0) / 260.0, p.y / 80.0));
    float toward = exp(-pow((p.x - 600.0 + 700.0 * f.own[2].x) / 560.0, 2.0));
    c = mix(c, haze_colour() * 1.35, clamp(hang * behind * (0.35 + 0.35 * toward), 0.0, 0.8));
    c += veil(p - lean * vec2(4.0, 2.0), time) * glow_colour() * mix(0.95, 0.5, MOON) * mix(1.0, 0.72, DAY);

    // ---- the caravan: a few lanterns far off, one for each agent at work, walking slowly
    int agents = int(f.own[4].x);
    for (int i = 0; i < agents; i++) {
        // one long walk across the far dune's face, out of sight at both ends
        float walked = mod(time * 2.2 + 120.0, 300.0);
        float x = 900.0 + float(i) * 34.0 - walked;
        float y = crest_row(x) + 40.0 + 5.0 * sin(x * 0.045) + 1.2 * sin(time * 3.0 + float(i) * 2.0);
        float show = smoothstep(0.0, 30.0, walked) * (1.0 - smoothstep(270.0, 300.0, walked));
        float flicker = 0.85 + 0.15 * sin(time * 7.0 + float(i) * 4.0);
        float d = length((p - vec2(x, y)) * vec2(1.0, 1.15));
        // the rider: a small dark shape under the light
        c *= 1.0 - 0.75 * show * smoothstep(1.0, 0.6, length((p - vec2(x + 1.0, y + 11.0)) / vec2(8.0, 6.0)));
        c += (vec3(1.0, 0.82, 0.52) * smoothstep(3.8, 1.2, d) + vec3(0.5, 0.26, 0.08) * exp(-d / 9.0)) * flicker * show;
    }

    // ---- the figures and the colon
    vec2 stand = p - lean * vec2(1.0, 0.0);
    float z = f.own[1].z;
    float changing = 0.0;
    for (int i = 0; i < 6; i++) {
        int slot = i < 4 ? i : 4;
        int n = i < 4 ? figure(i) : (figure(0) < 0 && figure(1) < 0 ? -1 : 6 + i);
        if (n < 0 || abs(stand.x - SLOT[slot]) > 0.5 * SPRITE.x) continue;
        vec2 q = stand - vec2(SLOT[slot] - 0.5 * SPRITE.x, FEET[slot] - FOOT);
        vec4 s = sprite(n, q);
        if (s.a <= 0.0) continue;
        vec3 rock = stone_colour(s, p);
        // the glow of the sand comes back up into its foot, and blown sand whitens it there
        float low = smoothstep(120.0, 0.0, FEET[slot] - stand.y);
        rock += low * s.b * sand_colour(0.16, 0.0) * 0.5;
        // drifted sand heaped against the foot, higher on the windward side, its own shade and grain
        float x = stand.x - SLOT[slot];
        float heap = FEET[slot] - stand.y - (8.0 + 26.0 * fbm(vec2(x / 34.0 + float(slot) * 9.0, 2.0)) - 0.10 * x);
        float grain = noise2(p / 2.1) - 0.5;
        float drift = smoothstep(2.5, -2.5, heap + 3.0 * grain);
        rock *= 1.0 - 0.4 * smoothstep(22.0, 0.0, heap) * (1.0 - drift);
        rock = mix(rock, sand_colour((0.22 - 0.001 * x) * (1.0 + 0.5 * grain) * smoothstep(-30.0, 0.0, heap) + 0.07, 0.4), drift);
        float dust = smoothstep(80.0, 4.0, FEET[slot] - stand.y) * fbm(vec2((stand.x + time * 70.0) / 46.0, stand.y / 9.0));
        rock = mix(rock, sand_colour(0.14, 0.3), 0.45 * dust);
        c = mix(c, rock, s.a);
    }

    // ---- the minute: a gust takes the figures that change, and the new ones stand where it passes
    if (z < 1.0) {
        for (int i = 0; i < 4; i++) {
            int shift = 12 - 4 * i;
            if (((int(f.digits.x) >> shift) & 15) == ((int(f.digits.y) >> shift) & 15)) continue;
            float swell = sin(3.14159 * z);
            vec2 d = (p - vec2(SLOT[i] - 260.0 * (z - 0.5), FEET[i] - 150.0 + 60.0 * (0.5 - z))) / vec2(150.0 + 90.0 * z, 215.0);
            float cloud = exp(-dot(d, d) * dot(d, d) * 1.4);
            float n = fbm(vec2((p.x + z * 620.0) / 70.0, (p.y - p.x * 0.2) / 26.0));
            float thick = clamp(cloud * swell * (0.5 + 1.5 * n), 0.0, 1.0);
            changing = max(changing, thick);
            c = mix(c, mix(sand_colour(0.07, 0.4), sand_colour(0.3, 0.2), smoothstep(0.35, 0.8, n)), thick);
            c += cloud * swell * grains(p, z * 2.0, 9.0, 560.0) * glow_colour();
        }
    }

    // ---- sand creeping over the near ground, and off its crest
    float on = near * cover;
    float creep = on > 0.0 && p.y < 1500.0 ? grains(p, time, 15.0, 120.0) + grains(p + 311.0, time, 9.0, 74.0) : 0.0;
    if (creep > 0.0) creep *= smoothstep(0.45, 0.8, fbm(vec2((p.x + time * 130.0) / 240.0, p.y / 90.0)));
    c += creep * on * glow_colour() * 0.55 * smoothstep(1500.0, 1100.0, p.y);
    float lip = p.y - ridge_row(p.x) - 30.0 - 0.0016 * pow(max(p.x - 40.0, 0.0), 1.9);
    float blown = exp(-pow((lip + 14.0) / 22.0, 2.0)) * smoothstep(470.0, 120.0, p.x);
    if (blown > 0.02) blown *= clamp(fbm(vec2((p.x + time * 150.0) / 60.0, (p.y + p.x * 0.3) / 9.0)) * 2.4 - 1.0, 0.0, 1.0);
    c += blown * glow_colour() * 0.45;

    // ---- where Bloody stands: his own shadow along the sun
    if (f.pet.w > 0.5) {
        vec2 feet = vec2((f.counts.w - 0.5) * f.screen.x * f.own[0].y + 540.0, f.pet.x * f.screen.y * f.own[0].y - f.own[0].x);
        float tall = f.pet.y * f.screen.y * f.own[0].y;
        vec3 sun = f.own[2].xyz;
        // the shadow lies along the ground, away from the sun: across by -x, towards us (down) as the sun is behind
        vec2 along = normalize(vec2(-sun.x, 0.34 * sun.y));
        vec2 d = p - feet;
        float u = dot(d, along), w = dot(d, vec2(-along.y, along.x));
        float run = clamp(u / (tall * 1.9), 0.0, 1.0);
        float body = smoothstep(1.15, 0.6, abs(w) / (tall * 0.34 * sqrt(max(1.0 - pow(2.0 * run - 0.9, 2.0), 0.02))));
        c *= 1.0 - 0.62 * body * step(0.0, u) * (1.0 - run) - 0.55 * exp(-dot(d / vec2(0.3, 0.09) / tall, d / vec2(0.3, 0.09) / tall));
    }

    // ---- the words stand on black; behind a page the desert stands back
    c *= fade;
    c *= f.own[3].w;
    c += (hash(gl_FragCoord.xy) - 0.5) / 255.0 * step(0.004, max(c.r, max(c.g, c.b)));
    colour = vec4(max(c, 0.0), 1.0);
}
