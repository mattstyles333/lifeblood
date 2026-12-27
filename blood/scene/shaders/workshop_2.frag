#version 450
#extension GL_GOOGLE_include_directive : require
#include "workshop.glsl"
layout(location = 0) in vec2 pixel;
layout(location = 1) flat in int quad;
layout(location = 0) out vec4 colour;

// How many pixels inside the time's ink a place of the clock's box is (below 0: outside). Each digit is a
// card on a spindle: a changed one turns over, the old one leaving on the way down.
float time_px(vec2 at) {
    vec2 size = f.clock.zw * f.screen.xy;
    float wide = min(size.x / 3.02, size.y * 1.55 * CELL.x / CELL.y), high = wide * CELL.y / CELL.x;
    at -= f.clock.xy * f.screen.xy + vec2(0.5 * (size.x - wide * 3.60), 0.5 * (size.y - high));
    float inside = -1e4;
    for (int i = 0; i < 4; i++) {
        vec2 cell = vec2(at.x - wide * (0.76 * float(i) + (i > 1 ? 0.32 : 0.0)), at.y) / vec2(wide, high);
        if (cell.x < 0.0 || cell.x > 1.0) continue;
        int shift = 12 - 4 * i;
        int now = (int(f.digits.x) >> shift) & 15, before = (int(f.digits.y) >> shift) & 15;
        int which = now;
        if (now != before && f.digits.z < 1.0) {
            float turn = smoothstep(0.0, 1.0, f.digits.z) * 3.14159265;
            which = turn < 1.5707963 ? before : now;
            cell.y = 0.5 + (cell.y - 0.5) / max(abs(cos(turn)), 0.02);
        }
        inside = max(inside, digit_distance(which, cell) * wide / CELL.x);
    }
    for (int i = 0; i < 2; i++) {
        vec2 dot_at = vec2(wide * 1.80, high * (0.39 + 0.27 * float(i)));
        inside = max(inside, wide * 0.105 - length(at - dot_at));
    }
    return inside;
}

// Its coverage there, with edges `soft` pixels wide.
float time_at(vec2 at, float soft) { return clamp(time_px(at) / soft + 0.5, 0.0, 1.0); }

void main() {
    float night = night_amount();
    if (quad == 0) {
        vec2 size = vec2(f.own[7].y * f.screen.y) * vec2(1.15, 0.22);
        vec2 q = (pixel - (vec2(f.own[6].z * f.screen.x, f.own[7].x * f.screen.y) - vec2(0.0, size.y * 0.05))) / size * 2.0;
        float r = length(q);
        float a = (exp(-r * r * 3.2) * 0.34 + exp(-r * r * 14.0) * 0.20);
        colour = vec4(vec3(0.10, 0.065, 0.035) * a, a) * mix(0.45, 1.0, f.views.x) * f.own[6].w * (1.0 - smoothstep(0.0, 0.5, f.views.z));
        return;
    }
    if (f.clock.z <= 0.0) discard;
    float unit = f.screen.x;
    float depth = unit * 0.016; // how far the numerals stand out
    vec2 fall = normalize(vec2(0.55, 1.0));
    float inside = time_px(pixel);
    float face = clamp(inside + 0.5, 0.0, 1.0);
    vec2 size = f.clock.zw * f.screen.xy;
    float wide = min(size.x / 3.02, size.y * 1.55 * CELL.x / CELL.y), high = wide * CELL.y / CELL.x;
    // Where the face covers, nothing under it is seen.
    float side = 0.0, shade = 0.0, peg = 0.0, shine = 0.0;
    // The sides: the same shape swept down and to the right. No ink lies within their depth of a pixel this far outside
    // it; a turning card is squeezed, so then every pixel looks. (A cell's blank margin is 12 texels: deeper than that,
    // the sweep could come from a cell this pixel is not in.)
    bool far = inside < -(depth + 4.0) && depth + 4.0 < wide * 10.0 / CELL.x && f.digits.z >= 1.0;
    if (face < 1.0 && !far) {
        for (int i = 1; i <= 7 && side < 1.0; i++) side = max(side, time_at(pixel - fall * depth * float(i) / 7.0, 1.0));
    }
    if (face < 1.0 && side < 1.0) {
        shade = time_at(pixel - fall * depth - vec2(unit * 0.012, unit * 0.022), unit * 0.030);
        // Each figure stands on two thin steel feet.
        vec2 local = pixel - f.clock.xy * f.screen.xy - vec2(0.5 * (size.x - wide * 3.60), 0.5 * (size.y - high));
        for (int i = 0; i < 4; i++) {
            float mid = wide * (0.76 * float(i) + (i > 1 ? 0.32 : 0.0) + 0.50);
            vec2 d = vec2(local.x - mid, local.y - high * 0.885);
            float post = clamp(wide * 0.030 - abs(d.x) + 0.5, 0.0, 1.0) * step(0.0, d.y) * step(d.y, high * 0.070);
            float foot = clamp(wide * 0.085 - abs(d.x) + 0.5, 0.0, 1.0) * step(high * 0.055, d.y) * step(d.y, high * 0.085);
            float here = max(post, foot);
            float across = (d.x + wide * 0.012) / (wide * 0.022);
            if (here > peg) shine = exp(-across * across);
            peg = max(peg, here);
        }
    }
    // A lit edge along the top of the face.
    float edge = face > 0.0 ? face * (1.0 - time_at(pixel - vec2(1.0, unit * 0.0035), 1.0)) : 0.0;

    float down = clamp((pixel.y - f.clock.y * f.screen.y) / (f.clock.w * f.screen.y), 0.0, 1.0);
    vec3 ink = mix(vec3(0.150, 0.138, 0.128), vec3(0.075, 0.068, 0.063), down);
    vec3 flank = vec3(0.30, 0.265, 0.23);
    vec3 glint = vec3(0.45, 0.41, 0.36);
    ink = mix(ink, mix(vec3(0.97, 0.93, 0.86), vec3(0.91, 0.85, 0.76), down), night);
    flank = mix(flank, vec3(0.45, 0.33, 0.23), night);
    glint = mix(glint, vec3(1.0, 0.98, 0.93), night);
    ink = mix(ink, glint, edge * 0.8);

    float a = shade * 0.22 * (1.0 - night * 0.3);
    vec3 c = vec3(0.12, 0.08, 0.05) * a;
    vec3 steel = mix(vec3(0.34, 0.31, 0.29), vec3(0.93, 0.90, 0.86), shine) * mix(1.0, 0.45, night);
    c = c * (1.0 - peg) + steel * peg;
    a = a * (1.0 - peg) + peg;
    c = c * (1.0 - side) + flank * side;
    a = a * (1.0 - side) + side;
    c = c * (1.0 - face) + ink * face;
    a = a * (1.0 - face) + face;
    float show = 1.0 - smoothstep(0.0, 0.5, f.views.w);
    colour = vec4(c, a) * show;
}
