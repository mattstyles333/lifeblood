#version 450
#extension GL_GOOGLE_include_directive : require
#include "candles.glsl"

// One quad a flame: the places of the time, the colon's 4, the battery's, 5 agents and the ask. Then all of them again
// as what the iron mirrors of them.
layout(location = 0) out vec2 place;              // art px from the wick, y up, at the flame's scale
layout(location = 1) flat out vec4 flame;         // how much burns, its seed, smoke's age (< 0 none), kind
layout(location = 2) flat out vec2 tip;           // how far the tip leans, how tall

const int FLAMES = TIMES + 11;

void main() {
    int id = gl_InstanceIndex % FLAMES;
    bool mirror = gl_InstanceIndex >= FLAMES;
    float since = f.own[1].w, t = seconds();
    float level = 0.0, smoke = -1.0, kind = 0.0;
    vec3 wick = vec3(0.0);
    int group_place = 0, group = 0;
    if (id < TIMES) {
        int p = id / PER, i = id % PER;
        int now = int(f.own[2][p]), before = int(f.own[3][p]);
        bool is = now < 10 && (GLYPH[now][i / 32] & (1u << uint(i % 32))) != 0u;
        bool was = before < 10 && (GLYPH[before][i / 32] & (1u << uint(i % 32))) != 0u;
        wick = WICKS[id];
        group_place = p;
        group = ((i / COLS) * 2 + i % COLS) % 3;
        float late = hash1(float(id) * 3.7);
        if (is && (was || now == before)) level = 1.0;
        else if (is) {
            float lit = since - 0.34 - 0.38 * late;
            level = lit < 0.0 ? 0.0 : smoothstep(0.0, 0.3, lit) * (1.0 + 0.25 * sin(clamp(lit / 0.3, 0.0, 1.0) * 3.14159));
        } else if (was && now != before) {
            float out_at = 0.04 + 0.34 * late;
            level = 1.0 - smoothstep(out_at, out_at + 0.14, since);
            float age = since - out_at - 0.08;
            if (age > 0.0 && since < 2.4) smoke = age;
        }
    } else if (id < TIMES + 4) {
        wick = WICKS[id];
        bool any_time = f.own[2].x < 10.0 || f.own[2].y < 10.0 || f.own[2].z < 10.0 || f.own[2].w < 10.0;
        level = any_time ? 1.0 : 0.0;
        group_place = 4;
        group = (id - TIMES) % 3;
    } else if (id == TIMES + 4) {
        wick = mix(BATT_WICK[0], BATT_WICK[1], clamp(f.own[4].z, 0.0, 1.0));
        level = 1.0;
        group_place = 5;
        kind = 1.0;
    } else {
        int k = id - TIMES - 5;
        wick = CUP_WICK[k];
        level = k == 5 ? f.own[4].y : (k < int(f.own[4].x + 0.5) ? 1.0 : 0.0);
        kind = k == 5 ? 3.0 : 2.0;
        group_place = 6 + k;
    }
    if (f.own[0].w > 0.5) smoke = -1.0;
    float seed = float(id) * 13.1 + 1.0;
    float draught = f.air.y;
    float burn = flicker(group_place, group);
    float tall = 30.0 * (0.86 + 0.3 * hash1(seed)) * (kind == 1.0 ? 1.35 : kind > 1.5 ? 1.2 : 1.0);
    float lean = f.own[1].x * 0.35;
    if (f.own[0].w < 0.5) {
        tall *= (0.93 + 0.14 * wander(t * 3.3 + seed)) * mix(1.0, burn, 0.8);
        lean += 0.10 * (wander(t * 1.6 + seed) - 0.5) + 0.05 * (wander(t * 6.0 + seed) - 0.5)
            + draught * (0.22 + 0.5 * (wander(t * 2.4 + wick.x * 0.004) - 0.5))
            + f.air.z * 0.16 * sin(f.air.w * 3.0 + wick.x * 0.011 + wick.y * 0.02);
    }
    tip = vec2(lean, tall * sqrt(clamp(level, 0.0, 1.3)));
    flame = vec4(level * burn, seed, smoke, kind);
    const vec2 CORNERS[6] = vec2[](vec2(-1, 0), vec2(1, 0), vec2(-1, 1), vec2(-1, 1), vec2(1, 0), vec2(1, 1));
    vec2 k = CORNERS[gl_VertexIndex];
    bool smoking = smoke >= 0.0;
    vec2 reach = smoking ? vec2(46.0, 180.0) : vec2(40.0, 86.0);
    vec2 local = vec2(k.x * reach.x, mix(-26.0, reach.y, k.y));
    if (level <= 0.001 && !smoking) local = vec2(0.0);
    if (mirror) {
        flame.w += 10.0;
        local = vec2(k.x * 20.0, mix(-40.0, 40.0, k.y));
        if (level <= 0.001) local = vec2(0.0);
    }
    place = local;
    vec2 art = wick.xy + lean * 0.0 + vec2(local.x, -local.y) * wick.z;
    if (mirror) {
        // under the candle's foot, in the wet on the iron
        float high = id < TIMES ? 48.0 : 50.0;
        art = wick.xy + vec2(local.x, 2.0 * high - local.y) * wick.z;
    }
    vec2 screen = (art + f.own[1].xy * vec2(3.2, 2.2)) / f.own[0].z + f.own[0].xy;
    vec2 ndc = screen / f.screen.xy * 2.0 - 1.0;
    gl_Position = vec4(ndc.x, -ndc.y, 0.0, 1.0);
}
