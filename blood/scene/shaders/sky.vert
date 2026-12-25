#version 450
#include "common.glsl"
layout(location = 0) out vec3 ray;
void main() {
    vec2 at = vec2((gl_VertexIndex << 1) & 2, gl_VertexIndex & 2) * 2.0 - 1.0;
    ray = f.ahead + at.x * f.right + (at.y - LENS) * f.up;
    gl_Position = vec4(at, 1.0, 1.0);
}
