#version 450
#extension GL_GOOGLE_include_directive : require
#include "glass.glsl"
layout(location = 0) out vec3 ray;
layout(location = 1) out vec2 at; // -1..1 in the window, up
void main() {
    vec2 corner = vec2[](vec2(0, 0), vec2(1, 0), vec2(0, 1), vec2(0, 1), vec2(1, 0), vec2(1, 1))[gl_VertexIndex];
    at = mix(f.bounds.xy, f.bounds.zw, corner);
    ray = f.ahead + at.x * f.right + at.y * f.up;
    gl_Position = vec4(at, 0.5, 1.0);
}
