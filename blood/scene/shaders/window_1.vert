#version 450
#extension GL_GOOGLE_include_directive : require
#include "window.glsl"

// One run of water, a quad from where it began to under its head.

layout(location = 0) out vec2 place;                  // art pixels
layout(location = 1) flat out vec4 run;               // head, start, radius, how much is left
layout(location = 2) flat out float seed;

void main() {
    vec4 row = f.own[4 + gl_InstanceIndex / 2];
    vec2 packed = (gl_InstanceIndex & 1) == 0 ? row.xy : row.zw;
    float head = floor(packed.x / 4096.0) * 0.5, start = mod(packed.x, 4096.0) * 0.5;
    seed = floor(packed.y / 4096.0);
    float low = mod(packed.y, 4096.0);
    float r = floor(low / 64.0) * 0.25, left = mod(low, 64.0) / 63.0;
    run = vec4(head, start, r, left);
    const vec2 CORNERS[6] = vec2[](vec2(0, 0), vec2(1, 0), vec2(0, 1), vec2(0, 1), vec2(1, 0), vec2(1, 1));
    vec2 k = CORNERS[gl_VertexIndex];
    float y = mix(start - 6.0, head + 2.2 * r + 3.0, k.y);
    float x = fract(seed * 0.61803399) * 1080.0 + (k.x * 2.0 - 1.0) * (r + 13.0);
    place = vec2(x, y);
    vec2 screen = (vec2(x, y + SHIFT) / EACH) / f.screen.xy;
    // the stages are drawn y up
    gl_Position = vec4(screen.x * 2.0 - 1.0, 1.0 - screen.y * 2.0, 0.0, 1.0);
}
