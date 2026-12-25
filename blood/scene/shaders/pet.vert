#version 450
#extension GL_GOOGLE_include_directive : require
#include "pet.glsl"
// Every part is a grid of cells bent into shape here; there is no vertex buffer. `cells` is the grid of this draw.
layout(push_constant) uniform Grid { uvec2 cells; uint mirrored; } grid;

layout(location = 0) out vec3 normal;
layout(location = 1) out vec3 at;         // posed, in his units
layout(location = 2) flat out vec4 ink;
layout(location = 3) out float open_sky;  // 1 in the clear, less where another part is close
layout(location = 4) flat out int kind;
layout(location = 5) flat out float mirrored;

vec3 egg_normal(vec3 p) {
    float ny = (p.y - MID) / HALF_H, t = 1.0 - TAPER * ny;
    vec2 side = p.xz / (t * vec2(HALF_W, HALF_D));
    return normalize(vec3(p.x / (t * t * HALF_W * HALF_W), ny / HALF_H + TAPER * dot(side, side) / (t * HALF_H),
        p.z / (t * t * HALF_D * HALF_D)));
}

// Roughly how far outside the egg `p` is.
float egg_far(vec3 p) {
    float ny = (p.y - MID) / HALF_H, t = 1.0 - TAPER * ny;
    return (length(vec3(p.x / (t * HALF_W), ny, p.z / (t * HALF_D))) - 1.0) * 0.93;
}

vec3 egg_point(float ny, float turn) {
    float ring = sqrt(max(1.0 - ny * ny, 0.0)), t = 1.0 - TAPER * ny;
    return vec3(sin(turn) * ring * HALF_W * t, MID + ny * HALF_H, cos(turn) * ring * HALF_D * t);
}

vec3 face_point(float x, float y) {
    float ny = clamp((y - MID) / HALF_H, -1.0, 1.0), t = 1.0 - TAPER * ny, nx = x / (HALF_W * t);
    return vec3(x, y, HALF_D * t * sqrt(max(1.0 - nx * nx - ny * ny, 0.0)));
}

// The land's near rise: flat where he stands, falling away to the sides and down past the bottom of the window.
float knoll(vec2 p) {
    float front = max(p.y - 0.45, 0.0), back = max(-p.y - 0.25, 0.0);
    float rough = smoothstep(0.5, 1.6, length(p * vec2(0.9, 1.2)));
    float bumps = 0.20 * sin(1.7 * p.x + 0.6) * sin(2.1 * p.y + 1.0) + 0.09 * sin(4.3 * p.x + 2.0 * p.y) + 0.035 * sin(11.0 * p.x - 7.0 * p.y);
    // He stands on a flat rock; the ground drops away round it.
    float ledge = smoothstep(0.9, 1.35, length(p * vec2(0.85, 1.15)) + 0.10 * sin(5.0 * atan(p.y, p.x) + 1.0));
    return -0.30 * ledge - 0.9 * front * front - 0.30 * back * back - 0.018 * p.x * p.x - 0.03 * p.x + rough * bumps - 0.015;
}

void main() {
    mirrored = float(grid.mirrored);
    Part part = f.parts[gl_InstanceIndex];
    int code = int(part.s.w);
    bool body = code >= 10;
    kind = code % 10;
    ink = part.ink;
    uint across = grid.cells.x + 1u;
    uint i = uint(gl_VertexIndex) % across, j = uint(gl_VertexIndex) / across;
    vec2 uv = vec2(i, j) / vec2(grid.cells);
    vec3 p, n;
    open_sky = 1.0;

    if (kind == KNOLL) {
        vec2 q = vec2((uv.x - 0.5) * 13.0, -1.3 + 4.3 * uv.y);
        p = vec3(q.x, knoll(q), q.y);
        const float E = 0.05;
        n = normalize(vec3(knoll(q - vec2(E, 0.0)) - knoll(q + vec2(E, 0.0)), 2.0 * E, knoll(q - vec2(0.0, E)) - knoll(q + vec2(0.0, E))));
        at = p;
        normal = n;
    } else if (kind == GROUND) {
        p = vec3((uv.x - 0.5) * 5.0, 0.0, (uv.y - 0.5) * 2.4);
        at = p;
        normal = vec3(0.0, 1.0, 0.0);
    } else if (kind == EGG) {
        n = vec3(0.0);
        p = egg_point(-cos(uv.y * TAU * 0.5), uv.x * TAU);
        n = egg_normal(p);
        for (int k = 0; k < 4; k++) {
            vec3 to = f.shade[k].xyz - p;
            float d2 = max(dot(to, to), f.shade[k].w * f.shade[k].w);
            open_sky -= 0.55 * f.shade[k].w * f.shade[k].w / d2 * max(dot(n, to * inversesqrt(d2)) + 0.35, 0.0);
        }
    } else if (kind == CAP) {
        // Snow on his head: the top of the egg again, a little outside it, with an uneven edge that lies down on it.
        float turn = uv.x * TAU;
        float edge = 1.0 - part.a.w * (1.0 + 0.20 * sin(3.0 * turn + 1.0) + 0.07 * sin(5.0 * turn));
        p = egg_point(mix(edge, 1.0, uv.y), turn);
        n = egg_normal(p);
        p += n * (0.012 + part.b.w * sqrt(clamp(uv.y * 3.0, 0.0, 1.0)));
    } else if (kind == BEAN || kind == DOME) {
        vec3 axis = part.b.xyz - part.a.xyz;
        vec3 w = dot(axis, axis) > 1e-8 ? normalize(axis) : vec3(0.0, 1.0, 0.0);
        vec3 u = normalize(cross(w, abs(w.z) < 0.9 ? vec3(0.0, 0.0, 1.0) : vec3(1.0, 0.0, 0.0)));
        vec3 v = cross(w, u);
        // The rows are split at the equator: the two halves go to the two ends and the cells between join them.
        uint half_rows = (grid.cells.y - 1u) / 2u;
        bool top = j > half_rows;
        float lat = top ? float(j - half_rows - 1u) / float(half_rows) : float(j) / float(half_rows) - 1.0;
        lat *= TAU * 0.25;
        float reach = 1.0;
        if (kind == DOME && !top) { reach = float(j) / float(half_rows); lat = 0.0; }
        float turn = uv.x * TAU;
        n = (u * cos(turn) + v * sin(turn)) * cos(lat) + w * sin(lat);
        p = (top ? part.b.xyz : part.a.xyz) + n * (top ? part.b.w : part.a.w) * reach;
        if (kind == DOME && !top) n = -w;
        vec3 middle = 0.5 * (part.a.xyz + part.b.xyz);
        p = middle + (p - middle) * part.s.xyz;
        n = normalize(n / part.s.xyz);
        // Where a limb meets the egg its normals turn to the egg's, so there is no crease: one soft body.
        if (part.ink.w > 0.25 && part.ink.w < 0.35 && part.a.w > 0.15) {
            float near = 1.0 - smoothstep(-0.02, 0.26, egg_far(p));
            n = normalize(mix(n, egg_normal(p), near));
            open_sky = 1.0 - 0.16 * near * (1.0 - near) * 4.0;
        }
    } else {
        float s = uv.x * 2.0 - 1.0, turn = uv.y * TAU;
        vec3 centre, out_way, side_way;
        float radius;
        if (kind == LINE) {
            float y = part.a.y + part.b.x * (1.0 - s * s);
            centre = face_point(part.a.x + s * part.a.w, y);
            vec3 next = face_point(part.a.x + (s + 0.05) * part.a.w, part.a.y + part.b.x * (1.0 - (s + 0.05) * (s + 0.05)));
            out_way = egg_normal(centre);
            side_way = normalize(cross(out_way, next - centre));
            float s2 = s * s;
            radius = part.b.w * sqrt(max(1.0 - s2 * s2 * s2 * s2, 0.0));
            centre += out_way * 0.008;
        } else {
            float round = s * TAU * 0.5;
            if (part.a.w > 0.0) { // a brim of its own: the hat's
                centre = vec3(part.a.x + part.a.w * sin(round), part.a.y - part.b.x * sin(round), part.a.w * 0.92 * cos(round));
                out_way = normalize(vec3(sin(round), 0.0, cos(round)));
            } else {             // wound round the egg, lower at the front
                float ny = (part.a.y - part.b.x * cos(round) - MID) / HALF_H;
                centre = egg_point(ny, round);
                out_way = egg_normal(centre);
                centre += out_way * 0.008;
            }
            side_way = vec3(0.0, 1.0, 0.0);
            radius = part.b.w;
        }
        n = normalize(out_way * cos(turn) + side_way * sin(turn));
        // Flat against him: a line or a scarf hardly stands off.
        p = centre + (out_way * cos(turn) * (part.a.w > 0.0 || kind == LINE ? (kind == LINE ? 0.5 : 1.0) : 0.4) + side_way * sin(turn)) * radius;
    }

    if (kind != GROUND && kind != KNOLL) {
        if (body) {
            vec3 pivot = vec3(0.0, 0.2, 0.0);
            p = (p - pivot) * f.size.xyz + pivot;
            n /= f.size.xyz;
            p = vec3(dot(f.turn[0].xyz, p), dot(f.turn[1].xyz, p), dot(f.turn[2].xyz, p));
            n = vec3(dot(f.turn[0].xyz, n), dot(f.turn[1].xyz, n), dot(f.turn[2].xyz, n));
        } else {
            float c = f.pose.x, s = f.pose.y;
            p.xz = vec2(c * p.x + s * p.z, c * p.z - s * p.x);
            n.xz = vec2(c * n.x + s * n.z, c * n.z - s * n.x);
        }
        p.y += f.size.w;
        normal = n;
        if (grid.mirrored != 0u) p.y = -p.y;
        at = p;
    }
    // The shadow's quad is tipped towards us, so it reads as a patch of floor.
    if (kind == GROUND) p.y = -0.22 * p.z;

    // A long lens looking a little down.
    const float FAR_OFF = 14.0, DOWN_C = 0.9928, DOWN_S = 0.1197;
    float up = p.y * DOWN_C - p.z * DOWN_S, near = p.y * DOWN_S + p.z * DOWN_C;
    float scale = FAR_OFF / (FAR_OFF - near);
    float depth = kind == GROUND ? 0.9999 : clamp(0.5 - near * 0.1, 0.0, 0.999);
    gl_Position = vec4(f.view.x + f.view.z * p.x * scale, f.view.y + f.view.w * up * scale, depth, 1.0);
}
