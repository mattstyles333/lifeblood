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
layout(location = 6) out vec2 strip;      // which blade of which ring: between whole numbers there is none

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

// The land's near ground: a rounded, uneven rise under his feet that comes up from below the bottom of the view, so it
// is the foreground of the near hill and nothing floats. `turn` goes round it, `lat` from its foot (below 0) over its
// shoulder to its top. Narrow at his feet, so the river shows beside him.
vec3 rock_point(float turn, float lat) {
    float s = sin(lat), down = max(-s, 0.0), ring = lat > 0.0 ? cos(lat) : 1.0 + 0.25 * down + 1.5 * down * down;
    // Uneven round its sides, smooth in the middle of its top, where he stands. Only slow bumps, so no face folds.
    float free = 1.0 - smoothstep(0.45, 0.95, s);
    float bump = 0.12 * sin(3.0 * turn + 1.3 + lat) + 0.07 * sin(5.0 * turn - lat + 0.4) + 0.03 * sin(9.0 * turn + 2.0 * lat);
    vec3 p = vec3(sin(turn), 0.0, cos(turn)) * ring * vec3(1.30, 0.0, 0.92) * (1.0 + bump * (0.3 + 0.7 * free));
    p.y = -0.43 + 0.52 * s * (s > 0.0 ? 1.0 + 0.10 * sin(2.0 * turn + 2.0) * free : 1.0);
    p.y -= 3.6 * down * down * down; // down past the bottom of the window
    p.x += 0.08 * max(s, 0.0);
    return p;
}

float hash1(float n) { return fract(sin(n * 12.9898 + 4.1414) * 43758.547); }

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
    strip = vec2(0.0);

    if (kind == KNOLL) {
        float turn = uv.x * TAU, lat = mix(-1.2, 1.5708, uv.y);
        p = rock_point(turn, lat);
        const float E = 0.04;
        float l = min(lat, 1.52); // at the very top the two ways are one
        n = normalize(cross(rock_point(turn + E, l) - rock_point(turn - E, l), rock_point(turn, l + E) - rock_point(turn, l - E)));
        at = p;
        normal = n;
    } else if (kind == TUFT) {
        // Blades in small rings round the rock's foot, and a few in its cracks: every other cell is one blade.
        // The twenty rings are spread over however many the grid has.
        float row = float(j / 2u), blade = float(i / 2u);
        float ring = floor(row * 20.0 / float((grid.cells.y + 1u) / 2u));
        float tip = float(j % 2u), side = float(i % 2u) - 0.5;
        float clump = hash1(ring * 7.0 + 1.0), seed = ring * 31.0 + blade;
        float turn = (ring + 0.3 * clump) / 20.0 * TAU + (hash1(seed) - 0.5) * 0.42;
        float high = ring < 17.0 ? mix(-0.55, 0.10, clump) : mix(0.40, 0.70, clump);
        vec3 root = rock_point(turn, high + (hash1(seed + 3.0) - 0.5) * 0.3);
        root.xz *= 1.0 + 0.05 * hash1(seed + 5.0);
        float tall = (ring < 17.0 ? 0.08 + 0.13 * clump : 0.05 + 0.04 * clump) * (0.55 + 0.75 * hash1(seed + 9.0));
        vec2 lean = vec2(hash1(seed + 11.0) - 0.5, hash1(seed + 13.0) - 0.5) * 0.9;
        p = root + vec3(lean.x * tall * tip + side * 0.07 * (1.0 - tip), tall * tip - 0.02, lean.y * tall * tip);
        strip = vec2(blade, row);
        open_sky = tip;
        n = normalize(vec3(root.x * 0.35 + lean.x * 0.3, 0.8, 0.45));
        at = p;
        normal = n;
    } else if (kind == GROUND) {
        // In the land the rock takes his shadow, so there is nothing to draw here.
        float size = int(f.scene.x) == LAND ? 0.0 : 1.0;
        p = vec3((uv.x - 0.5) * 3.8, 0.0, (uv.y - 0.5) * 2.0) * size;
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
        // Snow on his head: the top of the egg again, a little outside it. Thin at its uneven edge and heaped above, so
        // it lies on him.
        float turn = uv.x * TAU;
        float edge = 1.0 - part.a.w * (1.0 + 0.24 * sin(3.0 * turn + 1.0) + 0.12 * sin(5.0 * turn + 2.0) + 0.07 * sin(8.0 * turn));
        p = egg_point(mix(edge, 1.0, uv.y), turn);
        n = egg_normal(p);
        float lip = 1.0 - clamp(uv.y * 3.5, 0.0, 1.0), heap = sqrt(1.0 - lip * lip);
        p += n * (0.004 + part.b.w * heap * (1.0 - 0.3 * uv.y));
        n = normalize(n - vec3(0.0, 0.9 * lip, 0.0));
        open_sky = uv.y;
    } else if (kind == DOME) {
        // The umbrella: eight ribs, the cloth sagging between them, a scalloped edge, and an underside of its own.
        float turn = uv.x * TAU, row = uv.y * 8.0;
        float panel = fract(uv.x * 8.0), sag = sin(panel * TAU * 0.5);
        bool under = row < 3.5;
        float round_out, high;
        if (under) { round_out = row / 3.0; high = 0.30 * (1.0 - round_out * round_out); }
        else { float m = (row - 4.0) / 4.0 * TAU * 0.25; round_out = cos(m); high = sin(m) + 0.07 * (1.0 - sin(m)); }
        float edge = round_out * round_out * round_out * round_out;
        vec3 d = vec3(sin(turn) * round_out, 0.0, cos(turn) * round_out) * (1.0 - 0.07 * sag * edge);
        d.y = high * (1.0 - 0.08 * sag * (1.0 - edge)) + 0.17 * sag * edge;
        p = part.a.xyz + d * part.a.w * part.s.xyz;
        n = normalize(vec3(sin(turn) * round_out, max(high, 0.05), cos(turn) * round_out) / part.s.xyz);
        // Each panel is flat across, so it catches the light on its own.
        float mid = (floor(uv.x * 8.0 - 0.001) + 0.5) / 8.0 * TAU;
        n = normalize(n + vec3(sin(mid) - sin(turn), 0.0, cos(mid) - cos(turn)) * 0.25);
        float rib = 1.0 - smoothstep(0.0, 0.3, min(panel, 1.0 - panel));
        open_sky = under ? 0.30 + 0.25 * rib : 0.86 + 0.5 * rib * step(row, 7.5);
        if (under) n = -n;
    } else if (kind == ARM) {
        // A limb along a curve through the elbow: broad and soft at the shoulder, narrow at the wrist, round at the
        // hand. The rows at both ends close it.
        float v = uv.y;
        float t = clamp((v - 0.15) / 0.55, 0.0, 1.0);
        float lat = v < 0.15 ? (v / 0.15 - 1.0) : max(v - 0.70, 0.0) / 0.30;
        lat *= TAU * 0.25;
        vec3 a = part.a.xyz, b = part.b.xyz, c = part.s.xyz * 2.0 - 0.5 * (a + b); // the curve goes through the elbow
        vec3 centre = mix(mix(a, c, t), mix(c, b, t), t);
        vec3 w = normalize(mix(c - a, b - c, t) + vec3(0.0, 1e-4, 0.0));
        vec3 u = normalize(cross(w, abs(w.z) < 0.9 ? vec3(0.0, 0.0, 1.0) : vec3(1.0, 0.0, 0.0)));
        float wrist = part.b.w * 0.70;
        float radius = mix(part.a.w, wrist, smoothstep(0.0, 0.72, t)) + (part.b.w - wrist) * smoothstep(0.68, 1.0, t);
        float turn = uv.x * TAU;
        n = (u * cos(turn) + cross(w, u) * sin(turn)) * cos(lat) + w * sin(lat);
        p = centre + n * radius;
        float near = 1.0 - smoothstep(-0.02, 0.30, egg_far(p));
        n = normalize(mix(n, egg_normal(p), near * (1.0 - t)));
        open_sky = 1.0 - 0.16 * near * (1.0 - near) * 4.0;
    } else if (kind == BEAN) {
        vec3 axis = part.b.xyz - part.a.xyz;
        vec3 w = dot(axis, axis) > 1e-8 ? normalize(axis) : vec3(0.0, 1.0, 0.0);
        vec3 u = normalize(cross(w, abs(w.z) < 0.9 ? vec3(0.0, 0.0, 1.0) : vec3(1.0, 0.0, 0.0)));
        vec3 v = cross(w, u);
        // The rows are split at the equator: the two halves go to the two ends and the cells between join them.
        uint half_rows = (grid.cells.y - 1u) / 2u;
        bool top = j > half_rows;
        float lat = top ? float(j - half_rows - 1u) / float(half_rows) : float(j) / float(half_rows) - 1.0;
        lat *= TAU * 0.25;
        float turn = uv.x * TAU;
        n = (u * cos(turn) + v * sin(turn)) * cos(lat) + w * sin(lat);
        p = (top ? part.b.xyz : part.a.xyz) + n * (top ? part.b.w : part.a.w);
        vec3 middle = 0.5 * (part.a.xyz + part.b.xyz);
        p = middle + (p - middle) * part.s.xyz;
        n = normalize(n / part.s.xyz);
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
                float front = max(cos(round), 0.0);
                float ny = (part.a.y - part.b.x * front * front - MID) / HALF_H;
                centre = egg_point(ny, round);
                out_way = egg_normal(centre);
                centre += out_way * 0.015 * step(0.08, part.b.w);
            }
            side_way = vec3(0.0, 1.0, 0.0);
            // Wool lies in folds; the hat's brim does not.
            radius = part.b.w * (part.a.w > 0.0 ? 1.0 : 1.0 + 0.10 * sin(11.0 * round) * sin(3.0 * round + 1.0));
        }
        n = normalize(out_way * cos(turn) + side_way * sin(turn));
        // Flat against him: a line or a scarf hardly stands off.
        p = centre + (out_way * cos(turn) * (part.a.w > 0.0 || kind == LINE ? (kind == LINE ? 0.5 : 1.0) : 0.65) + side_way * sin(turn)) * radius;
    }

    if (kind != GROUND && kind != KNOLL && kind != TUFT) {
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
