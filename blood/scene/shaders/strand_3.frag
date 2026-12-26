#version 450
#extension GL_GOOGLE_include_directive : require
precision highp float;
precision highp int;
#include "stage.glsl"
#include "bedside.glsl"
// Strand at the bedside: the ribbon comes in from the left and curls into a hammock under the sleeping pet. Lengths are
// parts of his height, from the middle of his feet, y down.

const vec3 SILK = vec3(0.30, 0.030, 0.026);
const vec3 SHADE = vec3(0.070, 0.006, 0.006);
const vec3 SHINE = vec3(0.74, 0.30, 0.24);

mat2 turn(float a) { return mat2(cos(a), sin(a), -sin(a), cos(a)); }

// Signed distance to an ellipse, near enough.
float oval(vec2 p, vec2 r) {
    float k = length(p / r);
    return (k - 1.0) * min(r.x, r.y);
}

float fill(float d, float px) { return clamp(0.5 - d / px, 0.0, 1.0); }

// The tail's middle line: y at x, from the far left up to the bowl.
float tail_y(float x) {
    float t = clamp((x + 2.15) / 2.15, 0.0, 1.0);
    return -0.02 - 0.20 * (1.0 - smoothstep(0.0, 0.55, t)) + 0.19 * sin(3.14159 * smoothstep(0.12, 0.92, t));
}

void main() {
    vec2 px = gl_FragCoord.xy;
    vec2 p = (px - ANCHOR) / TALL;
    float e = 1.0 / TALL;
    // The bowl: a wide oval, tipped a little, its mouth facing up and towards us.
    vec2 q = turn(0.20) * (p - vec2(-0.02, -0.47));
    float outer = oval(q, vec2(0.95, 0.75));
    vec2 qi = turn(0.20) * (p - vec2(0.02, -0.53));
    float mouth = oval(qi, vec2(0.78, 0.60));
    vec4 c = vec4(0.0, 0.0, 0.0, layer == 0 ? 1.0 : 0.0);
    if (layer == 0) {
        // Behind him: the inside of the far wall and its rim.
        float in_bowl = fill(outer, e);
        float wall = clamp(-mouth / 0.5, 0.0, 1.0);
        vec3 inside = mix(SILK * 0.62, SHADE * 0.5, smoothstep(0.0, 0.75, wall));
        inside *= 0.55 + 0.45 * smoothstep(0.7, -0.9, q.y + q.x * 0.4);
        lay(c, inside, in_bowl);
        // The band of the rim between the two ovals.
        float band = in_bowl * (1.0 - fill(mouth, e));
        float lit = smoothstep(0.55, -0.6, q.y);
        lay(c, mix(SHADE, SILK * 0.95, 0.25 + 0.75 * lit), band);
        c.rgb += SHINE * bump(outer + 0.012, 0.011) * (0.20 + 0.80 * smoothstep(-0.3, 0.8, q.x));
        c.rgb += SHINE * 0.45 * bump(mouth + 0.006, 0.008) * smoothstep(-0.8, 0.3, -q.x + 0.2);
    } else {
        pet_dim(px, 0.42, 0.52, c);
        // The near wall of the bowl, over his feet.
        vec2 ql = turn(0.14) * (p - vec2(-0.04, -0.72));
        float lip = oval(ql, vec2(0.93, 0.70));
        float near = fill(outer, e) * (1.0 - fill(lip, e)) * smoothstep(-0.42, -0.24, p.y);
        float down = clamp(lip / 0.45, 0.0, 1.0);
        vec3 silk = mix(SILK * 1.05, SHADE, smoothstep(0.0, 1.0, down));
        silk *= 0.70 + 0.30 * smoothstep(-0.9, 0.6, p.x);
        lay(c, silk, near);
        c.rgb += SHINE * near * bump(lip - 0.018, 0.012) * (0.45 + 0.55 * bump(p.x - 0.55, 0.40));
        // The tail, a flat ribbon that turns over once on its way.
        float t = clamp((p.x + 2.15) / 2.15, 0.0, 1.0);
        float half_wide = 0.070 + 0.12 * abs(cos(3.14159 * (t * 0.9 + 0.08)));
        float across = (p.y - tail_y(p.x)) / half_wide;
        float on = fill((abs(across) - 1.0) * half_wide, e * 1.5) * smoothstep(-2.15, -1.55, p.x)
            * (1.0 - smoothstep(-0.10, 0.22, p.x));
        vec3 flat_side = mix(SILK * 1.1, SHADE, smoothstep(-0.2, 1.0, across));
        flat_side *= 0.55 + 0.45 * bump(t - 0.38, 0.22) + 0.35 * bump(t - 0.80, 0.25);
        lay(c, flat_side, on);
        c.rgb += SHINE * 0.8 * on * bump(across + 0.82, 0.14) * (0.3 + 0.7 * bump(t - 0.45, 0.25));
    }
    colour = c;
}
