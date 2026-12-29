#version 450
#extension GL_EXT_control_flow_attributes : require
#extension GL_GOOGLE_include_directive : require
#include "stage.glsl"
#include "jungle_atlas.glsl"

// Jungle: the rendered leaves (tools/jungle_scene.py, packed by jungle_pack.py) laid over each other as the still
// (jungle_still.py) lays them, each turning on its own stem, with the light, the water and the time. All places are art
// pixels, 1080 x 2340, y down; colours are display values.
// own[0]: how far the art is shifted down, art px per screen px, lean x, lean y. own[1]: seconds, spare, the minute's
// change 0..1, calm. own[2]: moon 0..1, dark look 0..1, rain 0..1, how much shows behind a page. own[3]: working agents.
layout(location = 0) out vec4 colour;

const float BOTTOM = 1600.0;
const float SLOT[4] = float[](140.0, 370.0, 715.0, 945.0);
const float BASE = 710.0;

#define MOON f.own[2].x
#define DARK f.own[2].y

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

vec4 texel(vec2 at) { return textureLod(baked, at / 2048.0, 0.0); }

vec3 screen_over(vec3 c, vec3 l) { return 1.0 - (1.0 - clamp(c, 0.0, 1.0)) * (1.0 - clamp(l, 0.0, 1.0)); }

// ---- the leaves

#include "jungle_drops.glsl"

// Each leaf's turn this frame, as cosine and sine (jungle_0.vert).
layout(location = 0) flat in vec4 v_turns[4];
layout(location = 4) flat in vec4 v_x[3];        // each drop's centre across, four each, far off when none
layout(location = 7) flat in vec4 v_drop[DROPS]; // centre down, radius, stretch down, how much shows

vec2 v_turn(int i) { return (i & 1) == 0 ? v_turns[i >> 1].xy : v_turns[i >> 1].zw; }

vec2 turn_about(vec2 p, vec2 pivot, vec2 a) {
    vec2 d = p - pivot;
    return pivot + vec2(d.x * a.x - d.y * a.y, d.x * a.y + d.y * a.x);
}

// With the time set low the art hangs lower: the top of the forest and the vine stretch up to the screen's edge, and
// the two top leaves stay hung from it.
float hung(float y) {
    float s = max(f.own[0].x, 0.0);
    return y < 300.0 ? (y + s) * 300.0 / (300.0 + s) : y;
}

vec2 hung(vec2 p) { return vec2(p.x, hung(p.y)); }

// Leaf i as it stands now, premultiplied; `p` in art pixels.

// Front-leaf exclusion boxes, inclusive, in art pixels (`p` before leaf()).
// Derivation: take each leaf's RECT after its edge reflections in leaf() --
// a left/top edge folds to [-size, +size], a right edge (x + w > 1079) folds
// to [x, x + 2w] -- widen by 32 px on every side, then undo leaf()'s shifts:
// leaves 2 and 3 drop by 300 px on lower y (max shift), and leaf 0 hangs, so
// its lower y is 2*(-973-32)-300 = -2310 (inverting hung() at max shift).
// 32 px covers lean + turn rotation (worst case <= 14.0 px on leaf 3) and
// float rounding, leaving >= 18 px spare. Recalculate if RECT, PIVOT, LEAN,
// SWING, fold thresholds, leaf order/count or the 300 px shift/hang change.
const vec2 FRONT_LO[7] = vec2[](
    vec2( 384.0, -2310.0),
    vec2( 526.0,   708.0),
    vec2(-454.0,  -794.0),
    vec2( 753.0,  -724.0),
    vec2( 256.0,   954.0),
    vec2(-488.0,   767.0),
    vec2(-524.0,   651.0)
);
const vec2 FRONT_HI[7] = vec2[](
    vec2( 712.0,  1005.0),
    vec2( 894.0,  1235.0),
    vec2( 454.0,   494.0),
    vec2(1407.0,   424.0),
    vec2(1904.0,  1579.0),
    vec2( 488.0,  1355.0),
    vec2( 524.0,  1193.0)
);

vec4 leaf(int i, vec2 p) {
    if (i == 0) p.y = hung(p.y);
    else if (i == 2 || i == 3) p.y += max(f.own[0].x, 0.0);
    p -= vec2(LEAN[i], 0.4 * LEAN[i]) * f.own[0].zw;
    vec2 q = turn_about(p, PIVOT[i], v_turn(i) * vec2(1.0, -1.0)) - RECT[i].xy;
    // a leaf cut by the screen's edge carries on beyond it as its own reflection, so no cut shows when it moves
    if (RECT[i].x < 1.0) q.x = abs(q.x);
    if (RECT[i].y < 1.0) q.y = abs(q.y);
    if (RECT[i].x + RECT[i].z > 1079.0) q.x = min(q.x, 2.0 * RECT[i].z - q.x);
    if (any(lessThan(q, vec2(0.0))) || any(greaterThan(q, RECT[i].zw))) return vec4(0.0);
    q = clamp(q, vec2(0.5), RECT[i].zw - 0.5);
    return texel(FROM[i] + q);
}

// ---- the time

int figure(float told, int slot) { return (int(told) >> (12 - 4 * slot)) & 15; }

// `thin` takes the figure in from its edges, `soft` smears them, both in atlas texels.
float ink_of(int n, int slot, vec2 p, float thin, float soft) {
    if (n > 9) return 0.0;
    vec2 at = (p - vec2(SLOT[slot], BASE)) / (CELL * PER_TEXEL) + vec2(0.5, BASELINE / CELL.y);
    float d = (digit_distance(n, at) - thin) * PER_TEXEL / f.own[0].y;
    return clamp(d / (1.0 + soft * PER_TEXEL / f.own[0].y) + 0.5, 0.0, 1.0);
}

// Drops running down the glass in front of a figure: round heads with a thinning tail, in lanes of uneven speed. `t` is
// how far through the minute's change.
float running(vec2 p, float t) {
    float wet = 0.0;
    for (int k = 0; k < 2; k++) {
        float wide = k == 0 ? 46.0 : 31.0;
        float lane = floor(p.x / wide + 0.5 * float(k));
        float h = hash(vec2(lane, 3.0 + float(k)));
        float x = (lane + 0.5 - 0.5 * float(k) + (hash(vec2(lane, 9.0)) - 0.5) * 0.4) * wide;
        float y = 300.0 + 560.0 * clamp((t - 0.3 * h) / 0.62, 0.0, 1.0) + 30.0 * h;
        float r = wide * (0.2 + 0.16 * hash(vec2(lane, 17.0)));
        float dx = p.x - x - 2.5 * sin(p.y / 29.0 + 6.0 * h), up = y - p.y;
        float head = 1.0 - smoothstep(r * 0.45, r, length(vec2(dx, p.y - y) / vec2(1.0, 1.25)));
        float tail = up > 0.0 ? (1.0 - smoothstep(r * 0.15, r * 0.62, abs(dx))) * (1.0 - smoothstep(20.0, 230.0, up)) : 0.0;
        wet = max(wet, max(head, tail));
    }
    return wet;
}

// The figure in a slot. When the minute turns, drops run down the glass: where they have passed the old figure is
// washed thin and slides after them, and the new one gathers in their wake.
float written(int slot, vec2 p) {
    int now = figure(f.digits.x, slot), before = figure(f.digits.y, slot);
    float t = f.own[1].z;
    if (now == before || t >= 1.0) return ink_of(now, slot, p, 0.0, 0.0);
    float run = noise2(vec2(p.x / 42.0, 3.0 + float(slot)));
    float wet = running(p, t);
    float gone = smoothstep(0.08 + 0.24 * run, 0.55 + 0.24 * run, t);
    float come = smoothstep(0.34 + 0.2 * run, 0.74 + 0.2 * run, t);
    float was = ink_of(before, slot, p - vec2(5.0 * wet * gone, gone * gone * (30.0 + 90.0 * run) + 22.0 * wet * gone),
        gone * 6.0, gone * 5.0) * (1.0 - smoothstep(0.35, 0.95, gone));
    float left = 1.0 - come;
    float is = ink_of(now, slot, p + vec2(5.0 * wet * left, 22.0 * wet * left), left * 5.0, left * 5.0)
        * smoothstep(0.0, 0.7, come);
    // the drops themselves catch the figures' light as they pass over them
    float near = max(ink_of(before, slot, p, -9.0, 9.0) * (1.0 - come), ink_of(now, slot, p, -9.0, 9.0) * gone);
    return max(max(was, is), 0.55 * wet * near * sin(3.14159265 * t));
}

float time_ink(vec2 p) {
    if (f.clock.z <= 0.0 || p.y < 250.0 || p.y > 900.0) return 0.0;
    float ink = 0.0;
    [[dont_unroll]] for (int i = 0; i < 4; i++)
        if (abs(p.x - SLOT[i]) < 135.0) ink = max(ink, written(i, p));
    for (int i = 0; i < 2; i++)
        ink = max(ink, clamp((27.0 - length(p - vec2(540.0, i == 0 ? 526.0 : 660.0))) / f.own[0].y + 0.5, 0.0, 1.0));
    return ink;
}

// ---- water, light and fireflies

// Water seen against the dark: a dim bead with a bright rim at its foot and one sharp glint.
vec3 drop(vec3 c, vec2 d, float r) {
    float l = length(d);
    if (l > r + 1.5) return c;
    float body = clamp(r - l + 0.5, 0.0, 1.0);
    float foot = smoothstep(0.35, 1.0, d.y / r + 0.35 * l / r) * body;
    float glint = 1.0 - smoothstep(0.05 * r, 0.42 * r, length(d - vec2(-0.3, -0.32) * r));
    vec3 light = mix(vec3(0.80, 0.86, 0.68), vec3(0.62, 0.74, 0.95), MOON);
    c = mix(c, c * 0.72 + 0.035, body);
    return c + light * (foot * 0.42 + glint * 0.8);
}

// Where each drop is this frame, how big and how drawn out, and how much of it shows, is worked out in jungle_0.vert.
vec3 falling(vec3 c, vec2 p) {
    // no drop is wider than this: most columns of pixels have none at all
    const vec4 WIDEST = vec4(8.0);
    if (!any(lessThan(abs(p.x - v_x[0]), WIDEST)) && !any(lessThan(abs(p.x - v_x[1]), WIDEST))
        && !any(lessThan(abs(p.x - v_x[2]), WIDEST))) return c;
    for (int k = 0; k < DROPS; k++) {
        vec4 at = v_drop[k];
        float x = v_x[k >> 2][k & 3];
        // as before: nothing above the unshifted tip's reach, even where the art hangs lower
        if (abs(p.x - x) > at.y + 1.5 || p.y < TIP[k].y - 40.0) continue;
        c = mix(c, drop(c, (p - vec2(x, at.x)) / vec2(1.0, at.z), at.y), at.w);
    }
    return c;
}

// Rain: short streaks falling in uneven lanes, two depths of them.
vec3 rain(vec2 p) {
    float much = smoothstep(0.05, 0.5, RAIN);
    if (much <= 0.0 || p.y > 1450.0) return vec3(0.0);
    float lit_ = 0.0;
    for (int k = 0; k < 2; k++) {
        float wide = k == 0 ? 47.0 : 29.0;
        float lane = floor(p.x / wide);
        float h = hash(vec2(lane, 41.0 + float(k)));
        float x = (lane + 0.2 + 0.6 * hash(vec2(lane, 43.0 + float(k)))) * wide;
        float run = TIME * (1050.0 - 300.0 * float(k) + 340.0 * h) + h * 5000.0;
        float turn = floor((p.y - run) / (520.0 + 260.0 * h));
        float u = mod(p.y - run, 520.0 + 260.0 * h) / (60.0 + 50.0 * h - 20.0 * float(k));
        if (u > 1.0 || hash(vec2(lane, turn)) < 0.15) continue;
        float thick = k == 0 ? 2.2 : 1.5;
        lit_ += (1.0 - smoothstep(0.3, thick, abs(p.x - x))) * u * u * (k == 0 ? 0.5 : 0.3);
    }
    return mix(vec3(0.72, 0.80, 0.70), vec3(0.55, 0.66, 0.90), MOON) * lit_ * much * (1.0 - smoothstep(1050.0, 1450.0, p.y));
}

// Two or three, far back behind the leaves, only while agents work: each in its own part of the forest, with its own
// size and breathing, so that no two ever read as a pair of eyes.
vec3 fireflies(vec2 p) {
    int n = int(f.own[3].x + 0.5);
    if (n == 0) return vec3(0.0);
    const vec2 HOME[3] = vec2[](vec2(874.0, 402.0), vec2(862.0, 778.0), vec2(622.0, 1105.0));
    const float SIZE[3] = float[](7.5, 6.0, 5.0);
    vec3 glow = vec3(0.0);
    for (int i = 0; i < max(n, 2); i++) {
        float s = float(i);
        vec2 at = HOME[i] + vec2(40.0 * sin(TIME * (0.11 + 0.03 * s) + 4.0 * s) + 12.0 * sin(TIME * 0.37 + s),
            30.0 * sin(TIME * (0.17 - 0.02 * s) + 2.0 * s));
        float d = length(p - at);
        if (d > 60.0) continue;
        float breath = 0.45 + 0.55 * smoothstep(-0.2, 0.9, sin(TIME * (0.9 + 0.23 * s) + 2.1 * s));
        glow += vec3(0.72, 0.86, 0.30) * breath * ((1.0 - smoothstep(SIZE[i] * 0.3, SIZE[i], d)) * 0.95 + exp(-d * d / 700.0) * 0.32);
    }
    return glow;
}

void main() {
    vec2 p = vec2((gl_FragCoord.x - 0.5 * f.screen.x) * f.own[0].y + 540.0, gl_FragCoord.y * f.own[0].y - f.own[0].x);
    float day = 1.0 - DARK;
    // the light look stands on deep leaf green, never black and never white
    vec3 ground = mix(vec3(0.0), vec3(7.0, 17.0, 10.0) / 255.0, day);
    if (p.y > BOTTOM) { colour = vec4(ground * f.own[2].w, 1.0); return; }
    vec2 lean = f.own[0].zw;

    // ---- the far forest, the shaft and the mist in it
    vec2 far_at = clamp(abs(hung(p) - lean * vec2(3.0, 2.0)), vec2(1.0), vec2(1078.0, 1698.0));
    vec3 c = texel(far_at * 0.5).rgb;
    float shaft = texel(clamp(abs(hung(p) - lean * vec2(5.0, 2.0)), vec2(1.0), vec2(1078.0, 1698.0)) * 0.5).a;
    shaft *= (1.0 - 0.82 * RAIN) * mix(1.0, 0.55, MOON) * mix(1.0, 1.35, day);
    float mist = 0.6 * noise2((p + vec2(TIME * 7.0, -TIME * 2.5)) * vec2(1.0, 2.2) / 190.0)
        + 0.4 * noise2((p + vec2(-TIME * 4.0, -TIME * 5.0)) * vec2(1.0, 2.0) / 70.0);
    vec3 beam = shaft * mix(vec3(0.92, 0.93, 0.74), vec3(0.60, 0.74, 1.0), MOON);
    c = screen_over(c, beam * 0.62);
    c += (1.0 - smoothstep(1000.0, 1500.0, p.y)) * smoothstep(500.0, 1100.0, p.y) * mist * (0.018 + 0.02 * RAIN) * vec3(0.6, 0.85, 0.6);

    // ---- the leaves behind the time, the time, the leaves before it
    vec2 mid_at = hung(p) - lean * vec2(-3.0, -1.5);
    mid_at.x += 2.0 * sin(TIME * 0.5 + p.y / 320.0) * (1.0 - f.own[1].w);
    vec4 mid = texel(clamp(abs(mid_at), vec2(1.0), vec2(1078.0, 1698.0)) * 0.5 + vec2(540.0, 0.0));
    c = mid.rgb + c * (1.0 - mid.a);
    c *= 1.0 - 0.22 * RAIN;
    c = screen_over(c, beam * (0.16 + 0.22 * mist));
    c += fireflies(p - lean * vec2(4.0, 2.0));

    float ink = time_ink(p);
    if (ink > 0.0) {
        float shade = 0.0;
        vec2 from = p - vec2(14.0, 24.0);
        for (int k = 0; k < 4; k++) {
            vec2 off = 11.0 * vec2((k & 1) == 0 ? -1.0 : 1.0, (k & 2) == 0 ? -1.0 : 1.0);
            shade += leaf(0, from + off).a + leaf(1, from + off).a + leaf(6, from + off).a;
        }
        vec3 tone = mix(vec3(0.88, 0.82, 0.64), vec3(0.76, 0.80, 0.84), MOON) * (1.0 - 0.24 * smoothstep(430.0, 730.0, p.y))
            * (0.90 + 0.16 * noise2(p / 230.0 + 6.0) + 0.05 * noise2(p / 37.0 + 8.0)) * (1.0 - 0.42 * min(0.25 * shade, 1.0));
        c = mix(c, clamp(screen_over(tone, beam * 0.3), 0.0, 1.0), ink);
    }

    vec4 front = vec4(0.0); // nearest first, so what is hidden is not read
    for (int i = LAYERS - 1; i >= 0 && front.a < 0.995; i--)
        if (all(lessThanEqual(FRONT_LO[i], p)) && all(lessThanEqual(p, FRONT_HI[i])))
            front += leaf(i, p) * (1.0 - front.a) * (i == 0 ? 1.0 - ink : 1.0); // the vine passes behind the time
    // the figures keep their own light under the moon's and the sun's grade below
    float lit = ink * (1.0 - front.a);
    c = front.rgb + c * (1.0 - front.a);
    c = screen_over(c, beam * (0.05 + 0.08 * mist));
    c = mix(falling(c, p) + rain(p), c, lit);

    // ---- the hour
    float grey = dot(c, vec3(0.27, 0.62, 0.11));
    if (MOON > 0.0) c = mix(c, mix(c, grey * vec3(0.66, 0.86, 1.16), 0.72 - 0.45 * lit) * mix(0.66, 0.92, lit), MOON);
    // by day more sun gets in: the shadows lift to green and the leaves warm, the highlights hold
    if (day > 0.0) c = mix(c, min(pow(c, vec3(0.80)) * vec3(1.03, 1.05, 0.94), vec3(0.90)), day);
    // the screen's own black
    c = clamp((c - 0.037 * DARK) / (1.0 - 0.037 * DARK), 0.0, 1.0);
    c = max(c, ground * smoothstep(1150.0, 1550.0, p.y));
    c *= f.own[2].w;
    float grain = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
    if (max(c.r, max(c.g, c.b)) > 0.0) c += (grain - 0.5) / 255.0;
    colour = vec4(c, 1.0);
}
