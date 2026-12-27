#version 450
#extension GL_GOOGLE_include_directive : require
#include "voyage.glsl"

// The ships: quads 0..4 are escorts, 5 the one peeling off, 6 our own behind its pilot and 7 what
// of it is before them (drawn over the pet).
layout(location = 0) out vec2 at;          // model units from the ship's middle, y up
layout(location = 1) flat out vec4 pose;   // yaw, pitch, roll, pixels a unit
layout(location = 2) flat out int quad;

const vec2 FORM[5] = vec2[](vec2(-1.60, -0.80), vec2(-2.25, -1.20), vec2(-1.20, -1.30), vec2(-1.75, -1.60), vec2(-1.85, 0.55));

void main() {
    int id = gl_VertexIndex / 6;
    int which = min(id, 6); // 7 is our own again
    vec2 centre = SHIP.xy;
    float unit = SHIP.z, yaw = -0.60 - 0.12 * f.mood.x, roll = SHIP.w;
    if (which < 6) {
        unit = SHIP.z * 0.26;
        yaw = -0.55;
        float t = f.screen.z, n = float(id);
        centre = SHIP.xy + FORM[id % 5] * SHIP.z * 0.86 + vec2(sin(t * 0.69988 + n * 2.1), sin(t * 0.90059 + n * 1.3)) * SHIP.z * 0.06;
        roll = SHIP.w * 0.7 + 0.04 * sin(t * 0.60039 + n);
        centre.x = max(centre.x, unit * 1.8); // the formation never leaves the picture
        // A working mark's box is words. On Home they are the one line that counts the agents, and the escorts fly in a
        // loose group just over it; elsewhere each row has its own, just before the words, or after them.
        int found = 0;
        bool gathered = f.views.x > 0.5;
        for (int i = 0; i < int(f.counts.x + 0.5) && id < 5; i++) {
            if (f.kinds[i].x != 2.0 || f.boxes[i].z <= 0.0) continue;
            if (!gathered && found++ != id) continue;
            found = 5;
            vec4 box = f.boxes[i] * f.screen.xyxy;
            float middle = box.y + box.w * 0.5, across;
            if (gathered) {
                unit = f.screen.x * 0.034;
                across = box.x + unit * (1.9 + 3.4 * float(id % 3));
                middle = box.y - unit * (1.3 + 1.7 * float(id / 3) + 1.2 * float(id % 3 == 1));
            } else {
                unit = clamp(box.w * 0.62, f.screen.x * 0.030, f.screen.x * 0.045);
                float before = box.x - unit * 2.0;
                across = before > unit * 2.2 ? before : box.x + box.z + unit * 2.6;
                // A narrow box is a column of marks beside the words: the escort stays inside it.
                if (box.z < f.screen.x * 0.20) {
                    unit = min(unit, box.z * 0.40);
                    across = box.x + box.z * 0.5;
                }
            }
            centre = vec2(across, middle) + vec2(0.0, sin(t * 0.90059 + n * 1.3)) * unit * 0.1;
            unit *= smoothstep(0.0, 1.0, f.kinds[i].y);
            break;
        }
        // Never over the figures: at large text they reach down to where the formation flies.
        if (found <= id && f.clock.w > 0.0) centre.y = max(centre.y, (f.clock.y + f.clock.w) * f.screen.y + unit * 1.3);
        if (id == 5) {
            float k = f.own[12].x;
            centre = SHIP.xy + FORM[1] * SHIP.z * 0.86 + vec2(-k * k * 1.2, -k * k * 2.6 - k * 0.3) * f.screen.x * 0.5;
            yaw = -0.55 + k * 1.2;
            roll = -0.7 * k;
        }
    }
    vec2 c = corner();
    float reach = 1.9;
    at = c * vec2(1.0, -1.0) * reach;
    pose = vec4(yaw, 0.22, roll, unit);
    quad = id;
    gl_Position = to_clip(centre + c * reach * unit);
}
