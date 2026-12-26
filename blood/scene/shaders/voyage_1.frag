#version 450
#extension GL_GOOGLE_include_directive : require
#include "voyage.glsl"

// The time as slabs of moon rock under the same sun. In a wide, low box one row with two small moons for a colon; in a
// squarer one hours over minutes. A new minute: the old figure breaks into stones that drop, the new one gathers.
layout(location = 0) out vec4 colour;

vec2 cell_size, origin;
int rows;

vec4 land(vec2 uv) { return textureLod(baked, fract(uv), 0.0); }

// Top left of digit `i`'s cell. The ink is about 0.72 of the cell across and 0.78 down.
vec2 place(int i) {
    if (rows == 2) return origin + vec2(float(i % 2) * cell_size.x * 0.82, float(i / 2) * cell_size.y * 0.86);
    return origin + vec2((float(i) * 0.80 + (i > 1 ? 0.34 : 0.0)) * cell_size.x, 0.0);
}

// Distance inside the nearest figure, pixels, with its edge broken as rock is.
float rock(vec2 px) {
    float best = -1e3;
    float k = f.digits.z;
    float scale = cell_size.x / CELL.x;
    for (int i = 0; i < 4; i++) {
        vec2 t = (px - place(i)) / cell_size;
        if (t.x < 0.0 || t.x > 1.0 || t.y < 0.0 || t.y > 1.0) continue;
        int shift = 12 - 4 * i;
        int now = (int(f.digits.x) >> shift) & 15, was = (int(f.digits.y) >> shift) & 15;
        float d = digit_distance(now, t);
        if (now != was && k < 1.0) {
            float stone = land(px / f.screen.x * 2.3).r * 1.8 - 0.4;
            float fall = k * k * 0.22 * (0.4 + stone);
            float old = digit_distance(was, t - vec2((stone - 0.5) * 0.12 * k, fall)) - k * k * 22.0;
            d = stone < k ? d - (1.0 - k) * 7.0 : old;
        }
        best = max(best, (d + 5.0) * scale);
    }
    return best;
}

float height(vec2 px, float d, float unit) {
    vec2 uv = px / f.screen.x;
    float bevel = sqrt(clamp(d / (unit * 0.075), 0.0, 1.0));
    float pits = land(uv * 0.80 + 0.13).g - 0.5, small = land(uv * 2.3 + 0.37).g - 0.5;
    return bevel * unit * 0.075 + pits * unit * 0.13 + small * unit * 0.045;
}

void main() {
    if (f.clock.z <= 0.0 || f.digits.x > 65534.0) discard;
    vec2 from = f.clock.xy * f.screen.xy, size = f.clock.zw * f.screen.xy;
    rows = size.x < 1.9 * size.y ? 2 : 1;
    vec2 units = rows == 2 ? vec2(1.82, 1.86) : vec2(3.74, 1.0);
    float wide = min(size.x / units.x, size.y / units.y * CELL.x / CELL.y);
    cell_size = vec2(wide, wide * CELL.y / CELL.x);
    origin = from + 0.5 * (size - units * cell_size);
    vec2 px = gl_FragCoord.xy;
    float unit = cell_size.x;
    vec3 l = SUN, sun = sunlight();
    // The face always keeps enough of the light to be read, whatever the hour.
    vec3 lf = normalize(vec3(l.x, l.y, max(l.z, 0.35) + 0.25));
    float grain_n = land(px / f.screen.x * 5.0).a;
    float edge = (land(px / f.screen.x * 1.3 + 0.6).x - 0.5) * unit * 0.05 + (land(px / f.screen.x * 2.6).g - 0.5) * unit * 0.022;
    float d = rock(px) + edge;
    vec2 away = normalize(vec2(-lf.x, lf.y) + vec2(0.001, 0.25)); // down the screen is +y
    float deep = unit * 0.21;
    vec4 out_colour = vec4(0.0);
    float face = clamp(d + 0.5, 0.0, 1.0);
    if (face < 1.0) {
        // The slab's side, then its long shadow over whatever is behind.
        float side = 0.0, depth = 1.0;
        for (int k = 1; k <= 7; k++) {
            float s = clamp(rock(px - away * deep * float(k) / 7.0) + edge + 0.5, 0.0, 1.0);
            if (s > side) { side = s; depth = float(k) / 7.0; }
            if (side >= 1.0) break;
        }
        float cast_on = 0.0;
        if (side < 1.0) {
            for (int k = 1; k <= 4; k++)
                cast_on = max(cast_on, clamp((rock(px - away * (deep + unit * 0.09 * float(k))) + unit * 0.04) / (unit * 0.08), 0.0, 1.0)
                    * (1.0 - 0.18 * float(k)));
            float near = clamp(1.0 + d / (unit * 0.075), 0.0, 1.0); // gone before a cell's edge
            out_colour = vec4(0.0, 0.0, 0.0, max(cast_on * 0.8, near * near * 0.55));
        }
        vec3 wall = vec3(0.34, 0.27, 0.20) * sun * (0.62 - 0.50 * depth) * (0.3 + 1.4 * land(px / f.screen.x * 2.6).g) * (0.6 + 0.8 * grain_n);
        out_colour = vec4(shown(wall), 1.0) * side + out_colour * (1.0 - side);
    }
    if (face > 0.0) {
        float e = 2.0;
        float h = height(px, d, unit);
        float hx = height(px + vec2(e, 0.0), rock(px + vec2(e, 0.0)) + edge, unit);
        float hy = height(px + vec2(0.0, e), rock(px + vec2(0.0, e)) + edge, unit);
        vec3 n = normalize(vec3((h - hx) / e, (hy - h) / e, 0.85));
        vec4 m = land(px / f.screen.x * 1.1 + 0.21);
        vec3 albedo = mix(vec3(0.34, 0.27, 0.19), vec3(0.74, 0.65, 0.51), smoothstep(0.32, 0.68, m.x))
            * (0.84 + 0.32 * grain_n) * (0.40 + 1.2 * land(px / f.screen.x * 0.80 + 0.13).g);
        float diffuse = max(dot(n, lf), 0.0);
        vec3 lin = albedo * (sun * diffuse * diffuse * 1.9 + vec3(0.16, 0.15, 0.16));
        lin = max(lin, vec3(0.20, 0.175, 0.145)); // never under 4.5:1 against the dark
        out_colour = vec4(shown(lin), 1.0) * face + out_colour * (1.0 - face);
    }
    if (rows == 1) { // the colon: two small moons
        for (int i = 0; i < 2; i++) {
            vec2 c = origin + vec2(1.945 * unit, cell_size.y * (0.36 + 0.30 * float(i)));
            float r = unit * 0.105;
            vec2 p = (px - c) / r * vec2(1.0, -1.0);
            float dd = length(p), cover = clamp((1.0 - dd) * r + 0.5, 0.0, 1.0);
            if (cover <= 0.0) continue;
            vec3 n = normalize(vec3(p, sqrt(max(1.0 - dd * dd, 0.0))));
            vec3 lin = vec3(0.55, 0.51, 0.45) * (sun * max(dot(n, lf), 0.0) + 0.22) * (0.5 + land(p * 0.2 + float(i) * 0.4).g);
            out_colour = vec4(shown(lin), 1.0) * cover + out_colour * (1.0 - cover);
        }
    }
    colour = out_colour * mix(1.0, 0.7, f.views.z); // behind apps it stands back
}
