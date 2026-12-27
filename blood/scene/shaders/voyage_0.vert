#version 450
#extension GL_GOOGLE_include_directive : require
#include "voyage.glsl"

// The sky: quads 0..79 are stars, 80 the sun, 81..86 the bodies, 87..91 the little moons of the road ahead.
layout(location = 0) out vec2 at;                 // in radii from the centre, y up
layout(location = 1) flat out int quad;
layout(location = 2) flat out vec4 ball;          // a road moon: centre, radius, presence

void main() {
    int id = gl_VertexIndex / 6;
    vec2 c = corner(), centre;
    float r;
    ball = vec4(0.0);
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
        // In a corner, mostly over the edge, on the side it stands by the hour.
        float side = clamp(SUN.x * 5.0, -1.0, 1.0);
        centre = vec2(0.5 + 0.56 * side, 0.0) * f.screen.xy + vec2(0.0, -f.screen.x * (0.01 + 0.30 * (1.0 - abs(side)) + 0.05 * step(side, 0.0)));
        r = f.screen.x * 0.64;
        // From the pilot's seat it stands in the window, high on the side the console's shadows say.
        if (f.own[13].x > 0.5) {
            float s = f.screen.x / 1080.0;
            centre = (vec2(790.0 - 90.0 * clamp(-SUN.x * 3.0, 0.0, 1.0), 590.0) - vec2(30.0, 0.0) + seat_shift()) * s;
            r = f.screen.x * 0.34;
        }
    } else if (id < 87) {
        vec4 b = f.own[(id - 81) * 2], m = f.own[(id - 81) * 2 + 1];
        centre = b.xy;
        r = b.z * (m.z > 0.5 ? 2.36 : 1.14);
    } else {
        // From under the ship's tail, swinging out and down to the first coming world.
        float k = (float(id - 87) + 0.8) / 5.6;
        vec2 a = SHIP.xy + vec2(-0.55, 0.62) * SHIP.z, b = f.own[12].zw;
        vec2 bend = vec2(min(a.x, b.x) - f.screen.x * 0.10, mix(a.y, b.y, 0.62));
        centre = mix(mix(a, bend, k), mix(bend, b, k), k);
        r = f.screen.x * (0.004 + 0.022 * k * k);
        ball = vec4(centre, r, f.own[13].w);
        r *= 1.1;
    }
    at = c * vec2(1.0, -1.0);
    quad = id;
    gl_Position = to_clip(centre + c * r);
}
