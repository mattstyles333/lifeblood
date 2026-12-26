#version 450
#extension GL_GOOGLE_include_directive : require
#include "strand.glsl"
layout(location = 0) out vec2 place;

void main() {
    vec2 corner = vec2((gl_VertexIndex << 1) & 2, gl_VertexIndex & 2);
    place = vec2(corner.x, corner.y * HIGH);
    gl_Position = vec4(clip_at(vec3(place, 0.0)).xy, 0.999, 1.0);
}
