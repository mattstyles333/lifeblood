#version 450
#extension GL_GOOGLE_include_directive : require
#include "voyage.glsl"

// The time: a quad for each of the four figures, the top row first so the lower one's block lies over its shadow, and
// two for the little moons of the colon. In a wide, low box one row; in a squarer one hours over minutes.
layout(location = 0) out vec2 at;          // in the figure's cell, its pixels; for a colon moon, in radii
layout(location = 1) flat out int quad;
layout(location = 2) flat out vec4 place;  // screen pixels a cell pixel, across and down; a colon moon's centre

const vec2 CELLS = vec2(448.0, 384.0);
// The middle of a figure's block in its cell, and its width and height there.
const vec2 MIDDLE = vec2(228.0, 190.0), BLOCK = vec2(316.0, 346.0);

void main() {
    int id = gl_VertexIndex / 6;
    vec2 c = corner() * 0.5 + 0.5;
    vec2 from = f.clock.xy * f.screen.xy, size = f.clock.zw * f.screen.xy;
    bool stacked = size.x < 1.9 * size.y;
    vec2 slot = stacked ? size * vec2(0.5, 0.5) : size * vec2(0.235, 1.0);
    vec2 s = slot / (BLOCK * (stacked ? vec2(1.04, 1.01) : vec2(1.0, 1.02)));
    // Figures may be a little wider or narrower than they were cut, never more.
    float one = min(s.x, s.y);
    s = vec2(min(s.x, one * 1.45), min(s.y, one * 1.12));
    quad = id;
    if (f.clock.z <= 0.0 || f.digits.x > 65534.0) {
        gl_Position = vec4(0.0);
        return;
    }
    if (id < 4) {
        vec2 middle = from + (stacked ? slot * (vec2(float(id % 2), float(id / 2)) + 0.5)
            : vec2(slot.x * (float(id) + 0.5) + (id > 1 ? size.x - slot.x * 4.0 : 0.0), slot.y * 0.5));
        at = c * CELLS;
        place = vec4(s, 0.0, 0.0);
        gl_Position = to_clip(middle + (at - MIDDLE) * s);
    } else {
        // The colon: between the hours and the minutes.
        float which = float(id - 4);
        float r = stacked ? size.x * 0.030 : slot.x * 0.11;
        vec2 centre = from + (stacked ? vec2(size.x * 0.5, size.y * (0.19 + 0.115 * which)) : vec2(size.x * 0.5, size.y * (0.34 + 0.30 * which)));
        at = (c * 2.0 - 1.0) * 1.1;
        place = vec4(centre, r, which);
        gl_Position = to_clip(centre + at * r);
        at.y = -at.y;
    }
}
