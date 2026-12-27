#version 450
#extension GL_GOOGLE_include_directive : require
#include "ice.glsl"

// The bubbles: six vertices an instance. Instances: the field round about, then four figures and the colon.
layout(location = 0) out vec2 uv;
layout(location = 1) flat out vec4 lot; // frost, depth, warmth, fade

struct Bubble { vec2 at; float r; int variant; float bright, depth; };

Bubble bubble(int row, int i) {
    vec4 a = floor(texelFetch(baked, ivec2(2 * i, int(DATA_Y) + row), 0) * 255.0 + 0.5);
    vec4 b = floor(texelFetch(baked, ivec2(2 * i + 1, int(DATA_Y) + row), 0) * 255.0 + 0.5);
    Bubble u;
    u.at = vec2(a.x * 256.0 + a.y, a.z * 256.0 + a.w) / 16.0 - 2048.0;
    u.r = b.x / 6.0;
    u.variant = int(b.y);
    u.bright = b.z / 255.0;
    u.depth = i < DEEP ? 1.0 - 0.82 * float(i) / float(DEEP) : 0.13 * (1.0 - float(i - DEEP) / float(EACH - DEEP));
    if (row == 11) u.depth = b.w / 255.0;
    return u;
}

int digit(float told, int slot) {
    int n = (int(told) >> (12 - 4 * slot)) & 15;
    return n > 9 ? -1 : n;
}

const vec2 CORNER[6] = vec2[](vec2(0.0, 0.0), vec2(1.0, 0.0), vec2(0.0, 1.0), vec2(0.0, 1.0), vec2(1.0, 0.0), vec2(1.0, 1.0));

void main() {
    int group = gl_InstanceIndex / EACH, i = gl_InstanceIndex % EACH;
    float time = f.own[1].x, seed = hash(float(gl_InstanceIndex) * 0.7131);
    Bubble u;
    vec2 at;
    float lift = 0.0;
    if (group == 6) {
        // a working agent: a string of small bubbles coming up from the deep, spreading under the ice
        int k = i / 40, n = i % 40;
        float life = fract(float(n) / 40.0 + time * 0.035 + 0.37 * float(k));
        vec2 top = vec2(k == 0 ? 250.0 : k == 1 ? 640.0 : k == 2 ? 90.0 : 470.0, 1190.0 + 70.0 * float(k % 2));
        u.depth = 1.0 - life;
        u.r = (4.0 + 12.0 * life * life + 4.0 * seed) * smoothstep(0.0, 0.1, life) * (1.0 - smoothstep(0.93, 1.0, life));
        u.variant = int(seed * 48.0);
        u.bright = 0.75 + 0.25 * seed;
        at = top + vec2(sin(life * 23.0 + float(k)) * 7.0 + (seed - 0.5) * 9.0, FALL * 1.4 * u.depth);
    } else if (group == 0) {
        u = bubble(11, i);
        at = u.at;
    } else {
        int slot = group - 1;
        vec2 home = vec2(SLOT[slot], ROW_Y);
        if (slot == 4) {
            u = bubble(10, i);
            if (i >= DEEP) u.r = 0.0;
            if (digit(f.digits.x, 0) < 0 && digit(f.digits.x, 1) < 0) u.r = 0.0;
            at = home + u.at;
        } else {
            int now = digit(f.digits.x, slot), was = digit(f.digits.y, slot);
            float z = f.own[1].z;
            if (now == was || z >= 1.0) {
                u = bubble(max(now, 0), i);
                if (now < 0 || i >= DEEP) u.r = 0.0; // the face stands whole, from its own picture
                at = home + u.at;
            } else {
                // The old figure breaks into its bubbles: they rise, drift apart under the ice, and gather into the new.
                Bubble a = bubble(max(was, 0), i), b = bubble(max(now, 0), i);
                if (was < 0) { a = b; a.r = 0.0; }
                if (now < 0) { b = a; b.r = 0.0; }
                float m = clamp((z - 0.08 - 0.34 * seed) / 0.5, 0.0, 1.0);
                m = m * m * (3.0 - 2.0 * m);
                u = a;
                if (m > 0.5) u.variant = b.variant;
                u.r = mix(a.r, b.r, m);
                if (i >= DEEP) u.r *= smoothstep(0.0, 0.14, z) * (1.0 - smoothstep(0.86, 1.0, z));
                u.bright = mix(a.bright, b.bright, m);
                lift = sin(3.14159 * m);
                vec2 way = vec2(hash(seed * 7.1) - 0.5, hash(seed * 13.7) - 0.5);
                at = home + mix(a.at, b.at, m) + lift * (way * vec2(130.0, 100.0) - vec2(0.0, 36.0));
                u.depth = a.depth * (1.0 - 0.75 * lift);
            }
        }
    }
    // tilt: what lies deeper slides further against the surface
    at += f.own[0].zw * vec2(56.0, 36.0) * (u.depth - 0.08);
    // trapped air holds still; only the deepest shimmers as the water under it moves
    at.x += sin(time * 0.55 + seed * 20.0) * 0.8 * u.depth;
    vec2 corner = CORNER[gl_VertexIndex];
    float r = u.r;
    vec2 art = at + (corner - 0.5) * 2.5 * r;
    vec2 px = vec2((art.x - 540.0) / f.own[0].y + 0.5 * f.screen.x, (art.y + f.own[0].x) / f.own[0].y);
    float across = 2.5 * r / f.own[0].y;
    float cell = across > 46.0 ? 96.0 : across > 22.0 ? 48.0 : 24.0;
    float left = cell > 72.0 ? 0.0 : cell > 36.0 ? 768.0 : 1152.0;
    uv = vec2(left, ATLAS_Y) + (vec2(u.variant % 8, u.variant / 8) + clamp(corner, 0.5 / cell, 1.0 - 0.5 / cell)) * cell;
    uv /= ATLAS;
    float warmth = exp(-max(at.x - 40.0, 0.0) / 330.0) * exp(-max(at.y - 800.0, 0.0) / 700.0);
    lot = vec4(u.bright, u.depth, warmth, words_fade(at) * f.own[2].w);
    gl_Position = r > 0.0 ? vec4(px / f.screen.xy * 2.0 - 1.0, 0.0, 1.0) : vec4(0.0, 0.0, 0.0, 1.0);
    gl_Position.y = -gl_Position.y;
}
