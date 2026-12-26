#version 450
#extension GL_GOOGLE_include_directive : require
#include "strand_shape.glsl"
// The strand, or (one instance a mark) its branch. Only the half that faces the eye.
layout(location = 0) out vec3 place;
layout(location = 1) out vec3 normal;
layout(location = 2) out vec4 skin; // along (widths), around, kind of thing, how pale

void main() {
    int thing = gl_VertexIndex >= BRANCHES_FROM ? 1 : 0;
    int vertex = gl_VertexIndex - (thing == 1 ? BRANCHES_FROM : 0);
    int quad = vertex / 6, corner = vertex % 6;
    ivec2 step_ = ivec2[](ivec2(0, 0), ivec2(1, 0), ivec2(0, 1), ivec2(0, 1), ivec2(1, 0), ivec2(1, 1))[corner];
    int rings = thing == 0 ? RINGS : TWIG_RINGS;
    int round_of = thing == 0 ? ROUND : TWIG_ROUND;
    float along = float(quad / round_of + step_.x) / float(rings);
    float angle = (float(quad % round_of + step_.y) / float(round_of) - 0.5) * 3.5;
    vec3 p, n;
    float what = 0.0, pale = 0.0, s = 0.0;
    if (thing == 0) {
        float u = along * 11.0;
        vec4 d, d2;
        vec4 at = curve(u, d);
        float r = at.z * swollen(u);
        vec4 next = curve(u + 0.04, d2);
        float slope = (next.z * swollen(u + 0.04) - r) / max(distance(next.xy, at.xy), 1e-4);
        vec3 t = normalize(vec3(d.x, d.y, d.w));
        vec3 side = normalize(vec3(t.y, -t.x, 0.0));
        vec3 up = normalize(cross(side, t));
        if (up.z < 0.0) up = -up;
        vec3 ring = side * sin(angle) + up * cos(angle);
        p = vec3(at.xy, at.w) + r * vec3(ring.xy, ring.z * FLAT);
        n = normalize(vec3(ring.xy, ring.z / FLAT) - t * clamp(slope, -0.9, 0.9));
        s = u * 0.19;
    } else {
        Grown g = branch_of(gl_InstanceIndex);
        if (g.weight <= 0.001) { gl_Position = vec4(0, 0, 2, 1); place = vec3(0); normal = vec3(0, 0, 1); skin = vec4(0); return; }
        float k = 1.0 - pow(1.0 - along, 1.7);
        vec3 a = mix(g.from, g.bend, k), b = mix(g.bend, g.to, k), at = mix(a, b, k);
        s = k * g.len;
        float r = thick(g, s);
        float slope = (thick(g, s + 0.004) - thick(g, max(s - 0.004, 0.0))) / 0.008;
        vec3 t = normalize(b - a + vec3(1e-5, 0, 0));
        vec3 side = normalize(vec3(t.y, -t.x, 0.0));
        vec3 up = normalize(cross(side, t));
        if (up.z < 0.0) up = -up;
        vec3 ring = side * sin(angle) + up * cos(angle);
        p = at + r * vec3(ring.xy, ring.z * FLAT * 0.85);
        n = normalize(vec3(ring.xy, ring.z / FLAT) - t * clamp(slope, -3.0, 3.0));
        // Where it leaves the strand its surface turns into the strand's, so there is no seam.
        vec4 d;
        float u = level(p.y);
        vec4 m = curve(u, d);
        float mr = m.z * swollen(u);
        vec2 t2 = normalize(d.xy);
        vec2 across = vec2(t2.y, -t2.x);
        float off = dot(p.xy - m.xy, across);
        float out_ = length(vec2(off, (p.z - m.w) / FLAT)) - mr;
        float join = 1.0 - smoothstep(-0.004, 0.030, out_);
        float z = sqrt(max(mr * mr - off * off, mr * mr * 0.04));
        n = normalize(mix(n, normalize(vec3(across * off, z / FLAT)), join));
        what = 1.0;
        pale = g.kind == float(DONE) ? 0.50 : 0.0;
        // The liquid's folds are the strand's own, so they run on from it into the knot without a line.
        s = u * 0.19;
        angle = atan(off / max(z, 1e-4));
    }
    place = p;
    normal = n;
    skin = vec4(s, angle, what, pale);
    gl_Position = clip_at(p);
}
