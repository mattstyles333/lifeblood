#version 450
#extension GL_GOOGLE_include_directive : require
#include "ice.glsl"

// The figures' faces, each one body from its own picture: an old and a new quad for each of the five places.
layout(location = 0) out vec2 uv;
layout(location = 1) out vec2 art;
layout(location = 2) flat out float fade;

const vec2 CORNER[6] = vec2[](vec2(0.0, 0.0), vec2(1.0, 0.0), vec2(0.0, 1.0), vec2(0.0, 1.0), vec2(1.0, 0.0), vec2(1.0, 1.0));

void main() {
    int slot = gl_InstanceIndex / 2;
    bool old = (gl_InstanceIndex & 1) == 0;
    int shift = 12 - 4 * min(slot, 3);
    int now = (int(f.digits.x) >> shift) & 15, was = (int(f.digits.y) >> shift) & 15;
    float z = f.own[1].z;
    int n = old ? was : now;
    if (slot == 4) {
        n = old ? 15 : ((int(f.digits.x) >> 8) == 255 ? 15 : 10);
        fade = 1.0;
    } else if (now == was || z >= 1.0) {
        fade = old ? 0.0 : 1.0;
    } else {
        fade = old ? 1.0 - smoothstep(0.02, 0.2, z) : smoothstep(0.8, 0.98, z);
    }
    if (n > 10 || (slot < 4 && n > 9)) fade = 0.0;
    n = clamp(n, 0, 10);
    vec2 corner = CORNER[gl_VertexIndex];
    art = vec2(SLOT[slot], ROW_Y) + (corner - 0.5) * FACE - f.own[0].zw * vec2(56.0, 36.0) * 0.03;
    uv = (vec2(float(n % 10), float(n / 10)) * FACE + vec2(0.0, FACE_Y) + clamp(corner * FACE, vec2(0.5), FACE - 0.5)) / ATLAS;
    vec2 px = vec2((art.x - 540.0) / f.own[0].y + 0.5 * f.screen.x, (art.y + f.own[0].x) / f.own[0].y);
    gl_Position = fade > 0.0 ? vec4(px / f.screen.xy * 2.0 - 1.0, 0.0, 1.0) : vec4(0.0, 0.0, 0.0, 1.0);
    gl_Position.y = -gl_Position.y;
}
