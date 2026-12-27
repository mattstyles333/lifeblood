#version 450
#extension GL_GOOGLE_include_directive : require
#include "deep.glsl"

// The shoal and the rock. A fish is nine slices of a ribbon; where it is comes by closed form from its slot, the strokes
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

// Where the fish of slot `j` is in glyph `g`, in cell units (0.62 wide, 1 high), and which way it is going.
vec4 in_glyph(int g, int j, float t, float speed, float half_width) {
    vec4 slot = cell_at(j, SLOT_ROW + g);
    int stroke = int(slot.r * 255.0 + 0.5);
    float phase = slot.g + hash(float(j) * 7.1) / 255.0, r = slot.b, rnd = slot.a;
    int row = g * 3 + stroke;
    if (g == 10) { // a colon dot: a small tight ball, each fish on its own little orbit
        float a = 6.28318 * slot.g + t * (1.1 + 0.7 * rnd) + float(j);
        vec2 ball = 0.5 * (along(row, 0.0) + along(row, 0.5));
        return vec4(ball + 0.050 * sqrt(fract(float(j) * 0.618)) * vec2(cos(a), sin(a)), -sin(a), cos(a));
    }
    vec2 meta = pair(cell_at(48, row));
    float len = meta.x * 4.0;
    float wide = half_width * (rnd > 0.975 ? 2.2 : 1.0);
    float sp = speed * (0.93 + 0.14 * hash(rnd * 91.0));
    float s, side = 0.0, angle = -1.0, end = 0.0;
    // Three lanes, so black shows between them.
    float lane = wide * (0.18 + 0.38 * floor(r * 2.999) + 0.06 * fract(r * 17.0));
    if (meta.y > 0.5) { // round: all one way, spread across the stroke
        s = fract(phase + t * sp / len);
        side = (floor(r * 2.999) - 1.0) * 0.72 * wide + (fract(r * 17.0) - 0.5) * 0.012;
    } else {            // open: down one side, round, and back up the other
        float arc = 3.14159265 * lane, total = 2.0 * (len + arc);
        float u = fract(phase * 0.5 + (hash(float(j) * 3.7) > 0.5 ? 0.5 : 0.0) + t * sp / total) * total;
        if (u < len) { s = u / len; side = lane; }
        else if (u < len + arc) { s = 1.0; angle = (u - len) / lane; end = 1.0; }
        else if (u < 2.0 * len + arc) { s = 1.0 - (u - len - arc) / len; side = -lane; }
        else { s = 0.0; angle = (u - 2.0 * len - arc) / lane; end = -1.0; }
    }
    vec2 p = along(row, s);
    vec2 d = along(row, s + 0.03) - along(row, s - 0.03);
    vec2 tangent = d / max(length(d), 1e-5);
    vec2 n = turn(tangent);
    vec2 dir = angle < 0.0 ? (side < 0.0 && meta.y < 0.5 ? -tangent : tangent) : end * (tangent * cos(angle) - n * sin(angle));
    p += angle < 0.0 ? n * side : end * lane * (n * cos(angle) + tangent * sin(angle));
    return vec4(p + 0.006 * vec2(sin(t * 2.3 + rnd * 40.0), cos(t * 1.9 + r * 40.0)), dir);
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
    float high = min(box.y, box.x / 3.0);
    vec2 origin = f.clock.xy * screen + 0.5 * (box - vec2(3.0 * high, high)
);
    const float LEFT[4] = float[4](0.0, 0.66, 1.70, 2.38);

    int shift = 12 - 4 * place;
    int now = colon ? 10 : (int(f.own[14].x) >> shift) & 15, before = colon ? 10 : (int(f.own[14].y) >> shift) & 15;
    vec2 corner = colon ? vec2(1.19, place == 0 ? -0.17 : 0.17) : vec2(LEFT[place], 0.0);
    float half_width = colon ? 0.018 : 0.080;
    float t = f.own[2].x, speed = 0.085 * (1.0 + 0.8 * f.own[2].y) * (colon ? 0.6 : 1.0);
    float delay = rnd2 * 0.34;
    float turned = f.own[3].x;

    vec2 at[2];
    float fade = 1.0;
    // A milling fish heads along its stroke; only one that is changing figure or fleeing needs a second look.
    bool moving = (now != before && turned < 1.0) || f.own[3].z < 2.5;
    vec2 milling = vec2(1.0, 0.0);
    for (int k = 0; k < (moving ? 2 : 1); k++) {
        float later = float(k) * 0.07;
        float e = now == before ? 1.0 : smoothstep(0.0, 1.0, (turned + later * 0.6 - delay) / 0.66);
        vec2 p = vec2(0.31, 0.5);
        if (e > 0.0 && now <= 10) { vec4 g = in_glyph(now, j, t + later + (colon ? 3.7 * float(place) : 0.0), speed, half_width); p = g.xy; milling = g.zw; }
        if (e < 1.0 && before <= 10) { vec4 g = in_glyph(before, j, t + later + (colon ? 3.7 * float(place) : 0.0), speed, half_width); p = mix
(g.xy, p, e); }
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

    float len = high * 0.160 * (0.78 + 0.50 * rnd2 * rnd2) * (colon ? 0.58 : 1.0);
    float deep_half = len * 0.118;
    float u = a0.z, side = a0.w * 2.0 - 1.0;
    // A card a little wider than the fish: its bend, shape and colours are drawn by the pixel.
    float beat = t * (9.0 + 5.0 * rnd) + rnd * 40.0;
    vec2 pixel = at[0] + heading * (0.5 - u) * len + up * side * deep_half * 1.7;
    float z = (float(iid) / float(total) - 0.5) * 0.05;
    vec3 world = vec3((pixel.x / screen.x - 0.5) * aspect(), 0.5 - pixel.y / screen.y, z);
    // The camera stands off the window: what is off the glass is scaled so it lands where it was meant to.
    world.xy = mix(world.xy, f.eye.xy, z / f.eye.z);
    // The shoal turns in a wave that crosses the whole time, and flanks flash as it passes.
    float roll = sin(at[0].x / high * 2.6 + at[0].y / high * 1.3 - t * 2.1 + rnd * 1.3);
    v_at = vec4(u, side * 1.7, rnd, colon ? 0.75 + 0.25 * sin(t * 1.7 + float(iid)) : roll);

    v_head = vec4(heading, beat, fade);
    gl_Position = f.clip * vec4(world, 1.0);
}
