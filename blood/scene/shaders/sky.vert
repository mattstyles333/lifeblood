#version 450
#include "common.glsl"
layout(location = 0) out vec3 ray;
layout(location = 1) out vec2 screen; // where this is in the picture, 0 to 1 from the top left
void main() {
    vec2 at = vec2((gl_VertexIndex << 1) & 2, gl_VertexIndex & 2) * 2.0 - 1.0;
    ray = f.ahead + at.x * f.right + (at.y - LENS) * f.up;
    screen = vec2(at.x, -at.y) * 0.5 + 0.5;
    gl_Position = vec4(at, 1.0, 1.0);
}
