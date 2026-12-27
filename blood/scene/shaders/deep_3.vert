#version 450
#extension GL_GOOGLE_include_directive : require
#include "deep.glsl"

// Marine snow at its own depths (first six vertices), and by day the light from above (the next six).
layout(location = 0) out vec4 v_at; // within the flake -1..1, brightness, 1 for the light

const vec2 CORNER[6] = vec2[6](vec2(-1, -1), vec2(1, -1), vec2(-1, 1), vec2(-1, 1), vec2(1, -1), vec2(1, 1));

void main() {
    vec2 c = CORNER[gl_VertexIndex % 6];
    if (gl_VertexIndex >= 6) {
        v_at = vec4(c, 0.0, 1.0);
        // Only as far down as there is light: below, it would add nothing. By day the column ends at 0.66 of the window,
        // by night the beam above the time (`deep_3.frag`). The stages are drawn y up.
        float low = f.clock.z > 0.0 ? max(min(f.clock.y - 0.015, 0.44), 0.001) : 0.44;
        float ends = f.own[3].y > 0.0 ? 0.66 : low;
        gl_Position = vec4(c.x, c.y > 0.0 ? 1.0 : 1.0 - 2.0 * ends, 0.5, 1.0);
        return;
    }
    float id = float(gl_InstanceIndex);
    float h1 = hash(id), h2 = hash(id + 311.0), h3 = hash(id + 733.0), h4 = hash(id + 1021.0);
    float t = f.own[2].x;
    float z = mix(-0.9, 1.25, h3 * h3);
    // The water that carries the tentacles carries these.
    float x = (fract(h1 - t * 0.0035 * (0.6 + h4)) - 0.5) * 0.72 + 0.012 * sin(t * 0.43 + h2 * 9.0) + f.own[3].w * 0.03 * (1.0 + z);
    float y = (fract(h2 - t * 0.0016 * (0.5 + h1)) - 0.5) * 1.25 + 0.008 * sin(t * 0.61 + h1 * 7.0);
    float soft = smoothstep(0.65, 1.2, z);
    float size = (0.0009 + 0.0022 * pow(h4, 5.0)) * (1.0 + soft * 4.0);
    // Brighter where the light falls, up and to the right.
    float lit = 0.20 + 1.3 * exp(-length((vec2(x, y) - vec2(0.19, 0.46)) * vec2(2.6, 1.7)));
    float bright = (0.20 + 0.60 * pow(hash(id + 5.0), 3.0))
 * lit / (1.0 + soft * 9.0) * (0.75 + 0.5 * f.own[3].y);
    vec3 p = vec3(x, y, z) + vec3(c * size, 0.0);
    bright *= smoothstep(-0.34, -0.05, y + 0.1 * h4);
    float kind = 0.0;
    if (gl_InstanceIndex < 12) { // near the eye and far out of focus: large, faint, round
        kind = 0.25;
        size = 0.006 + 0.012 * h4 * h4;
        y = 0.04 + 0.42 * fract(h2 * 7.0 - t * 0.0016 * (0.5 + h1));
        bright = 0.030 + 0.045 * hash(id + 9.0);
        p = vec3(x, y, z) + vec3(c * size, 0.0);
    }
    v_at = vec4(c, bright, kind);
    gl_Position = f.clip * vec4(p, 1.0);
}
