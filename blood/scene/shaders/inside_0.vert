#version 450
// Inside's one triangle. Where each signal's head stands along its run is found here, three times a frame, and not
// again for every pixel.
#extension GL_GOOGLE_include_directive : require
#include "stage.glsl"
#include "inside_paths.glsl"

// For own[5..15]: what the pixels need of each signal's route, so that none of them reads the tables. Packed, as a device
// need only pass 64 components (tools/varyings.py).
layout(location = 0) flat out uvec4 route[11];    // the head's place, the route's length, the two pads
layout(location = 11) flat out uvec4 route_box[3]; // a signal a component: where its head's light can fall; the
                                                  // last: how many of the slots are in use

// The tables' places have one decimal: kept in tenths they come back as written.
uint tenths(vec2 at) {
    uvec2 v = uvec2(round((at + 1024.0) * 10.0));
    return v.x | (v.y << 16);
}

vec2 route_at(int g, float s) {
    for (int i = ROUTE_FIRST[g]; i < ROUTE_FIRST[g + 1] - 1; i++) {
        float l = distance(ROUTE[i], ROUTE[i + 1]);
        if (s <= l) return mix(ROUTE[i], ROUTE[i + 1], s / max(l, 0.01));
        s -= l;
    }
    return ROUTE[ROUTE_FIRST[g + 1] - 1];
}

void main() {
    uint used = 0u;
    for (int i = 0; i < 11; i++) {
        vec4 pulse = f.own[5 + i];
        if (pulse.z > 0.0) used = uint(i + 1);
        int g = int(pulse.x);
        float back = pulse.w < 0.0 ? -1.0 : 1.0;
        float long_ = ROUTE_LONG[g], head = pulse.y * long_;
        route[i].x = packUnorm2x16((route_at(g, clamp(head - 6.0 * back, 0.0, long_)) + 1024.0) / 4096.0);
        route[i].y = floatBitsToUint(long_);
        uint first = tenths(ROUTE[ROUTE_FIRST[g]]), last = tenths(ROUTE[ROUTE_FIRST[g + 1] - 1]);
        route[i].zw = back > 0.0 ? uvec2(first, last) : uvec2(last, first);
        // nowhere once it has not left yet or is well gone
        float left = back > 0.0 ? head : long_ - head;
        vec4 reach = left < 0.0 || left - long_ > 30.0 ? vec4(3000.0, 3000.0, -1000.0, -1000.0) : ROUTE_BOX[g];
        // rounded outwards: a box too wide only costs a few pixels, whose light from it comes to nothing anyway
        reach = (reach + 1024.0) / 4096.0 * 255.0;
        route_box[i / 4][i % 4] = packUnorm4x8(vec4(floor(reach.xy), ceil(reach.zw)) / 255.0);
    }
    route_box[2].w = used;
    gl_Position = vec4(vec2((gl_VertexIndex << 1) & 2, gl_VertexIndex & 2) * 2.0 - 1.0, 0.0, 1.0);
}
