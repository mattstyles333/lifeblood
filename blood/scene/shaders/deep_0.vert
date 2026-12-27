#version 450
#extension GL_GOOGLE_include_directive : require
#include "deep.glsl"

// The shoal and the rock. A fish is a card of two triangles, shaded by the pixel; where it is comes by closed form from its slot, the strokes
// of its figure and the time, so nothing is kept for it between frames.
layout(location = 0) in vec4 a0;
layout(location = 1) in vec4 a1;
layout(location = 0) out vec4 v_at;      // fish: u head to tail, across in half heights, random, roll; rock: its place
layout(location = 1) out vec4 v_head;    // fish: heading (pixels, y down), body's slant, fade; rock: its normal
layout(location = 2) out float v_part;

vec4 cell_at(int x, int y) { return texelFetch(baked, ivec2(x, y), 0); }
vec2 pair(vec4 t) {
    vec4 b = floor(t * 255.0 + 0.5);
    return vec2(b.r * 256.0 + b.g, b.b * 256.0 + b.a) / 65535.0;
}
vec2 along(int row, float s) {
    float at = clamp(s, 0.0, 1.0) * 47.0;
    int i = min(int(at), 46);
    return mix(pair(cell_at(i, row)), pair(cell_at(i + 1, row)), at - float(i));
}
vec2 turn(vec2 v) { return vec2(-v.y, v.x); }

// How far a band of fish reaches to each side of its stroke, in cell units.
const float HALF = 0.102;

// Where the fish of slot `j` is in glyph `g`, in cell units (0.62 wide, 1 high), which way it is going, and in `seen`
// how much of it shows.
vec4 in_glyph(int g, int j, float t, float speed, out float seen, out float front) {
    vec4 slot = cell_at(j, SLOT_ROW + g);
    int stroke = int(slot.r * 255.0 + 0.5);
    float phase = slot.g + hash(float(j) * 7.1) / 255.0, r = slot.b, rnd = slot.a;
    int row = g * 3 + stroke;
    seen = 1.0;
    front = 0.0;
    if (g == 10) { // a colon dot: a small ball of fish, all swimming one way, each circling a little in its place
        float ring = sqrt(fract(float(j) * 0.618034 + 0.13 * rnd));
        float a = 6.28318 * hash(float(j) * 9.7 + 0.3) + t * (0.16 + 0.10 * rnd);
        vec2 ball = 0.5 * (along(row, 0.0) + along(row, 0.5));
        float lie = -0.16 + 0.22 * sin(t * 1.1 + rnd * 40.0) + (r - 0.5) * 0.35;
        return vec4(ball + 0.098 * ring * vec2(cos(a), sin(a) * 0.96), cos(lie), sin(lie));
    }
    vec2 meta = pair(cell_at(48, row));
    float len = meta.x * 4.0;
    // All one way along the stroke, each at nearly the same pace.
    float s = fract(phase + t * speed * (0.96 + 0.08 * hash(rnd * 91.0)) / len);
    float side = ((r * 2.0 - 1.0) * 0.86 + (fract(rnd * 13.7) - 0.5) * 0.28) * HALF;
    if (fract(rnd * 31.3) > 0.965) side *= 1.9 + fract(r * 57.0); // a straggler
    if (meta.y < 0.5) { // an open stroke: in at one end, out at the other, unevenly
        float soft = (0.020 + 0.045 * fract(rnd * 5.3)) / len;
        seen = smoothstep(0.0, soft, s) * (1.0 - smoothstep(1.0 - soft, 1.0, s));
    }
    float over = (fract(r * 23.0 + rnd) - 0.5) * 0.05;
    vec2 p = along(row, s);
    // The 4's bar is in front, and the upright breaks where it goes behind.
    if (g == 4 && stroke == 0) front = 1.0;
    if (g == 4 && stroke == 1) seen *= smoothstep(HALF * 0.75, HALF * 1.35, abs(p.y - 0.68));
    vec2 d = along(row, s + 0.03) - along(row, s - 0.03);
    vec2 tangent = d / max(length(d), 1e-5);
    vec2 n = turn(tangent);
    // Where the stroke ends the band runs a little past it, ragged.
    if (meta.y < 0.5) p += tangent * over * (1.0 - smoothstep(0.0, 0.12, s) + smoothstep(0.88, 1.0, s));
    p += n * (side + 0.007 * sin(s * len * 21.0 + float(row) * 2.0 - t * 0.7));
    float a = (hash(rnd * 47.0 + r) - 0.5) * 0.46 + 0.13 * sin(t * 1.7 + rnd * 40.0);
    vec2 dir = tangent * cos(a) + n * sin(a);
    return vec4(p + 0.005 * vec2(sin(t * 2.3 + rnd * 40.0), cos(t * 1.9 + r * 40.0)), dir);
}

void main() {
    v_part = a0.x;
    if (a0.x > 0.5) { // the rock, under the pet's feet
        vec3 local = a0.yzw;
        float unit = f.pet.y;
        vec3 world = vec3((f.counts.w - 0.5) * aspect(), 0.5 - f.pet.x, -0.015) + local * unit;
        v_at = vec4(local, 0.0);
        v_head = vec4(a1.xyz, 0.0);
        gl_Position = f.clip * vec4(world, 1.0);
        gl_Position.z = min(gl_Position.z, 0.999 * gl_Position.w);
        return;
    }
    int per = int(f.own[14].z), dot_fish = int(f.own[14].w), iid = gl_InstanceIndex;
    int total = 4 * per + 2 * dot_fish;
    bool colon = iid >= 4 * per;
    int place = colon ? (iid - 4 * per) / dot_fish : iid % 4;
    int j = colon ? (iid - 4 * per) % dot_fish : iid / 4;
    float id = float(colon ? 3000 + iid - 4 * per : iid);
    float rnd = hash(id * 1.37), rnd2 = hash(id * 5.11 + 2.0);

    vec2 screen = f.screen.xy;
    vec2 box = f.clock.zw * screen;
    // The figures fill the width, as tall as that makes them, a little past the box if it is low.
    float high = min(box.y * 1.1, box.x * 0.97 / 3.08);
    vec2 origin = f.clock.xy * screen + 0.5 * (box - vec2(3.08 * high, high)
);
    const float LEFT[4] = float[4](0.0, 0.70, 1.76, 2.46);

    int shift = 12 - 4 * place;
    int now = colon ? 10 : (int(f.own[14].x) >> shift) & 15, before = colon ? 10 : (int(f.own[14].y) >> shift) & 15;
    vec2 corner = colon ? vec2(1.23, place == 0 ? -0.17 : 0.17) : vec2(LEFT[place], 0.0);
    float t = f.own[15].z, speed = 0.060; // own[15].z runs faster with agents at work, so no fish jumps
    float delay = rnd2 * 0.34;
    float turned = f.own[3].x;

    vec2 at[2];
    float fade = 1.0, seen = 1.0, shown = 1.0, front = 0.0;
    // A milling fish heads along its stroke; only one that is changing figure or fleeing needs a second look.
    bool moving = (now != before && turned < 1.0) || f.own[3].z < 2.5;
    vec2 milling = vec2(1.0, 0.0);
    for (int k = 0; k < (moving ? 2 : 1); k++) {
        float later = float(k) * 0.07;
        float e = now == before ? 1.0 : smoothstep(0.0, 1.0, (turned + later * 0.6 - delay) / 0.66);
        vec2 p = vec2(0.31, 0.5);
        float tk = t + later + (colon ? 3.7 * float(place) : 0.0), a_seen = 1.0, b_seen = 1.0, a_front = 0.0, b_front = 0.0;
        if (e > 0.0 && now <= 10) { vec4 g = in_glyph(now, j, tk, speed, a_seen, a_front); p = g.xy; milling = g.zw; }
        if (e < 1.0 && before <= 10) { vec4 g = in_glyph(before, j, tk, speed, b_seen, b_front); p = mix(g.xy, p, e); if (e <= 0.0) milling = g.zw; }
        if (k == 0) { seen = mix(b_seen, a_seen, e); front = mix(b_front, a_front, step(0.5, e)); }
        // The old figure breaks, streams round and gathers into the new one.
        float swirl = sin(3.14159265 * e);
        vec2 from = p - vec2(0.31, 0.5);
        float a = swirl * (1.1 + 1.3 * rnd);
        from = mat2(cos(a), sin(a), -sin(a), cos(a)) * from * (1.0 + swirl * (0.15 + 0.55 * rnd2));
        if (now > 10) { from *= 1.0 + 3.0 * e; fade = 1.0 - e; }
        vec2 pixel = origin + (corner + vec2(0.31, 0.5) + from) * high;
        vec2 away = pixel - f.touch.xy * screen;
        float age = f.own[3].z + later;
        float flinch = exp(-dot(away, away) / (0.22 * high * high)) * exp(-age * 2.1) * (1.0 - exp(-age * 16.0));
        pixel += away / max(length(away), 1.0) * flinch * high * (0.28 + 0.3 * rnd);
        pixel.x -= f.own[3].w * high * (0.5 + rnd);
        at[k] = pixel;
    }
    vec2 heading = moving ? at[1] - at[0] : milling;

    heading = heading / max(length(heading), 1e-4);
    vec2 up = turn(heading);
    if (up.y > 0.0) up = -up; // the back is uppermost

    // A figure with less stroke to fill shows fewer fish, so that every figure is as thick as the next.
    if (!colon) {
        float a = pair(cell_at(49, min(now, 9) * 3)).x, b = pair(cell_at(49, min(before, 9) * 3)).x;
        float total = 4.0 * mix(before <= 9 ? b : a, now <= 9 ? a : b, smoothstep(0.0, 1.0, turned));
        shown = step(float(j), float(per) * clamp(total / 2.55, 0.46, 1.0));
    }
    // `rnd` is also how near a fish swims: the near are larger and brighter and cover the far, a few larger still.
    float near = step(0.93, rnd);
    float len = high * 0.112 * mix(0.74, 1.16, rnd) * (0.90 + 0.22 * rnd2 * rnd2) * (1.0 + 0.14 * near) * (colon ? 0.84 : 1.0);
    float deep_half = len * 0.138;
    float u = a0.z, side = a0.w * 2.0 - 1.0;
    // A card a little wider than the fish: its bend, shape and colours are drawn by the pixel.
    float beat = t * (9.0 + 5.0 * rnd) + rnd * 40.0;
    vec2 pixel = at[0] + heading * (0.5 - u) * len + up * side * deep_half * 1.45;
    float z = (rnd - 0.5) * 0.05 + front * 0.055;
    vec3 world = vec3((pixel.x / screen.x - 0.5) * aspect(), 0.5 - pixel.y / screen.y, z);
    // The camera stands off the window: what is off the glass is scaled so it lands where it was meant to.
    world.xy = mix(world.xy, f.eye.xy, z / f.eye.z);
    // One narrow bright wave runs through the whole time; between its passes every flank is the same even silver.
    float wave = fract((at[0].x * 0.30 + at[0].y * 0.14) / high - t * 0.17 + rnd * 0.05);
    v_at = vec4(u, side * 1.45, rnd, exp(-pow((wave - 0.5) * 13.0, 2.0)));

    v_head = vec4(heading, beat, fade * seen);
    gl_Position = f.clip * vec4(world, 1.0);
    if (shown * fade * seen < 0.01) gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
}
