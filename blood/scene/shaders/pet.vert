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

// Picked up (`f.toy`, ../host/scene.c): one drop from his round bottom to the finger. His upper half is drawn out into a
// tail that narrows all the way to a tip under the fingertip, longer and thinner the further the pull; the whole of him is
// squashed about his feet, limbs hanging and trailing. `p` is from his feet.
const vec3 HEART = vec3(0.0, 1.0, 0.0);
const float TIP = 0.06; // the tail's radius at the finger, to his half width of 1

// Moves a point of his surface above his middle out along the line to the finger; below it nothing changes.
void toy_drop(inout vec3 p, inout vec3 n) {
    float pull = min(length(f.toy[1].xy), 1.8), tall = 1.0 + f.toy[0].w;
    // The finger, as it lies before the squash and the shrinking in `toy_shape`.
    vec2 held = (f.toy[1].zw + f.toy[1].xy) / vec2(pow(tall, -0.78), tall);
    vec2 to = HEART.xy + (held - HEART.xy) / (1.0 - 0.055 * pull) - vec2(0.0, MID);
    float far = length(to);
    if (far < 0.05) return;
    vec3 d = vec3(to / far, 0.0);
    // Drawn out only as far as the pull goes away from him.
    float drawn = smoothstep(0.08, 0.9, dot(f.toy[1].xy, d.xy));
    float reach = length(d.xy * vec2(HALF_W, HALF_H)); // the egg's own extent that way
    vec3 from = p - vec3(0.0, MID, 0.0);
    float s = dot(from, d);
    if (drawn <= 0.0 || s <= 0.0) return;
    vec3 across = from - d * s;
    float len = mix(reach, max(far, reach), drawn), more = len - reach;
    float u = min(s / reach, 0.999), at_s = s + more * u * u, t = min(at_s / len, 1.0);
    // The tail: flat where it leaves his middle, then ever thinner; a longer one is thinner all along.
    float a = 1.5 + 0.62 * len, left = 1.0 - t;
    float tail = TIP + (1.0 - TIP) * pow(left, a) * (1.0 + a * t);
    float tail_t = -(1.0 - TIP) * a * (a + 1.0) * t * pow(left, a - 1.0);
    float cap = min(TIP / len, 0.5), over = clamp((t - 1.0 + cap) / cap, 0.0, 0.995), round_off = sqrt(1.0 - over * over);
    float circle = sqrt(1.0 - u * u), ratio = tail * round_off / circle, g = mix(1.0, ratio, drawn);
    float run = 1.0 + 2.0 * more * u / reach; // of the line per unit of his own height
    float tail_u = tail_t * run * reach / len - tail * over / (round_off * round_off * cap) * run * reach / len * step(1e-4, over);
    float g_u = drawn * ratio * (tail_u / tail + u / (circle * circle));
    vec3 n_across = n - d * dot(n, d);
    float n_along = (dot(n, d) - dot(across, n_across) * g_u / (reach * g)) / run;
    n = normalize(n_across / g + d * n_along);
    p = vec3(0.0, MID, 0.0) + d * at_s + across * g;
}

void toy_shape(inout vec3 p, inout vec3 n, bool limb, bool skin) {
    float high = clamp(f.toy[0].z, 0.0, 1.0), pull = min(length(f.toy[1].xy), 1.8);
    if (limb) {
        float low = smoothstep(1.15, 0.0, p.y);
        p.y -= 0.3 * high * smoothstep(0.55, 0.0, p.y);
        p.xy += f.toy[2].xy * low * 1.4;
    }
    if (skin) toy_drop(p, n);
    p = HEART + (p - HEART) * (1.0 - 0.055 * pull);
    float tall = 1.0 + f.toy[0].w, wide = pow(tall, -0.78);
    p *= vec3(wide, tall, wide);
    n /= vec3(wide, tall, wide);
    p.xy += f.toy[0].yz;
    n = normalize(n);
}

// Where a point of the body's surface goes, for what rides there.
vec3 toy_at(vec3 p) {
    vec3 n = vec3(0.0, 0.0, 1.0);
    toy_shape(p, n, false, true);
    return p;
}

float hash1(float n) { return fract(sin(n * 12.9898 + 4.1414) * 43758.547); }

void main() {
    mirrored = float(grid.mirrored);
    Part part = f.parts[gl_InstanceIndex];
    int code = int(part.s.w);
    bool body = (code / 10) % 2 == 1;
    kind = code % 10 + 10 * (code / 20);
    ink = part.ink;
    // Lifted or thrown, his mouth is a small round "o"; on landing it shuts tight.
    bool round_mouth = f.toy[0].x > 1.5 && f.toy[0].x < 2.5 && kind == LINE && part.a.y > 0.8;
    if (round_mouth) { part.a.w = 0.075; part.b.x = 0.0; part.b.w = 0.075; }
    if (f.toy[0].x > 2.5 && kind == BEAN && part.a.y > 0.8 && part.a.z > 0.6) part.s.y *= 0.18;
    uint across = grid.cells.x + 1u;
    uint i = uint(gl_VertexIndex) % across, j = uint(gl_VertexIndex) / across;
    vec2 uv = vec2(i, j) / vec2(grid.cells);
    vec3 p, n;
    open_sky = 1.0;
    strip = vec2(0.0);

    if (kind == KNOLL) {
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
            radius = part.b.w * sqrt(max(1.0 - (round_mouth ? s2 : s2 * s2 * s2 * s2), 0.0));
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
        if (f.toy[0].x > 0.0) {
            vec3 mid = kind == LINE ? vec3(part.a.xy, 0.9) : 0.5 * (part.a.xyz + part.b.xyz);
            if (kind == LINE || (kind == BEAN && mid.y > 0.8 && mid.z > 0.6)) {
                // The eyes and mouth ride together, level and as far apart as ever, a little towards the finger.
                vec3 face = vec3(0.0, 1.25, 0.9);
                p += toy_at(face) - face;
                p.xy += f.toy[1].xy / max(length(f.toy[1].xy), 0.5) * 0.07;
                p.z += 0.05;
            } else toy_shape(p, n, kind == ARM || kind == BEAN, kind == EGG || kind == RING || kind == CAP);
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
    if (int(f.scene.x) == 11) scale *= 0.68; // The Shore: he is small on the wide beach
    gl_Position = vec4(f.view.x + f.view.z * p.x * scale, f.view.y + f.view.w * up * scale, depth, 1.0);
}
