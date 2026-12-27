#version 450
// Inside's one triangle. Where each signal's head stands along its run is found here, three times a frame, and not
// again for every pixel.
#extension GL_GOOGLE_include_directive : require
#include "stage.glsl"
#include "inside_paths.glsl"

layout(location = 0) flat out vec2 heads[11]; // for own[5..15]

vec2 route_at(int g, float s) {
    for (int i = ROUTE_FIRST[g]; i < ROUTE_FIRST[g + 1] - 1; i++) {
        float l = distance(ROUTE[i], ROUTE[i + 1]);
        if (s <= l) return mix(ROUTE[i], ROUTE[i + 1], s / max(l, 0.01));
        s -= l;
    }
    return ROUTE[ROUTE_FIRST[g + 1] - 1];
}

void main() {
    for (int i = 0; i < 11; i++) {
        vec4 pulse = f.own[5 + i];
        int g = int(pulse.x);
        float back = pulse.w < 0.0 ? -1.0 : 1.0;
        heads[i] = route_at(g, clamp(pulse.y * ROUTE_LONG[g] - 6.0 * back, 0.0, ROUTE_LONG[g]));
    }
    gl_Position = vec4(vec2((gl_VertexIndex << 1) & 2, gl_VertexIndex & 2) * 2.0 - 1.0, 0.0, 1.0);
}
