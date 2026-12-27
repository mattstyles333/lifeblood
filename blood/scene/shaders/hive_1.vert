#version 450
#extension GL_GOOGLE_include_directive : require
#include "hive.glsl"

// The four figures, a patch of comb each.
layout(location = 0) out vec2 at; // art px in the patch
layout(location = 1) flat out int slot;

void main() {
    vec2 corner = vec2(gl_VertexIndex & 1, gl_VertexIndex >> 1);
    slot = gl_InstanceIndex;
    at = corner * PATCH;
    gl_Position = put(vec2(LEFT[slot], PATCH_TOP) + at);
}
