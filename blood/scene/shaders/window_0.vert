#version 450
#extension GL_GOOGLE_include_directive : require
#include "window.glsl"

// Window's one triangle. The car is the same over the whole picture: found once, here.
layout(location = 1) flat out vec4 passing; // where, which way, whether there is one

void main() {
    Car c = car();
    passing = vec4(c.at, c.way, c.on);
    gl_Position = vec4(vec2((gl_VertexIndex << 1) & 2, gl_VertexIndex & 2) * 2.0 - 1.0, 0.0, 1.0);
}
