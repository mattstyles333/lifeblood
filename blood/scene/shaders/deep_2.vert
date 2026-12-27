#version 450
#extension GL_GOOGLE_include_directive : require
#include "deep.glsl"

// The light on Bloody: a soft patch over him that multiplies what is there, so black stays black.
layout(location = 0) out vec2 v_at;

const vec2 CORNER[6] = vec2[6](vec2(-1, -1), vec2(1, -1), vec2(-1, 1), vec2(-1, 1), vec2(1, -1), vec2(1, 1));

void main() {
    vec2 c = CORNER[gl_VertexIndex % 6];
    vec2 half_ = vec2(f.pet.y * 0.95 / aspect(), f.pet.y * 0.90);
    vec2 centre = vec2(f.counts.w, f.pet.x - f.pet.y * 0.52);
    v_at = c;
    gl_Position = vec4((centre + c * half_) * 2.0 - 1.0, 0.0, 1.0);
}
