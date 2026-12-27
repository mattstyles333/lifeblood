#version 450
#extension GL_GOOGLE_include_directive : require
#include "ice.glsl"

// Black ice: the lake, one triangle, and its colours.
layout(location = 0) flat out vec3 palette[PALETTE];

void main() {
    gl_Position = vec4(vec2((gl_VertexIndex << 1) & 2, gl_VertexIndex & 2) * 2.0 - 1.0, 0.0, 1.0);
    palette[0] = pick(P0);
    palette[1] = pick(P1);
    palette[2] = pick(P2);
    palette[3] = pick(P3);
    palette[4] = pick(P4);
    palette[5] = pick(P5);
    palette[6] = pick(P6);
    palette[7] = pick(P7);
    palette[8] = pick(P8);
    palette[9] = pick(P9);
    palette[10] = pick(P10);
    palette[11] = pick(P11);
    palette[12] = pick(P12);
    palette[13] = pick(P13);
}
