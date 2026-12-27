#version 450
#extension GL_GOOGLE_include_directive : require
#include "filings.glsl"

// The four figures and the colon, a quad each. Instance 0..3 the figures, 4 the colon.
layout(location = 0) out vec2 at_cell; // art px in the cell
layout(location = 1) flat out int which;

void main() {
    vec2 corner = vec2(gl_VertexIndex & 1, gl_VertexIndex >> 1);
    which = gl_InstanceIndex;
    at_cell = corner * CELL_ART;
    vec2 art = vec2(PLACES[which], CELL_TOP) + (at_cell - vec2(0.5 * CELL_ART.x, 0.0)) * vec2(SQUEEZE, 1.0);
    vec2 pixel = art / f.own[0].z + f.own[0].xy;
    gl_Position = vec4((pixel / f.screen.xy * 2.0 - 1.0) * vec2(1.0, -1.0), 0.0, 1.0);
}
