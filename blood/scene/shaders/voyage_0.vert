#version 450
#extension GL_GOOGLE_include_directive : require
#include "voyage.glsl"

// The sky: quads 0..79 are stars, 80 the sun, 81..86 the bodies, 87..91 the little moons of the road ahead.
layout(location = 0) out vec2 at;                 // in radii from the centre, y up
layout(location = 1) flat out int quad;
layout(location = 2) flat out vec4 ball;          // a road moon: centre, radius, presence
// What a body's every pixel would work out again: the way to its sun, the sun's colour, its ring's axis, its lean.
layout(location = 3) flat out vec3 body_key;
layout(location = 4) flat out vec3 body_sun;
layout(location = 5) flat out vec3 body_axis;
layout(location = 6) flat out vec2 body_lean;

void main() {
    int id = gl_VertexIndex / 6;
    vec2 c = corner(), centre;
    float r;
    vec2 wide = vec2(1.0); // the quad's sides in r, where they differ
    ball = vec4(0.0);
    body_key = vec3(0.0); body_sun = vec3(0.0); body_axis = vec3(0.0); body_lean = vec2(0.0);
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
            centre = seat_px(vec2(790.0 - 90.0 * clamp(-SUN.x * 3.0, 0.0, 1.0), 590.0));
            r = f.screen.x * 0.34;
        }
    } else if (id < 87) {
        vec4 b = f.own[(id - 81) * 2], m = f.own[(id - 81) * 2 + 1];
        centre = b.xy;
        r = b.z * 1.14;
        bool great = b.z > f.screen.x * 0.5;
        // One sun for all of them. A coming world shows more of its day, so that it reads small.
        body_key = key(m.z < -0.5 ? 0.56 : great ? 0.42 : 0.36);
        body_sun = mix(vec3(1.0, 0.94, 0.86), sunlight(), great ? 0.45 : 0.3);
        // The ring's plane, leaning; we look at it nearly edge on.
        body_axis = normalize(vec3(sin(m.y), cos(m.y), -0.45));
        body_lean = vec2(cos(m.y * 0.8), sin(m.y * 0.8));
        if (m.z > 0.5) {
            // Just round the leaning ring (radius 1.96, its plane's axis as voyage_0.frag has it), the great world's
            // drawn a little high: its box is far lower than a square round the planet.
            vec2 half_ = 1.97 * sqrt(max(1.0 - body_axis.xy * body_axis.xy, 0.0));
            half_.y += 0.076;
            wide = max(half_, 1.14) / 1.14;
        }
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
    gl_Position = to_clip(centre + c * r * wide);
}
