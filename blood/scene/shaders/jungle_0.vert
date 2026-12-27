#version 450
#extension GL_GOOGLE_include_directive : require
#include "stage.glsl"
#include "jungle_atlas.glsl"
#include "jungle_drops.glsl"

// Jungle's one triangle. How far each leaf has turned is worked out here, once a frame.
layout(location = 0) flat out vec2 v_turn[LAYERS];

void main() {
    for (int i = 0; i < LAYERS; i++) {
        float a = turned(i);
        v_turn[i] = vec2(cos(a), sin(a));
    }
    gl_Position = vec4(vec2((gl_VertexIndex << 1) & 2, gl_VertexIndex & 2) * 2.0 - 1.0, 0.0, 1.0);
}
