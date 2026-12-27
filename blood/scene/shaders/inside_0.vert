#version 450
// Inside's one triangle. Where each signal's head stands along its run is found here, three times a frame, and not
// again for every pixel.
#extension GL_GOOGLE_include_directive : require
#include "stage.glsl"
#include "inside_paths.glsl"

// For own[5..15]: what the pixels need of each signal's route, so that none of them reads the tables.
layout(location = 0) flat out vec4 route_head[11];
layout(location = 11) flat out vec4 route_ends[11];
layout(location = 22) flat out uvec4 route_reach[6];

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
        float long_ = ROUTE_LONG[g], head = pulse.y * long_;
        route_head[i] = vec4(route_at(g, clamp(head - 6.0 * back, 0.0, long_)), long_, float(g));
        vec2 first = ROUTE[ROUTE_FIRST[g]], last = ROUTE[ROUTE_FIRST[g + 1] - 1];
        route_ends[i] = back > 0.0 ? vec4(first, last) : vec4(last, first);
        // nowhere once it has not left yet or is well gone
        float left = back > 0.0 ? head : long_ - head;
        vec4 reach = left < 0.0 || left - long_ > 30.0 ? vec4(3000.0, 3000.0, -1000.0, -1000.0) : ROUTE_BOX[g];
        reach = (reach + 1024.0) / 4096.0;
        uvec2 packed_box = uvec2(packUnorm2x16(reach.xy), packUnorm2x16(reach.zw));
        if ((i & 1) == 0) route_reach[i / 2].xy = packed_box;
        else route_reach[i / 2].zw = packed_box;
    }
    gl_Position = vec4(vec2((gl_VertexIndex << 1) & 2, gl_VertexIndex & 2) * 2.0 - 1.0, 0.0, 1.0);
}
