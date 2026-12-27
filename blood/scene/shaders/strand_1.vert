#version 450
#extension GL_GOOGLE_include_directive : require
#include "strand.glsl"
#include "strand_light.glsl"
// The ribbon as one long strip about its curve: instance 0 its shadow on the wall (by day), 1 itself. Its edge and its
// round are worked out per pixel, so it needs no samples.
layout(location = 0) out vec2 place;
layout(location = 1) out vec4 cross_; // distance from the middle, half width of the face, turn, way along
layout(location = 2) out vec3 way;    // the curve's direction, and 1 for the shadow
// What changes only along the ribbon, smooth enough for its 64 points to a piece (strand_1.frag).
layout(location = 3) out vec4 along;  // the pour's swell, its ripple, the run of the light, the turn's cosine
layout(location = 4) out vec4 runs;   // the three lamps' runs, the turn's sine
layout(location = 5) out vec3 thread_at;
layout(location = 6) out vec3 thread_on;
layout(location = 7) out vec2 rim_on;

const int STEPS = 64;

void main() {
    int i = gl_VertexIndex / 2, side_ = gl_VertexIndex & 1;
    int k = min(i / STEPS, PIECES - 1);
    float t = float(i - k * STEPS) / float(STEPS);
    vec4 d, dd, p = strand_at(k, t, d, dd);
    float speed = max(length(d.xy), 1e-4);
    vec2 tangent = d.xy / speed, out_ = vec2(-tangent.y, tangent.x);
    bool shadow = gl_InstanceIndex == 0;
    // His weight presses the shelf in a little.
    float near_x = (p.x - HIS_X) / 0.085, near_y = (p.y - HIS_FEET * HIGH - p.z) / 0.09;
    p.y += 0.007 * HIS_ROOM * step(0.5, HIS_KIND) * exp(-near_x * near_x - near_y * near_y) * f.views.x;
    float c = cos(p.w), s = sin(p.w);
    float wide = sqrt(p.z * p.z * c * c + 0.0784 * p.z * p.z * s * s);
    // Never wider than the bend can carry, on the inside of it.
    float bend = (d.x * dd.y - d.y * dd.x) / (speed * speed * speed);
    float side = side_ == 0 ? -1.0 : 1.0;
    float reach = wide + (shadow ? 0.055 : 2.5 * PIXEL);
    if (side * bend > 0.0) reach = min(reach, 0.92 / abs(bend));
    vec2 at = p.xy + out_ * side * reach;
    if (shadow) at += vec2(-0.050, 0.062);
    place = at;
    cross_ = vec4(side * reach, p.z, p.w, float(k) + t);
    way = vec3(tangent, shadow ? 1.0 : 0.0);
    float at_s = float(k) + t, now = TIME;
    along = vec4(sin(at_s * 4.3 + 1.3 * sin(at_s * 2.1) - now * 0.45), cos(at_s * 6.0 - now * 0.5),
        0.5 + 0.5 * sin(at_s * 2.6 - now * 0.22 + 1.7 * sin(at_s * 1.1 + 0.8)), cos(p.w));
    for (int l = 0; l < 3; l++) {
        float phase = at_s * (4.3 + 1.1 * float(l)) + float(l) * 2.3;
        runs[l] = 0.5 + 0.5 * sin(phase - now * 0.30 + 1.9 * sin(phase * 0.43 + 1.0)); // eased in the pixel: the ends are sharp
        float fi = float(l);
        thread_at[l] = -0.62 + 0.55 * fi + 0.12 * sin(at_s * 2.2 + fi * 2.0);
        thread_on[l] = smoothstep(0.30, 0.95, 0.5 + 0.5 * sin(at_s * (2.3 + 0.7 * fi) + fi * 4.1 - now * 0.2));
    }
    runs.w = sin(p.w);
    for (int i = 0; i < 2; i++) {
        float e = float(2 * i - 1);
        rim_on[i] = smoothstep(0.20, 0.85, 0.5 + 0.5 * sin(at_s * 3.1 + e * 1.9 - now * 0.26 + sin(at_s * 6.3)));
    }
    gl_Position = shadow && daylight() <= 0.0 ? vec4(2.0, 2.0, 2.0, 1.0) : ndc_at(at);
}
