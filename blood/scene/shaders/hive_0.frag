#version 450
#extension GL_GOOGLE_include_directive : require
#include "hive.glsl"

// The comb as it was baked, with what changes on it: the battery's cells, the ask's red one, rain's beads, and the
// shadow under Bloody.
layout(location = 0) out vec4 colour;

vec3 over(vec3 under, vec4 top, float share) { return top.rgb * share + under * (1.0 - top.a * share); }

void main() {
    vec2 p = (gl_FragCoord.xy - f.own[0].xy) * f.own[0].z;
    float day = day_share();
    // by day a last light behind the comb, deep, gone before the words
    vec3 c = day * vec3(0.085, 0.066, 0.125) * (1.0 - smoothstep(100.0, 1150.0, p.y));
    float solid = 0.0;
    if (p.x > 0.0 && p.x < BG_SIZE.x && p.y > 0.0 && p.y < BG_SIZE.y) {
        vec4 comb = art(p);
        solid = comb.a;
        c = dusk(comb.rgb, comb.a, p) + c * (1.0 - comb.a);
        // the battery fills the comb's outer cells, one after another
        float full = f.own[5].z * 12.0;
        for (int i = 0; i < 12; i++) {
            vec2 q = p - BATTERY_ON[i];
            if (any(lessThan(q, vec2(0.5))) || any(greaterThan(q, vec2(119.5)))) continue;
            float share = clamp(full - float(i), 0.0, 1.0);
            vec4 store = art(BATTERY_AT + vec2(120.0 * float(i), 0.0) + q);
            c = over(c, vec4(store.rgb * vec3(0.55, 0.42, 0.40), store.a), share);
        }
        vec2 q = p - ASK_ON;
        if (f.own[5].y > 0.0 && all(greaterThan(q, vec2(0.5))) && all(lessThan(q, vec2(119.5))))
            c = over(c, art(ASK_AT + q), f.own[5].y);
        // its red spills over the wax round it, so an ask is seen from across the room
        float near = length(p - ASK_ON - 60.0);
        c += vec3(0.55, 0.0, 0.0) * f.own[5].y * solid * exp(-near * near / 4200.0);
    }
    // ---- rain: beads that stand on the wax, a dark foot and a small light each
    float rain = f.own[6].z;
    if (rain > 0.0 && solid > 0.5) {
        vec2 cell = floor(p / 46.0);
        if (hash(cell) < 0.42 * rain) {
            vec2 d = p - (cell + 0.25 + 0.5 * vec2(hash(cell + 3.0), hash(cell + 7.0))) * 46.0;
            float r = 4.0 + 5.5 * hash(cell + 11.0);
            float body = 1.0 - smoothstep(r - 1.0, r + 0.5, length(d));
            c = mix(c, c * 0.65 + vec3(0.035, 0.040, 0.050) * clamp(d.y / r + 0.5, 0.0, 1.0), body);
            c += vec3(0.85, 0.90, 0.95) * (1.0 - smoothstep(1.0, 2.6, length(d + vec2(0.35, 0.42) * r)));
        }
    }
    // ---- where Bloody stands: the soft dark under the feet
    if (f.pet.w > 0.5) {
        vec2 feet = (vec2(f.counts.w * f.screen.x, f.pet.x * f.screen.y) - f.own[0].xy) * f.own[0].z;
        float tall = f.pet.y * f.screen.y * f.own[0].z;
        vec2 d = (p - feet - vec2(0.06 * tall, 1.0)) / (tall * vec2(0.40, 0.11));
        c *= 1.0 - 0.70 * exp(-dot(d, d)) * solid;
    }
    c = breathe(c) * shows(p);
    c += (hash(gl_FragCoord.xy) - 0.5) / 255.0 * step(0.006, max(c.r, max(c.g, c.b)));
    colour = vec4(clamp(c, 0.0, 1.0), 1.0);
}
