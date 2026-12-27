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

// The land's near ground: the shoulder of the near hill, coming in from the left, level under his feet and falling away
// on the right, where the road and the river show past it. `across` goes from left to right, `down` from behind the
// crest (0) over the crest (BACK) and down the face to below the window (1).
const float BACK = 0.22;
// How much the hill is filled out to the right, 0..1. Home, and his own page at 100 % text, keep the hill drawn in: there
// its end stays out of sight. With him smaller or higher than that, the drawn-in flank would end in a wall in the window.
float filled(float broad) {
    float half_wide = 1.0 / f.view.z, tall = (f.view.y + 1.0) / f.view.w * f.view.z; // feet to bottom, in half widths
    float own = broad > 0.0 ? 2.21 : 1.77; // the half width, in units, at his page's 100 %
    float smaller = smoothstep(own, own + 0.45, half_wide), higher = smoothstep(2.70, 3.10, tall);
    return smoothstep(1.8, 2.4, tall) * max(smaller, higher); // 0 on Home, where his feet are low
}

vec3 rock_point(float across, float down, float broad) {
    // A broader one reaches as much further right, so its flank still ends below the screen.
    float x = mix(-4.4, 3.5, across);
    float left = max(-x - 0.45, 0.0), right = max(x - 0.35 - broad, 0.0);
    // Slow bumps only, so no face folds, and none under his feet.
    float free = smoothstep(0.35, 1.1, abs(x) - broad);
    float crest = 0.075 - 0.20 * left - 0.04 * left * left - 0.95 * pow(right, 1.35)
        + free * (0.055 * sin(2.3 * x + 0.6) + 0.028 * sin(5.1 * x + 2.0) + 0.012 * sin(11.0 * x))
        // The far side rolls and breaks on its way down rather than running straight.
        + smoothstep(0.0, 0.35, right) * (0.17 * sin(2.7 * right) + 0.05 * sin(8.5 * right + 1.0));
    float m = clamp((BACK - down) / BACK, 0.0, 1.0), k = clamp((down - BACK) / (1.0 - BACK), 0.0, 1.0);
    float z = -0.45 - 0.45 * m + (1.05 + 0.20 * smoothstep(0.0, 2.0, left)) * sin(min(k * 2.2, 1.0) * TAU * 0.25);
    float fall = 0.30 * k + 5.2 * pow(max(k - 0.10, 0.0), 1.6) + 1.1 * m * m;
    float rib = free * 0.10 * sin(3.1 * x + 7.0 * k + 1.0) * smoothstep(0.1, 0.45, k);
    // The right side draws in as it comes down, so the valley shows past it. A filled one only falls away along its crest.
    float full = filled(broad);
    float in_from_right = max(x - 0.15 - broad, 0.0) * 0.68 * smoothstep(0.0, 0.45, k);
    if (full > 0.0) in_from_right *= 1.0 - full;
    // With his feet high (his own page) the foot is carried on down, past the bottom of the window.
    float reach = max((f.view.y + 1.15) / f.view.w - 4.3, 0.0) * k * k * k;
    return vec3(x - in_from_right + 0.05 * sin(9.0 * k + 3.0 * x) * k, crest - fall + rib - reach, z + rib);
}

// Picked up (`f.toy`, ../host/scene.c): the body stays a round ball, a little drawn towards the finger and a little
// smaller as the neck takes from it, squashed about its feet, limbs hanging and trailing. `p` is from his feet.
const int NECK = 10, BALL = 11;
const vec3 HEART = vec3(0.0, 1.0, 0.0);

vec2 toy_way() {
    vec2 to = f.toy[1].zw - HEART.xy;
    return dot(to, to) > 0.04 ? normalize(to) : vec2(0.0, 1.0);
}

// How far the neck is drawn out past him.
float toy_long() {
    float out_by = dot(f.toy[1].xy, toy_way());
    return smoothstep(0.0, 0.12, out_by) * length(f.toy[1].xy);
}

void toy_shape(inout vec3 p, inout vec3 n, bool limb) {
    float high = clamp(f.toy[0].z, 0.0, 1.0), pull = min(toy_long(), 1.8);
    if (limb) {
        float low = smoothstep(1.15, 0.0, p.y);
        p.y -= 0.3 * high * smoothstep(0.55, 0.0, p.y);
        p.xy += f.toy[2].xy * low * 1.4;
    }
    vec3 d = vec3(toy_way(), 0.0);
    // A drop: the side the neck leaves from comes up a little towards it.
    float towards = max(dot(normalize(p - HEART + vec3(0.0, 1e-4, 0.0)), d), 0.0);
    p += d * 0.14 * min(pull, 1.0) * towards * towards * towards;
    p = HEART + (p - HEART) * (1.0 - 0.055 * pull);
    float tall = 1.0 + f.toy[0].w, wide = pow(tall, -0.78);
    p *= vec3(wide, tall, wide);
    n /= vec3(wide, tall, wide);
    p.xy += f.toy[0].yz;
    n = normalize(n);
}

// Where a point of the body's surface goes, for what starts or rides there.
vec3 toy_at(vec3 p) {
    vec3 n = vec3(0.0, 0.0, 1.0);
    toy_shape(p, n, false);
    return p;
}

// The neck: flaring out of him, thin in the middle and thinner the longer it is, a small round end at the finger.
void toy_neck(vec2 uv, out vec3 p, out vec3 n) {
    float pull = toy_long();
    vec2 way = toy_way();
    vec3 from = toy_at(HEART + vec3(way * 0.55, 0.0));
    vec3 to = vec3(f.toy[1].zw + f.toy[1].xy + f.toy[0].yz, 0.0);
    vec3 along = to - from;
    float t = clamp(uv.x, 0.0, 1.0);
    float thin = clamp(0.17 / sqrt(0.6 + pull), 0.09, 0.15);
    float wide = mix(thin, 0.4, pow(1.0 - smoothstep(0.0, 0.55, t), 2.0));
    wide += (0.15 - thin) * smoothstep(0.7, 0.86, t);
    float round_off = sqrt(clamp(1.0 - pow(max(t - 0.84, 0.0) / 0.16, 2.0), 0.0, 1.0));
    float shown = smoothstep(0.0, 0.2, pull);
    vec3 w = normalize(along + vec3(0.0, 1e-4, 0.0)), u = normalize(cross(w, vec3(0.0, 0.0, 1.0))), v = cross(w, u);
    float turn = uv.y * TAU;
    n = u * cos(turn) + v * sin(turn);
    p = from + along * t + n * wide * round_off * shown;
    n = normalize(mix(w, n, round_off));
}

float hash1(float n) { return fract(sin(n * 12.9898 + 4.1414) * 43758.547); }

void main() {
    mirrored = float(grid.mirrored);
    Part part = f.parts[gl_InstanceIndex];
    int code = int(part.s.w);
    bool body = (code / 10) % 2 == 1;
    kind = code % 10 + 10 * (code / 20);
    ink = part.ink;
    if (f.toy[0].x > 1.5 && kind == LINE && part.a.y > 0.8) { // a small round mouth; on landing it shuts tight
        if (f.toy[0].x < 2.5) { part.a.w = 0.07; part.b.x = 0.0; part.b.w = 0.075; }
    }
    if (f.toy[0].x > 2.5 && kind == BEAN && part.a.y > 0.8 && part.a.z > 0.6) part.s.y *= 0.18;
    uint across = grid.cells.x + 1u;
    uint i = uint(gl_VertexIndex) % across, j = uint(gl_VertexIndex) / across;
    vec2 uv = vec2(i, j) / vec2(grid.cells);
    vec3 p, n;
    open_sky = 1.0;
    strip = vec2(0.0);

    if (kind == BALL) {
        // One flat sheet from the floor under the ball to its top: pet.frag makes the glass of it.
        float r = part.a.w;
        p = vec3(part.a.x + (uv.x * 2.0 - 1.0) * r * 1.6, mix(-r * 0.4, part.a.y + r * 1.05, uv.y), 0.4);
        open_sky = 1.0;
        normal = vec3(part.a.xy, r);
        strip = vec2(part.b.x, part.a.x);
        at = p;
        if (grid.mirrored != 0u) p.y = -p.y;
    } else if (kind == NECK) {
        toy_neck(uv, p, n);
        open_sky = 1.0;
        normal = n;
        at = p;
        if (grid.mirrored != 0u) p.y = -p.y;
        at = p;
    } else if (kind == KNOLL) {
        float broad = 0.0, to = 1.0;
        // A filled one still ends past the window's right edge when he is smallest.
        float full = filled(broad);
        if (full > 0.0) to += full * max(1.0 / f.view.z - 3.1, 0.0) * 0.13;
        p = rock_point(uv.x * to, uv.y, broad);
        const float E = 0.015;
        vec2 o = clamp(uv, vec2(E), vec2(1.0 - E));
        n = normalize(cross(rock_point(o.x * to, o.y + E, broad) - rock_point(o.x * to, o.y - E, broad),
            rock_point((o.x + E) * to, o.y, broad) - rock_point((o.x - E) * to, o.y, broad)));
        at = p;
        normal = n;
    } else if (kind == TUFT) {
        // Blades in small clumps along the crest and down the face: every other cell is one blade. The twenty clumps are
        // spread over however many the grid has.
        float row = float(j / 2u), blade = float(i / 2u);
        float ring = floor(row * 20.0 / float((grid.cells.y + 1u) / 2u));
        float tip = float(j % 2u), side = float(i % 2u) - 0.5;
        float clump = hash1(ring * 7.0 + 1.0), seed = ring * 31.0 + blade;
        bool crest = ring < 7.0;
        float across = crest ? 0.30 + 0.062 * ring + 0.03 * clump : 0.22 + 0.052 * (ring - 7.0) + 0.04 * clump;
        float down = crest ? BACK + 0.02 + 0.06 * clump : BACK + 0.14 + 0.26 * hash1(ring * 5.0 + 2.0);
        vec3 root = rock_point(across + (hash1(seed) - 0.5) * 0.065, down + (hash1(seed + 3.0) - 0.5) * 0.05, 0.0);
        float tall = (crest ? 0.045 + 0.08 * clump : 0.08 + 0.10 * clump) * (0.55 + 0.75 * hash1(seed + 9.0));
        if (abs(root.x) < 0.75 && crest) tall *= 0.6; // short where his feet are
        vec2 lean = vec2(hash1(seed + 11.0) - 0.5, hash1(seed + 13.0) - 0.5) * 0.9;
        p = root + vec3(lean.x * tall * tip + side * 0.045 * (1.0 - tip), tall * tip - 0.02, lean.y * tall * tip + 0.015);
        strip = vec2(blade, row);
        open_sky = tip;
        n = normalize(vec3(lean.x * 0.3, 0.8, 0.45));
        // The last row of blades makes three small firs on the rim, three boughs to each, one over another.
        if (j / 2u == (grid.cells.y + 1u) / 2u - 1u) {
            uint k = i / 2u;
            float tree = float(k / 3u), bough = float(k % 3u);
            float high = k < 9u ? (tree == 1.0 ? 0.46 : 0.33) : 0.0;
            float x = (tree == 0.0 ? 1.08 : tree == 1.0 ? 1.30 : 1.92);
            vec3 foot = rock_point((x + 4.4) / 7.9, BACK, 0.0);
            p = foot + vec3(side * high * (0.52 - 0.11 * bough) * (1.0 - tip), high * (0.24 * bough + 0.50 * tip) - 0.04, 0.02 + 0.004 * bough);
            strip = vec2(blade, -1.0);
        }
        at = p;
        normal = n;
    } else if (kind == GROUND) {
        // In the land the rock takes his shadow, so there is nothing to draw here.
        float size = int(f.scene.x) == LAND && f.toy[0].x == 0.0 ? 0.0 : 1.0;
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
    } else if (kind == STAR) {
        // A flat star facing us with `b.y` points, turned by `b.x`: one column a corner, and the columns left over shut.
        float corner = min(float(i), 2.0 * part.b.y);
        float turn = part.b.x + corner * TAU / (2.0 * part.b.y);
        float reach = (int(corner) % 2 == 0 ? 1.0 : 0.42) * part.a.w;
        p = part.a.xyz + vec3(sin(turn), cos(turn), 0.0) * uv.y * reach;
        n = vec3(0.0, 0.0, 1.0);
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
            // Wound round the egg, lower at the front.
            float front = max(cos(round), 0.0);
            float ny = (part.a.y - part.b.x * front * front - MID) / HALF_H;
            centre = egg_point(ny, round);
            out_way = egg_normal(centre);
            centre += out_way * 0.015 * step(0.08, part.b.w);
            side_way = vec3(0.0, 1.0, 0.0);
            // Wool lies in folds.
            radius = part.b.w * (1.0 + 0.10 * sin(11.0 * round) * sin(3.0 * round + 1.0));
        }
        n = normalize(out_way * cos(turn) + side_way * sin(turn));
        // Flat against him: a line or a scarf hardly stands off.
        p = centre + (out_way * cos(turn) * (kind == LINE ? 0.5 : 0.65) + side_way * sin(turn)) * radius;
    }

    if (kind != GROUND && kind != KNOLL && kind != TUFT && kind != NECK && kind != BALL) {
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
        if (f.toy[0].x > 0.0) {
            vec3 mid = kind == LINE ? vec3(part.a.xy, 0.9) : 0.5 * (part.a.xyz + part.b.xyz);
            if (kind == LINE || (kind == BEAN && mid.y > 0.8 && mid.z > 0.6)) {
                // The eyes and mouth ride together, level and as far apart as ever, a little towards the finger.
                vec3 face = vec3(0.0, 1.25, 0.9);
                p += toy_at(face) - face;
                p.xy += f.toy[1].xy / max(length(f.toy[1].xy), 0.5) * 0.07;
                p.z += 0.05;
            } else toy_shape(p, n, kind == ARM || kind == BEAN);
        }
        normal = n;
        if (grid.mirrored != 0u) p.y = -p.y;
        at = p;
    }
    // The shadow's quad is tipped towards us, so it reads as a patch of floor.
    if (kind == GROUND) {
        // His shadow stays on the floor under him, smaller the higher he is.
        if (f.toy[0].x > 0.0) p = p / (1.0 + 0.45 * max(f.toy[0].z, 0.0)) + vec3(f.toy[0].y, 0.0, 0.0);
        p.y = -0.22 * p.z;
    }

    // A long lens looking a little down.
    const float FAR_OFF = 14.0, DOWN_C = 0.9928, DOWN_S = 0.1197;
    float up = p.y * DOWN_C - p.z * DOWN_S, near = p.y * DOWN_S + p.z * DOWN_C;
    float scale = FAR_OFF / (FAR_OFF - near);
    float depth = kind == GROUND ? 0.9999 : clamp(0.5 - near * 0.1, 0.0, 0.999);
    gl_Position = vec4(f.view.x + f.view.z * p.x * scale, f.view.y + f.view.w * up * scale, depth, 1.0);
}
