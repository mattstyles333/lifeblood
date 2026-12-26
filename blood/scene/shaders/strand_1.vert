#version 450
#extension GL_GOOGLE_include_directive : require
#include "strand_shape.glsl"
// A flat ribbon on the page under each thing, wider than it and moved away from the light.
layout(location = 0) out vec4 across; // -1..1, the thing's radius over the ribbon's half width, how strong, half width
layout(location = 1) out vec2 place;

void main() {
    bool twig = gl_VertexIndex >= BRANCHES_FROM;
    int vertex = gl_VertexIndex - (twig ? BRANCHES_FROM : 0);
    int quad = vertex / 6, corner = vertex % 6;
    ivec2 step_ = ivec2[](ivec2(0, 0), ivec2(1, 0), ivec2(0, 1), ivec2(0, 1), ivec2(1, 0), ivec2(1, 1))[corner];
    int rings = twig ? 16 : 120;
    float along = float(quad / 2 + step_.x) / float(rings);
    float u_ = float(quad % 2 + step_.y) - 1.0;
    vec2 p = vec2(-9), side = vec2(0);
    float wide = 0.0;
    float r = 0.0, strength = 1.0, height = 0.0, w = 1.0;
    if (!twig) {
        float u = along * 11.0;
        vec4 d;
        vec4 at = curve(u, d);
        r = at.z * swollen(u);
        side = normalize(vec2(d.y, -d.x));
        p = at.xy;
        height = max(at.w, -0.02);
    } else {
        Grown g = branch_of(gl_InstanceIndex);
        if (g.weight > 0.0) {
            // A round-ended stroke from the root to a little past the tip.
            vec2 t = normalize(g.to.xy - g.from.xy + vec2(1e-5, 0));
            r = max(g.head, g.neck);
            wide = r * 2.2 + 0.020;
            float len = distance(g.from.xy, g.to.xy);
            float s = along * (len + r * 2.2);
            float over = max(s - len, 0.0);
            r = mix(g.neck, r, smoothstep(len - 3.0 * r, len - r, s)) * sqrt(max(1.0 - pow(over / (r * 2.2), 2.0), 0.0));
            side = vec2(t.y, -t.x);
            p = g.from.xy + t * s;
            height = max(g.to.z, 0.0);
            strength = smoothstep(0.0, 0.3, along) * (1.0 - smoothstep(len - r, len + r * 1.4, s)) * (g.kind == float(DONE) ? 0.18 : 1.0);
        }
    }
    w = wide > 0.0 ? wide : min(r * 1.85 + 0.020, r + 0.100);
    vec2 q = p + vec2(0.020, 0.032) + vec2(0.3, 0.5) * height + side * u_ * w;
    across = vec4(u_, r / w, strength, w);
    place = q;
    gl_Position = vec4(clip_at(vec3(q, 0.0)).xy, 0.95, 1.0);
}
