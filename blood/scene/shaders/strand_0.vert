#version 450
#extension GL_GOOGLE_include_directive : require
#include "strand.glsl"
// The whole window, and where the beads are inside the strand: one for each thing at work, while Home is up.
layout(location = 0) out vec2 place;
layout(location = 1) flat out vec4 bead[BEADS]; // x, y, radius, how strong

void main() {
    vec2 corner = vec2((gl_VertexIndex << 1) & 2, gl_VertexIndex & 2);
    place = vec2(corner.x, corner.y * HIGH);
    gl_Position = vec4(2.0 * corner.x - 1.0, 1.0 - 2.0 * corner.y, 0.999, 1.0);
    int n = 0;
    for (int i = 0; i < BEADS; i++) bead[i] = vec4(0);
    for (int i = 0; i < MARKS && n < BEADS; i++) {
        float w = f.kinds[i].y * f.views.x;
        if (int(f.kinds[i].x + 0.5) != WORKING || w <= 0.01) continue;
        // Down the upper run, from the top of the window to where it pours into him.
        float t = fract(TIME * 0.045 + 0.55 - float(n) * 0.145);
        float u = 0.55 + 1.55 * t;
        int k = int(u);
        vec3 a, b, c;
        strand_piece(k, a, b, c);
        float s = u - float(k), v = 1.0 - s;
        vec2 at = v * v * a.xy + 2.0 * v * s * b.xy + s * s * c.xy;
        vec2 along = normalize(v * (b.xy - a.xy) + s * (c.xy - b.xy));
        float r = v * v * a.z + 2.0 * v * s * b.z + s * s * c.z;
        float side = (n & 1) == 0 ? -0.20 : 0.24;
        float size = 0.030 * smoothstep(0.0, 0.10, t) * smoothstep(1.0, 0.88, t);
        bead[n++] = vec4(at + vec2(along.y, -along.x) * r * side, size, clamp(w, 0.0, 1.0));
    }
}
