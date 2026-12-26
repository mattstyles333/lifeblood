#version 450
#extension GL_GOOGLE_include_directive : require
#include "voyage.glsl"

// The sky: quads 0..79 are stars, 80 the sun, 81.. the bodies.
layout(location = 0) out vec2 at;                 // stars and sun: in radii from the centre
layout(location = 1) flat out int quad;

void main() {
    int id = gl_VertexIndex / 6;
    vec2 c = corner(), centre;
    float r;
    if (id < 80) {
        // Few stars, at their own depths: the near ones drift outwards faster, and start again from far.
        float seed = float(id);
        vec2 from = vec2(hash1(seed), hash1(seed + 91.0)) - 0.5;
        float deep = hash1(seed + 37.0);
        float go = fract(hash1(seed + 5.0) + f.screen.z / 3600.0 * floor(2.0 + 7.0 * deep));
        centre = (vec2(0.5) + from * (0.55 + 0.9 * go)) * f.screen.xy - f.mood.zw * vec2(1.0, -1.0) * f.screen.x * 0.02 * deep;
        r = f.screen.x * (0.0011 + 0.0016 * deep * deep) * smoothstep(0.0, 0.08, go);
        r = max(r, 0.001);
    } else if (id == 80) {
        vec3 l = SUN;
        // Left at dawn, right at dusk, high over the day; at night it has gone behind.
        // In a corner, mostly over the edge, where it stands by the hour.
        centre = vec2(0.5 + 0.53 * clamp(l.x * 4.0, -1.0, 1.0), 0.004 + 0.016 * (1.0 - clamp(l.y, 0.0, 1.0))) * f.screen.xy;
        r = f.screen.x * 0.46;
    } else {
        vec4 b = f.own[(id - 81) * 2], m = f.own[(id - 81) * 2 + 1];
        centre = b.xy;
        r = b.z * (m.z > 0.5 ? 2.35 : 1.14);
    }
    at = c * vec2(1.0, -1.0);
    quad = id;
    gl_Position = to_clip(centre + c * r);
}
