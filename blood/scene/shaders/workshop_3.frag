#version 450
#extension GL_GOOGLE_include_directive : require
precision highp float;
precision highp int;
#include "stage.glsl"
#include "bedside.glsl"
// Workshop at the bedside: only the niche, the lamp and the pet asleep at the bench. Lengths are parts of his height,
// from the middle of his feet, y down.

const vec3 LAMP = vec3(1.00, 0.70, 0.32);
const vec3 WOOD = vec3(0.34, 0.21, 0.11);
const vec3 METAL = vec3(0.30, 0.25, 0.20);
const vec3 CREAM = vec3(0.48, 0.34, 0.20);
const vec3 BUTTON = vec3(0.42, 0.030, 0.018);
const vec2 BULB = vec2(-0.72, -1.085);

float boxed(vec2 p, vec2 half_size, float r) {
    vec2 q = abs(p) - half_size + r;
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}
float limb(vec2 p, vec2 a, vec2 b, float r) {
    vec2 pa = p - a, ab = b - a;
    return length(pa - ab * clamp(dot(pa, ab) / dot(ab, ab), 0.0, 1.0)) - r;
}
float fill(float d, float e) { return clamp(0.5 - d / e, 0.0, 1.0); }

// How much of the lamp's light falls at `p`.
float lit(vec2 p) {
    vec2 d = p - BULB;
    float cone = smoothstep(-0.05, 0.30, d.y) * exp(-sq((d.x - d.y * 0.42) / (0.16 + max(d.y, 0.0) * 0.62)));
    return cone * exp(-dot(d, d) * 0.75) + 0.34 * exp(-dot(d, d) * 2.6);
}

// A solid round thing: darker to its edges, lit from the lamp.
void solid(inout vec4 c, vec2 p, float d, vec3 tone, float round_by, float e) {
    if (d > e) return;
    float edge = clamp(-d / round_by, 0.0, 1.0);
    float side = 0.55 + 0.45 * smoothstep(-0.6, 0.6, dot(normalize(vec2(dFdx(d), dFdy(d)) + 1e-5), normalize(BULB - p)));
    float light = 0.20 + 0.95 * lit(p) + 0.30 * exp(-dot(p - BULB, p - BULB) * 0.55);
    lay(c, tone * light * mix(side, 0.85, edge), fill(d, e));
}

void main() {
    vec2 px = gl_FragCoord.xy;
    vec2 p = (px - ANCHOR) / TALL;
    float e = 1.2 / TALL;
    vec4 c = vec4(0.0, 0.0, 0.0, layer == 0 ? 1.0 : 0.0);
    if (layer == 0) {
        // The niche: its mouth, the back wall the lamp lights, and a faint rim round it.
        float mouth = boxed(p - vec2(-0.02, -0.72), vec2(1.20, 0.74), 0.24);
        float back = fill(mouth, e);
        vec3 wall = vec3(0.020, 0.012, 0.007) + LAMP * vec3(0.30, 0.24, 0.20) * lit(p);
        wall *= smoothstep(0.0, 0.16, -mouth) * 0.75 + 0.25;
        lay(c, wall, back);
        float rim = max(mouth, 0.0);
        c.rgb += vec3(0.115, 0.064, 0.028) * (1.0 - back) * exp(-rim / 0.055) * smoothstep(0.35, -0.15, p.y)
            * (0.55 + 0.45 * smoothstep(1.2, -1.2, p.x));
        c.rgb += vec3(0.11, 0.062, 0.028) * bump(mouth, 0.012) * smoothstep(0.1, -0.4, p.y);
        // The lamp's glow on the floor under the bench.
        c.rgb += vec3(0.16, 0.085, 0.030) * exp(-sq((p.x + 0.25) / 0.85) - sq((p.y - 0.04) / 0.07));
    } else {
        pet_dim(px, 0.18, 0.52, c);
        // The bench and all that stands on it.
        // Legs, then the bench across them.
        solid(c, p, boxed(p - vec2(-0.88, -0.11), vec2(0.15, 0.13), 0.04), METAL * 0.55, 0.12, e);
        solid(c, p, boxed(p - vec2(0.82, -0.11), vec2(0.15, 0.13), 0.04), METAL * 0.45, 0.12, e);
        float bench = boxed(p - vec2(-0.02, -0.31), vec2(1.24, 0.085), 0.08);
        solid(c, p, bench, WOOD, 0.05, e);
        c.rgb += LAMP * 0.20 * fill(bench, e) * bump(p.y + 0.385, 0.012) * (0.25 + lit(p));
        // Bloody's paws on the bench.
        if (f.pet.w > 0.0 && f.who.x < 0.5) {
            solid(c, p, length((p - vec2(-0.40, -0.455)) / vec2(1.0, 0.80)) - 0.140, BUTTON * 1.25, 0.11, e);
            solid(c, p, length((p - vec2(0.40, -0.455)) / vec2(1.0, 0.80)) - 0.140, BUTTON * 0.90, 0.11, e);
        }
        // The lamp: foot, two arms and their joints, the shade and the bulb under it.
        solid(c, p, boxed(p - vec2(-1.00, -0.43), vec2(0.155, 0.045), 0.04), CREAM * 0.8, 0.05, e);
        solid(c, p, limb(p, vec2(-1.01, -0.47), vec2(-1.02, -0.91), 0.024), METAL * 1.2, 0.02, e);
        solid(c, p, limb(p, vec2(-1.02, -0.91), vec2(-0.74, -1.22), 0.026), METAL * 1.2, 0.02, e);
        solid(c, p, length(p - vec2(-1.02, -0.91)) - 0.052, METAL * 1.3, 0.04, e);
        vec2 s = mat2(0.906, -0.423, 0.423, 0.906) * (p - BULB);
        float shade = max(length(s / vec2(1.0, 1.05) - vec2(0.0, -0.005)) - 0.165, s.y - 0.012);
        solid(c, p, min(shade, length(s - vec2(0.0, -0.18)) - 0.055), CREAM * 0.62, 0.07, e);
        float bulb = (length((s - vec2(0.0, 0.016)) / vec2(0.125, 0.038)) - 1.0) * 0.038;
        lay(c, vec3(1.0, 0.84, 0.48), fill(bulb, e));
        c.rgb += LAMP * 0.20 * exp(-max(bulb, 0.0) / 0.045) * (1.0 - fill(bulb, e));
        // The mug, and the button with its cable on the right.
        float handle = abs(length(p - vec2(-0.795, -0.53)) - 0.058) - 0.018;
        solid(c, p, handle, CREAM, 0.018, e);
        solid(c, p, boxed(p - vec2(-0.655, -0.525), vec2(0.108, 0.135), 0.028), CREAM, 0.09, e);
        solid(c, p, boxed(p - vec2(0.83, -0.435), vec2(0.165, 0.050), 0.035), METAL * 0.95, 0.05, e);
        solid(c, p, boxed(p - vec2(0.83, -0.515), vec2(0.108, 0.043), 0.026), BUTTON * 2.2, 0.04, e);
        float drop = clamp((p.x - 0.98) / 0.20, 0.0, 1.0);
        float cable = min(limb(p, vec2(0.98, -0.43), vec2(1.17, -0.40), 0.020),
            min(limb(p, vec2(1.17, -0.40), vec2(1.27, -0.27), 0.020),
                limb(p, vec2(1.27, -0.27), vec2(1.31, 0.02), 0.020)));
        solid(c, p, cable, BUTTON * 1.6, 0.018, e);
    }
    colour = c;
}
