#version 450
#extension GL_GOOGLE_include_directive : require
#include "cast.glsl"
// The full size pass: the glass and what is in it, over the half size pass.
layout(location = 0) out vec4 colour;

vec3 behind(vec2 px) { return unpack_light(textureLod(earlier, px / f.screen.xy, 0.0).rgb); }

// What a polished surface mirrors towards `r` (x right, y down, z to the eye).
vec3 environment(vec3 r, vec2 px) {
    r.xy += TILT * 0.22 + (px / f.screen.x - vec2(0.5, 0.8)) * vec2(0.22, 0.13);
    r = normalize(r);
    vec3 tone = window_tone();
    vec3 c = vec3(0.010, 0.0065, 0.005);
    // The window: upper left, two panes by three.
    vec3 wz = normalize(vec3(-0.66, -0.58, 0.46)), wx = normalize(cross(vec3(0, 1, 0), wz)), wy = cross(wz, wx);
    float facing_it = dot(r, wz);
    if (facing_it > 0.25) {
        vec2 a = vec2(dot(r, wx), dot(r, wy)) / facing_it;
        vec2 box = smoothstep(vec2(0.50, 0.62), vec2(0.38, 0.50), abs(a));
        float bars = smoothstep(0.010, 0.045, abs(a.x)) * smoothstep(0.010, 0.045, abs(abs(a.y) - 0.19));
        float wet = 1.0 - RAIN * 0.45 * smoothstep(0.45, 0.75, noise(vec2(a.x * 34.0, a.y * 7.0 - WET_CLOCK * 1.4)));
        c += tone * box.x * box.y * (0.25 + 0.75 * bars) * wet * 3.2 * mix(1.0, 0.55, CLOUD);
    }
    // A tall soft strip on the right and a low bounce from the floor, warmer.
    c += mix(vec3(0.75, 0.42, 0.28), vec3(0.9, 0.40, 0.12), NIGHT) * bump(atan(r.x, r.z), 1.25, 0.16) * smoothstep(0.85, 0.2, abs(r.y)) * 0.85;
    c += tone * bump(atan(r.x, r.z), -1.45, 0.10) * smoothstep(0.7, 0.2, abs(r.y)) * 0.9;
    c += tone * bump(r.y, -0.93, 0.09) * 0.8;
    c += vec3(0.22, 0.075, 0.035) * bump(r.y, 0.8, 0.22);
    return c;
}

// ---------------------------------------------------------------- the glass

float surface_y(Body b, float x) {
    float a = f.own[5].y + b.wave;
    return b.level + f.own[5].x * (x - b.centre)
        + a * (sin(x / (b.unit * 17.0) + f.own[5].z) * 0.7 + 0.3 * sin(x / (b.unit * 7.0) - f.own[5].z * 1.7));
}

float bubbles(vec2 px, Body b, float ys) {
    float u = b.unit, lit = 0.0;
    for (int i = 0; i < 8 && float(i) < b.agents; i++) {
        float fi = float(i);
        float x = b.centre + (fract(fi * 0.618 + 0.21) - 0.5) * u * 40.0;
        float step_y = u * 7.5;
        float rise = f.screen.z * u * (9.0 + fract(fi * 0.37) * 4.0);
        float n = floor((px.y + rise) / step_y);
        float seed = hash(vec2(n, fi));
        vec2 c = vec2(x + (seed - 0.5) * u * 2.6 + sin(px.y / (u * 6.0) + fi * 2.0) * u * 1.1,
                      (n + 0.5 + (seed - 0.5) * 0.4) * step_y - rise);
        float r = u * (0.55 + 0.9 * fract(seed * 7.3));
        float l = length(px - c) / r;
        float ring = bump(l, 0.85, 0.28) * (0.35 + 0.65 * smoothstep(-0.3, 1.0, dot((px - c) / r, vec2(0.45, 0.75))));
        ring += bump(length((px - c) / r - vec2(-0.35, -0.4)), 0.0, 0.28) * 1.4;
        lit += ring * smoothstep(0.0, u * 6.0, px.y - ys);
    }
    return lit;
}

// The glass object over `back` at `px`. Only for pixels inside it (d < 1).
vec3 glass(vec2 px, Body b, vec3 back) {
    float u = b.unit, t = max(-b.d, 0.0);
    vec2 g = b.g;
    vec2 to_light = normalize(vec2(-0.62, -0.78) + TILT * 0.5);
    float facing = dot(g, to_light);
    float w = b.wall;
    // The outer profile: round over a bevel, then flat.
    float k = clamp(t / (w * 2.0), 0.0, 1.0);
    float slant = (1.0 - k) * (1.0 - k * 0.35);
    vec2 n = g * min(slant, 0.985);
    float nz = sqrt(max(1.0 - dot(n, n), 0.0));
    float cav = t - w;
    float c = clamp(cav / (u * 4.6), 0.0, 1.0);
    float high = sqrt(c * (2.0 - c));
    // The cavity's own round side, seen from within.
    vec2 nc = -g * pow(1.0 - c, 2.0) * 0.92;
    float ncz = sqrt(max(1.0 - dot(nc, nc), 0.0));

    // The room through it, bent.
    vec3 through = behind(px - n * w * 2.6 - nc * u * 3.0 * step(0.0, cav)) * 0.92;
    through += vec3(0.0042, 0.0028, 0.0022) * window_tone();
    through *= 1.0 - 0.40 * bump(k, 0.62, 0.2); // the dark turn of the wall

    float ys = surface_y(b, px.x);
    float below = px.y - ys;
    float half_e = u * 1.25 * smoothstep(0.0, u * 2.6, cav) + 0.6;
    float inner = smoothstep(-0.8, 0.8, cav);
    float wet = smoothstep(-half_e - 0.8, -half_e + 0.8, below) * step(b.level, f.screen.y * 2.0);
    float breath = 1.0 + b.pulse * 1.15;
    vec3 col = through;

    // The air over the liquid: the far side of the tube catches a little light.
    col += window_tone() * 0.028 * bump(c, 0.55, 0.3) * max(-facing, 0.0) * inner * (1.0 - wet);

    if (wet > 0.0) {
        float deep = clamp((px.y - ys) / max(b.foot - b.level, 1.0), 0.0, 1.0);
        // Thin at the sides of the cavity, so light gets through; thick in the middle, so it doesn't.
        float thin = pow(1.0 - c, 1.6);
        float drop = (px.y - b.level) / max(b.foot - b.level, 1.0);
        vec3 liquid = mix(vec3(0.135, 0.001, 0.004), vec3(0.045, 0.0, 0.0015), smoothstep(0.0, 0.55, drop));
        liquid = mix(liquid, vec3(0.15, 0.001, 0.005), smoothstep(0.55, 1.0, drop) * 0.8);
        // Broad, uneven shading, as light does in a thick fluid.
        float cloud = noise(vec2((px.x - b.centre) / (u * 13.0) + 3.0, px.y / (u * 37.0)));
        liquid *= 0.55 + 0.90 * cloud;
        float out_side = smoothstep(-0.3, 1.0, dot(g, normalize(vec2(0.45, 0.9))));
        liquid += RED * thin * (0.10 + 0.75 * out_side);
        liquid += RED_HOT * bump(cav, u * 1.1, u * 0.85) * (0.04 + 0.62 * out_side * out_side);
        liquid += RED * 0.30 * bump(cav, u * 5.2, u * 1.7) * out_side;
        // Where the light leaves at the foot it pools, broken by the curve of the glass.
        float pool = smoothstep(0.62, 1.0, deep) * smoothstep(0.0, u * 3.0, cav);
        liquid += RED * 0.42 * pool * smoothstep(0.25, 0.85, noise(vec2(px.x / (u * 6.0), px.y / (u * 4.0))));
        liquid *= breath;
        liquid += RED * 0.22 * b.pulse;
        // Seen from a little above: the surface is a thin lens, lighter than the body.
        float top = (1.0 - smoothstep(half_e - 0.8, half_e + 0.8, below));
        float across = clamp(below / half_e * 0.5 + 0.5, 0.0, 1.0);
        vec3 skin = mix(RED * 0.20, RED * 0.52, across) * breath;
        skin += window_tone() * 0.09 * smoothstep(0.55, 1.0, noise(vec2(px.x / (u * 9.0) + f.own[5].z * 0.2, across * 2.0)));
        liquid = mix(liquid, skin, top);
        // The meniscus, front and back.
        float front = bump(below, half_e, max(u * 0.30, 0.9)), rear = bump(below, -half_e, max(u * 0.22, 0.8));
        liquid += (RED_HOT * 0.75 + vec3(0.35, 0.20, 0.15)) * front;
        liquid += (RED_HOT * 0.55 + vec3(0.14, 0.09, 0.07)) * rear;
        if (b.agents > 0.0 && below > half_e)
            liquid += (vec3(0.85, 0.22, 0.16) * 0.55) * bubbles(px, b, ys);
        col = mix(col, liquid, wet * inner);
        // The red runs on into the wall of the glass.
        col += RED * (0.11 + 0.20 * max(-facing, 0.0) + 0.35 * bump(k, 0.8, 0.2)) * (1.0 - inner) * smoothstep(-half_e, half_e * 2.5, below) * step(b.level, f.screen.y * 2.0) * breath;
    }

    // What the outer surface and the cavity's side mirror.
    float F = 0.045 + 0.955 * pow(1.0 - nz, 3.0);
    vec3 r = vec3(2.0 * nz * n, 2.0 * nz * nz - 1.0);
    col = col * (1.0 - F * 0.7) + environment(r, px) * F * 0.95;
    vec3 rc = vec3(2.0 * ncz * nc, 2.0 * ncz * ncz - 1.0);
    float Fc = 0.02 + 0.8 * pow(1.0 - ncz, 2.2);
    col += environment(rc, px) * Fc * inner * mix(vec3(0.55), vec3(0.45, 0.10, 0.08), wet);
    // A broad sheen across the flat of the wall.
    col += window_tone() * 0.10 * pow(max(dot(n, to_light), 0.0), 6.0);
    col += window_tone() * 1.6 * pow(max(dot(vec3(n, nz), normalize(vec3(-0.50, -0.62, 0.60))), 0.0), 90.0);

    // The window stands in the rounded walls as long upright lights, left strong, right warm and faint.
    float lean = dot(g, normalize(vec2(-1.0, -0.22 + TILT.y * 0.3)));
    float along = 0.35 + 0.65 * smoothstep(0.30, 0.75, noise(vec2(px.x / (u * 30.0), px.y / (u * 19.0) + TILT.x)));
    col += window_tone() * 1.25 * bump(t, w * 0.80, w * 0.20) * smoothstep(0.62, 0.99, lean) * along * along;
    col += window_tone() * 0.30 * bump(t, w * 1.9, w * 0.5) * smoothstep(0.4, 0.95, lean) * along * (1.0 - wet * 0.6);
    col += window_tone() * 0.16 * bump(cav, u * 2.4, u * 1.3) * smoothstep(0.3, 0.95, lean) * along * mix(vec3(1.0), vec3(1.2, 0.3, 0.25), wet);
    col += vec3(0.55, 0.22, 0.12) * 0.30 * bump(t, w * 0.5, w * 0.22) * smoothstep(0.55, 0.98, -lean) * along;
    // Glass lit from the side is never quite clear.
    col += window_tone() * 0.014 * (1.0 - smoothstep(0.0, 0.62, (px.x + px.y * 0.35) / f.screen.x - 0.1)) * (1.0 - wet * 0.8);

    float shine = dot(vec3(n, nz), normalize(vec3(-0.66, -0.50, 0.56) + vec3(TILT * 0.3, 0.0)));
    float broken = smoothstep(0.40, 0.62, noise(vec2(px.x / (u * 9.0) + TILT.x * 2.0, px.y / (u * 12.0))));
    col += mix(window_tone(), vec3(1.0), 0.5) * 2.4 * smoothstep(0.962, 0.995, shine) * broken;
    col += vec3(1.0, 0.45, 0.32) * 0.9 * smoothstep(0.965, 0.996, dot(vec3(n, nz), normalize(vec3(0.75, 0.42, 0.52)))) * broken;

    // The window itself, small and hard in the upper shoulders: a pane, a bar, a pane.
    float up = dot(g, normalize(vec2(-0.75, -0.66) + TILT * 0.25));
    float place = (px.y + px.x * 0.3) / (u * 17.0) + TILT.x * 1.5;
    float pane = smoothstep(0.02, 0.10, fract(place)) * smoothstep(0.34, 0.24, fract(place))
        + smoothstep(0.40, 0.46, fract(place)) * smoothstep(0.60, 0.52, fract(place));
    float lit_here = smoothstep(0.45, 0.75, noise(vec2(px.x / (u * 23.0) + 4.0, px.y / (u * 31.0))));
    col += mix(window_tone(), vec3(1.0), 0.6) * 1.8 * pane * lit_here * smoothstep(0.80, 0.97, up)
        * smoothstep(w * 0.25, w * 0.55, t) * smoothstep(w * 1.35, w * 0.9, t);

    // The bright lines of the edges: outside, and where the cavity begins.
    float fine = max(u * 0.33, 0.85) + b.soft * 0.7;
    float outer = 0.05 + 0.85 * pow(max(facing, 0.0), 2.0) + 0.36 * pow(max(-facing, 0.0), 3.0) + 0.12 * sq(g.x);
    outer *= 0.55 + 0.65 * noise(px / (u * 21.0));
    vec3 edge = mix(vec3(1.0, 0.74, 0.60), window_tone(), 0.4);
    col += edge * outer * bump(t, fine * 1.3, fine);
    float within = 0.06 + 0.34 * pow(max(-facing, 0.0), 2.0) + 0.17 * pow(max(facing, 0.0), 2.0);
    within *= 0.35 + 0.95 * noise(px / (u * 15.0) + 9.0);
    col += mix(edge, vec3(1.0, 0.16, 0.10), wet) * within * bump(cav, 0.0, fine);
    col *= 1.0 - 0.42 * bump(cav, fine * 2.1, fine * 1.1);
    col *= 1.0 - 0.25 * bump(t, fine * 3.4, fine * 1.4);
    return col;
}

// ---------------------------------------------------------------- the whole picture

Body digit_body(int i, float d, vec2 g) {
    float u = f.own[i].w * 1.4;
    Body b;
    b.d = d; b.g = g; b.unit = u; b.wall = u * 3.0;
    b.level = f.own[4][i]; b.centre = f.own[i].x; b.foot = f.own[i].y + 66.0 * f.own[i].w;
    b.pulse = PULSE; b.agents = f.counts.y; b.wave = 0.0; b.soft = 0.0;
    return b;
}

// The glass of a digit (`i` is 0 to 3) or of the low vessel (`i` below 0), as it is now.
Body sculpture_body(int i, float d, vec2 g) {
    Body body = digit_body(max(i, 0), d, g);
    vec4 b = box_now();
    float shrunk = min(b.z / f.own[8].z, b.w / f.own[8].w);
    body.soft = min(sunk() * f.screen.x * 0.010, f.own[10].w * shrunk * 2.5);
    if (i < 0) {
        body.unit = b.w / 34.0;
        body.level = b.y + b.w * 0.12;
        body.centre = b.x;
        body.foot = b.y + b.w;
        body.wave += body.unit * 1.6;
    } else {
        body.unit *= shrunk;
        body.level = level_of(i);
        body.centre = b.x + (body.centre - f.own[8].x) * b.z / max(f.own[8].z, 1.0);
        body.foot = b.y + (body.foot - f.own[8].y) * b.w / max(f.own[8].w, 1.0);
    }
    body.wall = body.unit * 3.0;
    return body;
}

float level_near(int i) { return i < 0 ? box_now().y + box_now().w * 0.12 : level_of(i); }

// One of the two shapes over `c`: the digits, or the vessel they become. `share` is how much of it is there.
vec3 piece(vec2 px, vec3 c, bool vessel, float share, inout float inside, inout vec2 way) {
    float u = UNIT, w = f.screen.x, sh = sunk(), soft = min(sh * w * 0.010, u * 2.5 * min(box_now().w / f.own[8].w, 1.0));
    vec2 g;
    int i = -1;
    float d = vessel ? vessel_at(px, g) : digits_at(px, g, i);
    if (d < inside) { inside = d; way = g; }
    // The back face, seen past the front: it gives the block its depth.
    vec2 away = (vec2(w * 0.5, f.screen.y * 0.40) - px) * 0.030;
    vec2 gb = g;
    int j = i;
    float db = 1e4;
    if (d > -u * 12.0 && d < u * 14.0 && sh < 1.0) db = vessel ? vessel_at(px - away, gb) : digits_at(px - away, gb, j);
    if (db < 1.0 && d > -1.0) {
        float facing = dot(gb, normalize(vec2(-0.62, -0.78)));
        float t = max(-db, 0.0);
        vec3 side = c * 0.9 + vec3(0.006, 0.004, 0.003);
        float wet = smoothstep(-u * 1.5, u * 1.5, px.y - level_near(j));
        side += mix(vec3(0.55, 0.38, 0.30), RED * 0.9, wet) * bump(t, u * 0.8, u * 0.55) * (0.10 + 0.55 * sq(facing));
        side += RED * 0.10 * wet;
        c = mix(c, side, smoothstep(0.8, -0.8, db) * share * (1.0 - sh));
    }
    if (d < 1.0 + soft) {
        Body b = sculpture_body(i, min(d, 0.0), g);
        vec3 front = glass(px, b, c);
        // The back rim shows through the front.
        float t = -db;
        float wet = smoothstep(-u * 1.5, u * 1.5, px.y - b.level);
        if (db < 0.0)
            front += mix(vec3(0.34, 0.24, 0.19), RED * 0.55, wet) * bump(t, u * 1.0, u * 0.55)
                * (0.12 + 0.5 * sq(dot(gb, normalize(vec2(0.62, 0.78))))) * smoothstep(b.wall, b.wall * 1.6, -d);
        // Sunk, it is out of focus and in the dim.
        front = mix(front, front * 0.55, sh);
        c = mix(c, front, smoothstep(0.7 + soft, -0.7 - soft, d) * share);
    }
    return c;
}

vec3 tone(vec3 c, vec2 px) {
    // Soft shoulder, sRGB, a grain of dither.
    c = max(c, 0.0);
    c = mix(c, 1.0 - 0.45 * exp(-(c - 0.55) / 0.45), step(0.55, c));
    c = mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
    return c + (hash(px) - 0.5) / 255.0;
}

void main() {
    vec2 px = gl_FragCoord.xy;
    float u = UNIT, w = f.screen.x, floor_y = floor_now();
    float there = f.own[10].z, sh = sunk(), k = vessel_share();
    vec3 c = behind(px);
    vec4 box = box_now();
    vec2 g = vec2(0.0, -1.0);
    float d = 1e4;
    if (there > 0.0 && all(lessThan(abs(px - box.xy), box.zw + u * 14.0))) {
        float standing_share = there * (1.0 - smoothstep(0.30, 0.85, k));
        float vessel_in = there * smoothstep(0.10, 0.70, k);
        if (standing_share > 0.0) c = piece(px, c, false, standing_share, d, g);
        if (vessel_in > 0.0) c = piece(px, c, true, vessel_in, d, g);
    }
    for (int m = 0; m < 12; m++) {
        if (!drawn_mark(m)) continue;
        vec2 h;
        Body b;
        float e = mark_shape(m, px, h, b);
        if (e < 1.0) c = mix(c, glass(px, b, c), smoothstep(0.7, -0.7, e) * f.kinds[m].y);
    }
    // A hint of the pet through the glass beside them, bent.
    if (f.pet.w > 0.0 && d < 0.0 && sh < 1.0) {
        float tall = f.pet.y * f.screen.y;
        vec2 p = (px + g * u * 7.0 - vec2(w * 0.5, f.pet.x * f.screen.y - tall * 0.55)) / tall;
        c += RED_HOT * f.pet.w * 0.20 * exp(-dot(p, p) * 3.2) * (0.35 + 0.65 * smoothstep(u * 8.0, 0.0, -d));
    }
    colour = vec4(tone(c, px), 1.0);
}
