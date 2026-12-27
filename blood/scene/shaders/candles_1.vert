#version 450
#extension GL_GOOGLE_include_directive : require
#include "candles.glsl"

// One quad a flame: the places of the time now and before, the colon's 4, 5 agents and the ask. Before them all of
// them again as what the iron mirrors of them.
layout(location = 0) out vec2 place;              // art px from the wick, y up, at the flame's scale
layout(location = 1) flat out vec4 flame;         // how much burns, its seed, smoke's age (< 0 none), kind
layout(location = 2) flat out vec2 tip;           // how far the tip leans, how tall
layout(location = 3) flat out float girth;        // how stout

// the four places twice (the figure now, then the one before), the colon, the cups
const int FIGURES = 8 * MOST;
const int FLAMES = FIGURES + 10;

void main() {
    // what the iron mirrors comes first, so that the flames cover it
    bool mirror = gl_InstanceIndex < FLAMES;
    int id = gl_InstanceIndex % FLAMES;
    float since = f.own[1].w, t = seconds();
    float level = 0.0, smoke = -1.0, kind = 0.0;
    vec3 wick = vec3(0.0);
    int group_place = 0, group = 0;
    bool open_below = true;
    if (id < FIGURES) {
        // the old figure's flames first: the new ones are drawn over their smoke
        bool old = id < 4 * MOST;
        int p = (id / MOST) % 4, i = id % MOST;
        int now = int(f.own[2][p]), before = int(f.own[3][p]);
        int d = old ? before : now;
        if (d < 10 && !(old && now == before) && FIRST[d] + i < FIRST[d + 1]) {
            vec4 w = WICKS[FIRST[d] + i];
            float depth = LENS.z + (w.y - w.z) * LENS.y;
            float s = LENS.z / depth;
            wick = vec3(540.0 + (PLACE_X[p] + w.x - 540.0) * s, LENS.x - (w.y + w.z) * LENS.y * s, s);
            int bits = int(w.w);
            group = bits & 3;
            open_below = bits >= 4;
            group_place = p;
            float late = hash1(float(p * 997 + d * 61 + i) * 3.7);
            if (old) {
                float out_at = 0.03 + 0.30 * late;
                level = 1.0 - smoothstep(out_at, out_at + 0.12, since);
                float age = since - out_at - 0.08;
                // one wisp for every fifth candle, and they are soon gone
                if (i % 5 == 2 && age > 0.0 && since < 2.4) smoke = age;
            } else if (now == before) level = 1.0;
            else {
                float lit = since - 0.58 - 0.36 * late;
                level = lit < 0.0 ? 0.0 : smoothstep(0.0, 0.22, lit) * (1.0 + 0.25 * sin(clamp(lit / 0.22, 0.0, 1.0) * 3.14159));
            }
        }
    } else if (id < FIGURES + 4) {
        wick = COLON_WICK[colon_step() * 4 + id - FIGURES];
        bool any_time = f.own[2].x < 10.0 || f.own[2].y < 10.0 || f.own[2].z < 10.0 || f.own[2].w < 10.0;
        level = any_time ? 1.0 : 0.0;
        group_place = 4;
        group = (id - FIGURES) % 3;
        open_below = (id - FIGURES) >= 2;
    } else {
        int k = id - FIGURES - 4;
        wick = CUP_WICK[k];
        level = k == 5 ? f.own[4].y : (k < int(f.own[4].x + 0.5) ? 1.0 : 0.0);
        kind = k == 5 ? 3.0 : 2.0;
        group_place = 6 + k;
    }
    if (f.own[0].w > 0.5) smoke = -1.0;
    float seed = fract(wick.x * 0.0731 + wick.y * 0.0419) * 97.0 + 1.0;
    float draught = f.air.y;
    float burn = flicker(group_place, group);
    // each flame its own height, width and lean
    float tall = 46.0 * (0.68 + 0.66 * hash1(seed)) * (kind > 1.5 ? 0.8 : 1.0);
    float wide = 0.76 + 0.48 * hash1(seed + 5.0);
    float lean = f.own[1].x * 0.35 + 0.34 * (hash1(seed + 11.0) - 0.5);
    if (f.own[0].w < 0.5) {
        tall *= (0.93 + 0.14 * wander(t * 3.3 + seed)) * mix(1.0, burn, 0.8);
        lean += 0.10 * (wander(t * 1.6 + seed) - 0.5) + 0.05 * (wander(t * 6.0 + seed) - 0.5)
            + draught * (0.22 + 0.5 * (wander(t * 2.4 + wick.x * 0.004) - 0.5))
            + f.air.z * 0.16 * sin(f.air.w * 3.0 + wick.x * 0.011 + wick.y * 0.02);
    }
    tip = vec2(lean, tall * sqrt(clamp(level, 0.0, 1.3)));
    flame = vec4(level * burn, seed, smoke, kind);
    girth = wide;
    const vec2 CORNERS[6] = vec2[](vec2(-1, 0), vec2(1, 0), vec2(-1, 1), vec2(-1, 1), vec2(1, 0), vec2(1, 1));
    vec2 k = CORNERS[gl_VertexIndex];
    bool smoking = smoke >= 0.0;
    vec2 reach = smoking ? vec2(56.0, 210.0) : vec2(28.0, 84.0);
    vec2 local = vec2(k.x * reach.x, mix(-22.0, reach.y, k.y));
    if (level <= 0.001 && !smoking) local = vec2(0.0);
    vec2 art = wick.xy + vec2(local.x, -local.y) * wick.z;
    if (mirror) {
        flame.w += 10.0;
        local = vec2(k.x * 18.0, mix(-36.0, 36.0, k.y));
        if (level <= 0.001 || !open_below) local = vec2(0.0);
        // under the candle's foot, in the wet on the iron
        float high = id >= FIGURES + 4 ? 50.0 : 40.0;
        art = wick.xy + vec2(local.x, 2.0 * high - local.y) * wick.z;
    }
    place = local;
    vec2 screen = (art + f.own[1].xy * vec2(3.2, 2.2)) / f.own[0].z + f.own[0].xy;
    vec2 ndc = screen / f.screen.xy * 2.0 - 1.0;
    gl_Position = vec4(ndc.x, -ndc.y, 0.0, 1.0);
}
