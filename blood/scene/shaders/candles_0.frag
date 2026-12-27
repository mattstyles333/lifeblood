#version 450
#extension GL_GOOGLE_include_directive : require
#include "candles.glsl"

// Candles: the time in wax candles on an iron tray. Each figure of each place is path traced offline with the light of
// three groups of its flames kept apart (tools/candles_scene.py); here they are weighed as the flames flicker, laid on
// the baked tray and coloured. The flames are drawn over this (candles_1). Places are art px of a 1080 x 2340 window.
layout(location = 0) out vec4 colour;

// What holds for the whole frame: worked out once (candles_0.vert).
layout(location = 0) flat in vec3 v_weigh[5]; // the four places' and the colon's
layout(location = 5) flat in vec4 v_cup;      // cups 0..3
layout(location = 6) flat in vec4 v_rest;     // cups 4 and 5, the old and the new figure's share
layout(location = 7) flat in vec4 v_wave[2];  // the far candles 0..7
layout(location = 9) flat in vec2 v_last;     // the far candle 8, the tray's light

// wax and iron, gathered apart
vec3 wax_light = vec3(0.0), iron_light = vec3(0.0);
float wax_cover = 0.0;

void cell(vec2 texel, vec3 weigh, float there) {
    vec4 s = textureLod(baked, texel / ART_SIZE, 0.0);
    float light = dot(s.rgb * s.rgb, weigh) * LIGHT_MOST * there;
    float wax = s.a;
    wax_light += vec3(light * wax);
    iron_light += vec3(light * (1.0 - wax));
    wax_cover += wax * there;
}

void digit(int place, int d, vec2 q, float there) {
    if (d > 9 || there <= 0.0) return;
    int k = place * 10 + d;
    vec2 from = vec2(float(k % CELL_COLS), float(k / CELL_COLS)) * CELL_SIZE;
    cell(from + q, v_weigh[place], there);
}

vec3 cup(int slot, vec2 q) {
    vec2 from = vec2(2160.0 + float(slot % 2) * SMALL_SIZE.x, BG_TOP + float(slot / 2) * SMALL_SIZE.y);
    vec3 s = textureLod(baked, (from + q) / ART_SIZE, 0.0).rgb;
    return s * s * CUP_MOST;
}

bool inside(vec2 q, vec2 size) { return all(greaterThan(q, vec2(0.5))) && all(lessThan(q, size - 0.5)); }

void main() {
    float each = f.own[0].z;
    vec2 p = (gl_FragCoord.xy - f.own[0].xy) * each;
    float day = 1.0 - clamp(f.who.w, 0.0, 1.0);
    vec2 lean = f.own[1].xy;
    // by day the room round the tray's picture is the picture's own blue, so that it fills the window
    vec3 blue = textureLod(baked, (vec2(1080.0, BG_TOP) + vec2(4.0, 4.0)) / ART_SIZE, 0.0).rgb;
    vec3 sky = blue * blue * BG_MOST;
    vec3 c;

    // ---- the tray
    vec2 at = p - lean * vec2(2.0, 1.4);
    float lit = v_last.y;
    vec3 ground = sky * lit * day;
    c = ground;
    // What is below the foot of the clock's box fades away under the words, and the sides of a tray narrower than the
    // window fade over an eighth of its width.
    float foot = ((f.clock.z > 0.0 ? f.clock.y + f.clock.w : 0.6) * f.screen.y - f.own[0].y) * each;
    float narrow = clamp((1.0 - f.screen.x * each / 1080.0) * 60.0, 0.0, 1.0);
    float side = mix(1.0, smoothstep(0.0, 0.13 * f.screen.x * each, min(p.x, 1080.0 - p.x)), narrow);
    if (day > 0.0) at.y = max(at.y, 1.0); // the dusk goes on above the tray's picture
    if (inside(at, vec2(1080.0, BG_H))) {
        vec3 night = textureLod(baked, (vec2(0.0, BG_TOP) + at) / ART_SIZE, 0.0).rgb;
        vec3 dusk = textureLod(baked, (vec2(1080.0, BG_TOP) + at) / ART_SIZE, 0.0).rgb;
        vec3 room = mix(night * night, dusk * dusk, day) * BG_MOST * lit;
        float low = min(1195.0, foot - 40.0);
        float there = (1.0 - smoothstep(low, min(BG_H - 4.0, foot + 100.0), at.y)) * side;
        c = mix(ground, room, there);
        // the floor inside and between the figures stays dark
        float nearest = 1e9;
        for (int i = 0; i < 4; i++) {
            vec2 d = (at - vec2(PLACE_X[i], LENS.x)) / vec2(105.0, 215.0);
            nearest = min(nearest, dot(d * d, d * d));
        }
        float counter = exp(-nearest);
        c *= 1.0 - 0.6 * counter;
    }

    // ---- far off, other people's candles, out of focus
    if (p.y < 320.0 && p.x < 340.0) {
        const vec4 FAR[9] = vec4[](vec4(80, 160, 17, 0.6), vec4(68, 196, 15, 0.8), vec4(160, 122, 19, 0.9),
            vec4(184, 222, 14, 0.7), vec4(72, 234, 13, 0.5), vec4(30, 224, 12, 0.35), vec4(166, 150, 11, 0.3),
            vec4(204, 250, 9, 0.25), vec4(118, 256, 8, 0.2));
        for (int i = 0; i < 9; i++) {
            vec2 q = p - FAR[i].xy + lean * 9.0;
            float r = length(q) / FAR[i].z;
            float disc = 1.0 - smoothstep(0.55, 1.25, r);
            float wave = i < 8 ? v_wave[i / 4][i % 4] : v_last.x;
            c += vec3(1.0, 0.45, 0.11) * (0.20 * disc + 0.018 * exp(-r * r * 0.25)) * FAR[i].w * wave;
        }
    }

    // ---- the candles of the time
    vec2 turn = p - lean * vec2(3.2, 2.2);
    vec2 share = v_rest.zw;
    float cell_y = turn.y - CELL_TOP;
    if (cell_y > 0.5 && cell_y < CELL_SIZE.y - 0.5) {
                for (int i = 0; i < 4; i++) {
            int now = int(f.own[2][i]), before = int(f.own[3][i]);
            vec2 q = vec2(turn.x - CELL_LEFT[i], cell_y);
            if (q.x <= 0.5 || q.x >= CELL_SIZE.x - 0.5) continue;
            if (now == before) digit(i, now, q, 1.0);
            else {
                digit(i, before, q, share.x);
                digit(i, now, q, share.y);
            }
        }
    }
    // the colon, burnt down as far as the battery is empty
    bool timed = f.own[2].x < 10.0 || f.own[2].y < 10.0 || f.own[2].z < 10.0 || f.own[2].w < 10.0;
    vec2 cq = turn - COLON_AT;
    if (timed && inside(cq, SMALL_SIZE)) {
        int slot = 6 + colon_step();
        cell(vec2(2160.0 + float(slot % 2) * SMALL_SIZE.x, BG_TOP + float(slot / 2) * SMALL_SIZE.y) + cq,
            v_weigh[4], 1.0);
    }

    // wax glows from inside: deep honey where the light is thin, pale where it is strong
    float cover = clamp(wax_cover, 0.0, 1.0);
    float w = wax_light.x / max(cover, 0.02);
    vec3 wax = mix(vec3(1.0, 0.24, 0.012), vec3(1.0, 0.50, 0.09), smoothstep(0.2, 3.0, w)) * w * 0.34;
    // on the iron only what is near a flame: the faint spread would fill the figures in
    float fl = iron_light.x * iron_light.x / (iron_light.x + 0.55);
    vec3 iron = mix(vec3(1.0, 0.33, 0.07), vec3(1.0, 0.55, 0.19), smoothstep(0.1, 2.0, fl)) * fl * 0.13;
    c = c * (1.0 - 0.6 * cover) + wax * cover + iron;

    // ---- the glass cups: a light for each working agent, the red one for an ask
    int agents = int(f.own[4].x + 0.5);
    for (int i = 0; i < 6; i++) {
        float on = i == 5 ? f.own[4].y : (i < agents ? 1.0 : 0.0);
        if (on <= 0.0) continue;
        vec2 q = turn - CUP_AT[i];
        if (inside(q, SMALL_SIZE)) c += cup(i, q) * on * (i < 4 ? v_cup[i] : v_rest[i - 4]);
    }

    // ---- where Bloody stands: the soft dark under the feet
    if (f.pet.w > 0.5) {
        vec2 feet = (vec2(f.counts.w * f.screen.x, f.pet.x * f.screen.y) - f.own[0].xy) * each;
        float tall = f.pet.y * f.screen.y * each;
        vec2 d = (p - feet - vec2(-0.08 * tall, -2.0)) / (tall * vec2(0.46, 0.10));
        c *= 1.0 - 0.75 * exp(-dot(d, d));
    }

    c *= f.own[4].w;
    // a soft shoulder, so that the brightest wax keeps its colour
    c = mix(c, 0.7 + 0.3 * (1.0 - exp(-(c - 0.7) / 0.3)), step(0.7, c));
    vec3 out_c = encode(c);
    out_c += (fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453) - 0.5) / 255.0
        * step(0.006, max(out_c.r, max(out_c.g, out_c.b)));
    colour = vec4(clamp(out_c, 0.0, 1.0), 1.0);
}
