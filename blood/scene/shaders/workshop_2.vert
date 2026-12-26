#version 450
#extension GL_GOOGLE_include_directive : require
#include "workshop.glsl"
layout(location = 0) out vec2 pixel;
layout(location = 1) flat out int quad;

const vec2 CORNER[6] = vec2[](vec2(0, 0), vec2(1, 0), vec2(1, 1), vec2(0, 0), vec2(1, 1), vec2(0, 1));

// Quad 0: the pet's contact shadow. Quad 1: the time.
void main() {
    quad = gl_VertexIndex / 6;
    vec2 at = CORNER[gl_VertexIndex % 6];
    vec2 from, size;
    float z;
    vec2 moved = vec2(0.0);
    if (quad == 0) {
        float h = f.own[7].y * f.screen.y;
        size = vec2(h * 1.15, h * 0.22);
        from = vec2(f.own[6].z * f.screen.x - size.x * 0.5, f.own[7].x * f.screen.y - size.y * 0.55);
        z = 0.02;
        if (f.own[6].w < 0.01) size = vec2(0.0);
    } else {
        size = f.clock.zw * f.screen.xy;
        from = f.clock.xy * f.screen.xy - size * vec2(0.08, 0.22);
        size *= vec2(1.20, 1.56);
        // Only where it is drawn moves; the digits are worked out from where it stands.
        moved = vec2(home_off().x, -home_off().y) * f.screen.x;
        z = 0.3; // in front: nothing on the ledge may cover a figure
    }
    pixel = from + at * size;
    vec2 to = pixel + moved;
    vec2 ndc = vec2(to.x / f.screen.x, 1.0 - to.y / f.screen.y) * 2.0 - 1.0;
    gl_Position = vec4(ndc, (1.2 - z) / 2.4, 1.0);
}
