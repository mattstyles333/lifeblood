#version 450
#extension GL_GOOGLE_include_directive : require
#include "glass.glsl"
layout(location = 0) out vec2 at; // half widths from the middle of the window, up
void main() {
    vec2 corner = vec2((gl_VertexIndex << 1) & 2, gl_VertexIndex & 2) * 2.0 - 1.0;
    at = vec2(corner.x, corner.y * f.tall);
    gl_Position = vec4(corner, 1.0, 1.0);
}
