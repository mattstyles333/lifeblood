#version 450
#extension GL_GOOGLE_include_directive : require
#include "strand_shape.glsl"
// The field, tile by tile: a tile says which pieces come near it, and one with none is not drawn at all.
layout(location = 0) out vec2 place;
layout(location = 1) flat out uint near;

bool touches(vec2 lo, vec2 hi, vec2 a, vec2 b) { return all(lessThan(a, hi)) && all(greaterThan(b, lo)); }

void main() {
    vec2 corner = vec2[](vec2(0, 0), vec2(1, 0), vec2(0, 1), vec2(0, 1), vec2(1, 0), vec2(1, 1))[gl_VertexIndex];
    ivec2 tile = ivec2(gl_InstanceIndex % TILES.x, gl_InstanceIndex / TILES.x);
    vec2 size = vec2(1.0, HIGH) / vec2(TILES);
    vec2 lo = vec2(tile) * size, hi = lo + size;
    uint mask = 0u;
    for (int k = 0; k < PIECES; k++) {
        vec3 a, b, c;
        strand_piece(k, a, b, c);
        float reach = max(a.z, max(b.z, c.z)) + OUTSIDE;
        if (touches(lo, hi, min(a.xy, min(b.xy, c.xy)) - reach, max(a.xy, max(b.xy, c.xy)) + reach)) mask |= 1u << k;
    }
    for (int i = 0; i < MARKS; i++) {
        Arm g = arm_of(i);
        if (g.there == 0.0) continue;
        float reach = max(g.root, g.head) + OUTSIDE;
        if (touches(lo, hi, min(g.from, min(g.bend, g.to)) - reach, max(g.from, max(g.bend, g.to)) + reach)) mask |= 1u << (PIECES + i);
    }
    if (f.own[10].z > 0.01) {
        vec2 centre, half_;
        swell_of(centre, half_);
        if (touches(lo, hi, centre - half_ - OUTSIDE, centre + half_ + OUTSIDE)) mask |= 1u << SWELL;
    }
    vec3 end_ = bulb();
    if (end_.z > 0.0 && touches(lo, hi, end_.xy - end_.z - OUTSIDE, end_.xy + end_.z + OUTSIDE)) mask |= 1u << BULB;
    near = mask;
    place = lo + corner * size;
    gl_Position = mask == 0u ? vec4(2.0, 2.0, 2.0, 1.0) : ndc_at(place);
}
