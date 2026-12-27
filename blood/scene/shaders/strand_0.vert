#version 450
#extension GL_GOOGLE_include_directive : require
#include "strand.glsl"
layout(location = 0) out vec2 place;

void main() {
    int i = gl_VertexIndex;
    vec2 at = vec2((i << 1) & 2, i & 2);
    place = vec2(at.x, at.y * HIGH);
    gl_Position = ndc_at(place);
}
