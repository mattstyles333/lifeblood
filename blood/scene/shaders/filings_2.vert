#version 450
#extension GL_GOOGLE_include_directive : require
#include "filings.glsl"

// Slivers on the move at a new minute: each leaves a grain's place in the old figure, drops to the paper, slides along
// a curve like a field line and climbs into its place in the new one. 256 to a figure; `gl_InstanceIndex / 256` is which.
layout(location = 0) out vec3 along; // across the sliver -1..1, along it -1..1, its glint
layout(location = 1) flat out float show;

vec2 place(int digit, int i) {
    vec4 t = texelFetch(baked, ivec2(1080 + i, int(ART_SIZE.y) - 10 + digit), 0);
    return t.rg * CELL_ART;
}

void main() {
    int which = gl_InstanceIndex / 256, i = gl_InstanceIndex % 256;
    float through = f.own[4][which];
    int now = int(f.own[2][which]), before = int(f.own[3][which]);
    vec2 seed = vec2(float(i), float(which) * 17.0 + 3.0);
    float h = hash(seed), k = hash(seed + 5.0), m = hash(seed + 9.0);
    // each at its own time
    float t = clamp((through - 0.08 - 0.30 * h) / 0.58, 0.0, 1.0);
    show = 0.0;
    gl_Position = vec4(2.0, 2.0, 0.0, 1.0);
    if (through >= 1.0 || t <= 0.0 || t >= 1.0 || now > 9) return;
    vec2 from = before > 9 ? vec2(CELL_ART.x * (k - 0.5) * 1.6 + 0.5 * CELL_ART.x, 480.0) : place(before, i);
    vec2 to = place(now, i);
    float foot = 904.0 - CELL_TOP;
    vec2 low0 = vec2(from.x + (k - 0.5) * 90.0, foot + (m - 0.3) * 70.0);
    vec2 low1 = vec2(to.x + (m - 0.5) * 90.0, foot + (k - 0.3) * 70.0);
    float s = t * t * (3.0 - 2.0 * t);
    float u = 1.0 - s;
    vec2 at = u * u * u * from + 3.0 * u * u * s * low0 + 3.0 * u * s * s * low1 + s * s * s * to;
    vec2 way = 3.0 * u * u * (low0 - from) + 6.0 * u * s * (low1 - low0) + 3.0 * s * s * (to - low1);
    way = normalize(way + vec2(0.001, 0.0));
    vec2 corner = vec2(gl_VertexIndex & 1, gl_VertexIndex >> 1) * 2.0 - 1.0;
    float len = 4.0 + 6.0 * k, thick = 1.3 + 1.5 * m;
    vec2 art = vec2(PLACES[which], CELL_TOP) + (at - vec2(0.5 * CELL_ART.x, 0.0)) * vec2(SQUEEZE, 1.0) + way * corner.y * len
        + vec2(-way.y, way.x) * corner.x * thick;
    vec2 pixel = art / f.own[0].z + f.own[0].xy;
    along = vec3(corner, pow(hash(seed + 13.0), 6.0));
    show = smoothstep(0.0, 0.12, t) * (1.0 - smoothstep(0.82, 1.0, t));
    gl_Position = vec4((pixel / f.screen.xy * 2.0 - 1.0) * vec2(1.0, -1.0), 0.0, 1.0);
}
