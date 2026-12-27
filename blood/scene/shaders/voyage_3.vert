#version 450
#extension GL_GOOGLE_include_directive : require
#include "voyage.glsl"

// The pilot's seat: quad 0 the cockpit, 1 the time's counter, 2 what of the cockpit is before the pilot.
layout(location = 0) out vec2 art;          // art pixels of the cockpit, or of the counter
layout(location = 1) flat out int quad;

void main() {
    int id = gl_VertexIndex / 6;
    vec2 c = corner() * 0.5 + 0.5;
    quad = id;
    // The cockpit hangs from the top, 1080 of its 1140 pixels across the window; the rest is room to lean.
    float s = f.screen.x / 1080.0;
    vec2 shift = seat_shift();
    if (id != 1) {
        vec2 from = vec2(0.0), to = f.screen.xy;
        if (id == 2) { // only the corner the seat and the lever are in
            from = vec2(0.0, (1240.0 + shift.y) * s);
            to = vec2((460.0 + shift.x) * s, (1470.0 + shift.y) * s);
        }
        vec2 px = mix(from, to, c);
        art = seat_art(px);
        gl_Position = to_clip(px);
        return;
    }
    if (f.clock.z <= 0.0 || f.digits.x > 65534.0) {
        gl_Position = vec4(0.0);
        return;
    }
    vec2 from = f.clock.xy * f.screen.xy, size = f.clock.zw * f.screen.xy;
    float k = min(size.x / 1036.0, size.y / 360.0);
    vec2 px = from + size * 0.5 + (c - 0.5) * vec2(1060.0, 400.0) * k;
    art = c * vec2(1060.0, 400.0);
    gl_Position = to_clip(px);
}
