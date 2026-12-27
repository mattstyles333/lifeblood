#version 450
#extension GL_GOOGLE_include_directive : require
#include "voyage.glsl"

// The pilot's seat: quad 0 the cockpit, 1 the time's counter, 2 what of the cockpit is before the pilot.
layout(location = 0) out vec2 art;          // art pixels of the cockpit, or of the counter
layout(location = 1) flat out int quad;
// The lights, the same for every pixel: the sun's colour, the world's, the three traced suns' share of it, and the
// art's size on the glass.
layout(location = 2) flat out vec3 sun_colour;
layout(location = 3) flat out vec3 world_colour;
layout(location = 4) flat out vec4 suns_and_scale;

// What the world outside throws back in, by its kind (own[13].y).
vec3 worldlight() {
    int k = int(f.own[13].y + 0.5);
    if (k == 4) return vec3(1.00, 0.62, 0.42);
    if (k == 3) return vec3(0.62, 0.78, 1.00);
    if (k == 1) return vec3(0.78, 0.88, 1.00);
    return vec3(1.00, 0.84, 0.62);
}

void main() {
    int id = gl_VertexIndex / 6;
    vec2 c = corner() * 0.5 + 0.5;
    quad = id;
    // The three suns as they were traced, high right to low left of the window.
    float x = clamp(SUN.x * 1.8, -1.0, 1.0);
    sun_colour = sunlight();
    world_colour = worldlight();
    suns_and_scale = vec4(max(x, 0.0), 1.0 - abs(x), max(-x, 0.0), seat_scale());
    if (id != 1) {
        vec2 from = vec2(0.0), to = f.screen.xy;
        if (id == 2) { // only the corner the seat and the lever are in
            from = vec2(0.0, seat_px(vec2(0.0, 1240.0)).y);
            to = seat_px(vec2(490.0, 1470.0));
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
    // The counter hangs at the cockpit's own height, its housing's top clear of the camera's hole.
    vec2 from = f.clock.xy * f.screen.xy, size = f.clock.zw * f.screen.xy;
    float k = min(size.x / 1036.0, size.y / 360.0);
    vec2 px = vec2(from.x + size.x * 0.5, 0.05 * f.screen.y + 184.0 * k) + (c - 0.5) * vec2(1060.0, 400.0) * k;
    art = c * vec2(1060.0, 400.0);
    gl_Position = to_clip(px);
}
