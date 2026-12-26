#version 450
#extension GL_GOOGLE_include_directive : require
#include "strand.glsl"
#include "strand_light.glsl"
// The ribbon as one long strip about its curve: instance 0 its shadow on the wall (by day), 1 itself. Its edge and its
// round are worked out per pixel, so it needs no samples.
layout(location = 0) out vec2 place;
layout(location = 1) out vec4 cross_; // distance from the middle, half width of the face, turn, way along
layout(location = 2) out vec3 way;    // the curve's direction, and 1 for the shadow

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
    gl_Position = shadow && daylight() <= 0.0 ? vec4(2.0, 2.0, 2.0, 1.0) : ndc_at(at);
}
