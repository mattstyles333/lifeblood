#version 450
#extension GL_GOOGLE_include_directive : require
#include "signal.glsl"
// For each pulse, its trail as a row of beads that stay where they are lit, then the head. `PULSE_SPRITES` in gpu.h is one more than `BEADS`.
const int BEADS = 64;
layout(location = 0) out vec2 corner;
layout(location = 1) out vec3 colour;
layout(location = 2) out vec4 shape; // core radius as a part of the sprite, softness, halo, white heat
void main() {
    Pulse p = f.pulses[gl_InstanceIndex / (BEADS + 1)];
    int bead = gl_InstanceIndex % (BEADS + 1);
    bool head = bead == BEADS;
    float step_length = p.trail / float(BEADS);
    float s = head ? p.head : (floor(p.head / step_length) - float(bead)) * step_length;
    vec2 at_rest = p.from + p.way * s + vec2(-p.way.y, p.way.x) * sway(p, s);
    float ring;
    vec3 at = lifted(at_rest, ring) + vec3(0.0, 0.06, 0.0);
    float d = max((f.clip * vec4(at, 1.0)).w, 0.6);
    float soft = blur(d) * 0.55;
    corner = vec2(gl_VertexIndex & 1, gl_VertexIndex >> 1) * 2.0 - 1.0;

    float light, size;
    if (head) {
        float core = max(f.pixels * 0.075 * pow(d, -0.80) * 1.30, 4.0) + soft;
        size = core * 13.0;
        light = p.head_power * p.power;
        shape = vec4(1.0 / 13.0, 0.0, 1.0, 1.0);
    } else {
        float sharp = f.pixels * 0.042 / d;
        float least = max(sharp, 1.7);
        float core = length(vec2(least, soft));
        float behind = p.head - s;
        light = trail_light(p, behind) * p.power * step(0.0, s) * smoothstep(0.0, 1.5, s) * step(s, p.len);
        light *= mix(1.0, 0.55, smoothstep(2.0, 9.0, soft)) * mix(1.0, sharp / least, 0.5);
        // Every third bead carries the glow of the three.
        bool glows = int(floor(s / step_length + 0.5)) % 3 == 0;
        float wide = glows ? max(f.pixels * 1.15 / d, core * 3.0) : core * 1.7 + 0.8;
        size = wide;
        shape = vec4(core / size, smoothstep(1.0, 5.0, soft), glows ? 0.32 : 0.0, 0.45 * light);
    }
    light *= mix(seen(at), 1.0, head ? 0.8 : 0.35);
    colour = f.accent * light * (head ? 1.0 : 1.9);
    if (light < 0.004) size = 0.0;
    vec4 centre = f.clip * vec4(at, 1.0);
    // `pixels` is the pixels a unit covers at distance 1, and clip[1] holds the matching scale of the camera.
    float tall = length(vec3(f.clip[0][1], f.clip[1][1], f.clip[2][1])), wide = length(vec3(f.clip[0][0], f.clip[1][0], f.clip[2][0]));
    centre.xy += corner * size * vec2(wide, tall) / f.pixels * centre.w;
    gl_Position = centre;
}
