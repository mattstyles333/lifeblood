#version 450
#extension GL_GOOGLE_include_directive : require
#include "strand_shape.glsl"
#include "strand_light.glsl"
#include "strand_digits.glsl"
// The page, the time on it, the soft shadow, and the lacquer: deep red with its colour in its depth, under a hard clear
// coat that mirrors long soft windows. Its outline and its roundness come from the field drawn at half size.
layout(location = 0) in vec2 place;
layout(location = 1) flat in vec4 bead[BEADS];
layout(location = 0) out vec4 colour;

// The field is filtered here, from the texels themselves: the hardware's own filtering keeps only 8 bits of each
// byte, which makes a distance split over two of them ripple.
float among(vec4 g, vec2 t) { return mix(mix(g.w, g.z, t.x), mix(g.x, g.y, t.x), t.y); }

float far_at(vec2 uv) {
    vec2 size = vec2(textureSize(earlier, 0)), p = uv * size - 0.5;
    vec2 q = (floor(p) + 1.0) / size;
    vec4 v = textureGather(earlier, q, 0) * 65280.0 + textureGather(earlier, q, 1) * 255.0;
    return OUTSIDE - among(v, fract(p)) / 65535.0 * (OUTSIDE + INSIDE);
}

// Distance and thickness at `uv`.
vec2 field_at(vec2 uv) {
    vec2 size = vec2(textureSize(earlier, 0)), p = uv * size - 0.5;
    vec2 q = (floor(p) + 1.0) / size;
    return vec2(far_at(uv), among(textureGather(earlier, q, 2), fract(p)) * THICK);
}

// A soft window far away, seen in the coat: an oblong toward `toward`, long along `up`.
float window_at(vec3 r, vec3 toward, vec3 up, vec2 half_, float soft) {
    vec3 c = normalize(toward);
    vec3 u = normalize(up - c * dot(up, c)), v = cross(c, u);
    float facing = dot(r, c);
    if (facing <= 0.1) return 0.0;
    vec2 q = abs(vec2(dot(r, u), dot(r, v)) / facing) - half_;
    float out_ = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0);
    return 1.0 - smoothstep(-soft, soft, out_);
}

// The loose drops of resin, over `c`: a small dark bead and one sharp light. Not on Home, whose words stand alone.
vec3 drops(vec3 c) {
    if (f.views.y <= 0.0) return c;
    for (int i = 0; i < MARKS; i++) {
        vec4 d = drop_of(i);
        d.w *= f.views.y;
        if (d.w <= 0.0) continue;
        vec2 half_ = d.z * vec2(1.0, 0.87), q = (place - d.xy) / half_;
        float far_ = dot(q, q);
        if (!(far_ <= 1.2)) continue; // so that a NaN skips too
        float in_ = clamp((1.0 - sqrt(far_)) * half_.y / (PIXEL * 1.4) + 0.5, 0.0, 1.0);
        if (in_ <= 0.0) continue;
        vec3 n = vec3(q, sqrt(max(1.0 - far_, 0.0)));
        float lit = clamp(dot(n.xy, vec2(0.45, 0.65)), 0.0, 1.0);
        vec3 ball = vec3(0.012, 0.0002, 0.0006) + vec3(0.42, 0.004, 0.010) * lit * lit * (1.0 - n.z * 0.6);
        vec2 g = (q - vec2(-0.34, -0.42)) * vec2(1.0, 1.5);
        ball = mix(ball, vec3(1.0, 0.80, 0.76), 0.85 * exp(-dot(g, g) * 16.0));
        c = mix(c, encode(ball), in_ * d.w);
    }
    return c;
}

float sq(float v) { return v * v; }

void main() {
    vec2 uv = gl_FragCoord.xy / f.screen.xy;
    vec2 here = field_at(uv);
    float d = here.x, day = daylight();
    vec3 white = int(f.who.z) == PET_SNOW ? vec3(0.87, 0.93, 1.0) : mix(vec3(1.0, 0.86, 0.80), vec3(1.0, 0.80, 0.58), day);
    float grain = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715)))) - 0.5;
    float ink = ink_at(place, PIXEL * 0.75) * f.views.x;
    float cover = clamp(0.5 - d / (PIXEL * 1.4), 0.0, 1.0);

    vec3 page = vec3(0.0);
    if (cover < 1.0) {
        page = page_at(place);
        if (day > 0.0 && d < OUTSIDE - 0.004) {
            // By day the window is up and to the right, so the shadow falls down and to the left.
            float far_ = far_at(uv - vec2(-0.034, 0.040 / HIGH)), by = far_at(uv - vec2(-0.010, 0.014 / HIGH));
            float soft = 1.0 - smoothstep(-0.050, 0.070, far_);
            float tight = 1.0 - smoothstep(-0.018, 0.028, by);
            float shade = (0.42 * soft + 0.30 * tight) * smoothstep(OUTSIDE - 0.004, OUTSIDE - 0.05, d);
            page *= 1.0 - shade * day;
        }
        page = mix(page, vec3(251.0, 242.0, 224.0) / 255.0, ink);
    }
    if (cover <= 0.0) {
        // True black stays true: no grain on it.
        colour = vec4(drops(page) + grain / 255.0 * step(0.004, page.r), 1.0);
        return;
    }

    // The outward way, from the field about us; then the round of the resin: flat on top, falling away at the rim.
    // A step as wide as a good part of the body smooths the ridges where pieces meet into one round.
    vec2 step_ = max(6.0, 0.30 * here.y * f.screen.x) / f.screen.xy;
    vec2 slope_of = vec2(far_at(uv + vec2(step_.x, 0.0)) - far_at(uv - vec2(step_.x, 0.0)),
                         far_at(uv + vec2(0.0, step_.y)) - far_at(uv - vec2(0.0, step_.y)));
    float steep = length(slope_of) / (2.0 * step_.x);
    vec2 out_ = slope_of / max(length(slope_of), 1e-6);
    float thick = max(here.y, 0.004);
    float o = clamp((thick + d) / thick, 0.0, 1.0);
    // Where two sides meet the way out turns over; there the surface is level.
    float tilt = pow(o, 1.12) * 0.975 * smoothstep(0.10, 0.80, steep);
    vec3 n = vec3(out_ * tilt, sqrt(1.0 - tilt * tilt));
    // It is liquid: one slow broad swell crosses it, so the lights in it are never ruled lines.
    float t = TIME;
    vec2 ripple = vec2(sin(place.y * 11.0 + place.x * 4.0 - t * 0.35), sin(place.x * 13.0 - place.y * 6.0 + t * 0.27));
    n = normalize(n + vec3(ripple * 0.045 * smoothstep(0.02, 0.06, thick), 0.0));
    float nz = n.z, edge = max(1.0 - nz, 0.0); // a unit vector's z can round to over 1
    vec3 r = normalize(vec3(2.0 * nz * n.xy, 2.0 * nz * nz - 1.0) + vec3(f.mood.zw * 0.30, 0.0));

    // Long stretches are lit and long stretches are lost in the dark, as under one lamp in a black room.
    float along = 0.5 + 0.5 * sin(place.y * 5.1 - place.x * 2.4 - t * 0.14 + 1.3 * sin(place.y * 2.3 + place.x * 3.1));
    float reach = smoothstep(0.10, 0.90, along);
    float sun = day * clamp(1.15 - distance(place, vec2(1.0, 0.25)) * 0.75, 0.0, 1.0);

    // Deep red seen through: nearly black straight into it, burning where the light has crossed to the far side.
    vec3 key = normalize(mix(vec3(-0.62, -0.45, 0.60), vec3(0.62, -0.50, 0.55), day));
    float wrap = clamp(dot(n, key) * 0.5 + 0.5, 0.0, 1.0);
    vec3 body = mix(vec3(0.0030, 0.0, 0.0003), vec3(0.055, 0.0004, 0.0024), pow(wrap, 2.5) * reach);
    float side = dot(out_, normalize(mix(vec2(-0.85, -0.52), vec2(0.80, -0.60), day))) * smoothstep(0.10, 0.80, steep);
    body = mix(body, mix(vec3(0.016, 0.0001, 0.0009), vec3(0.480, 0.0050, 0.010), smoothstep(-0.9, 1.0, side * o) * (0.65 + 0.35 * sun)), day);
    float away = clamp(dot(n.xy, -key.xy) * 1.25, 0.0, 1.0);
    float through = away * smoothstep(0.20, 0.60, edge) * (1.0 - smoothstep(0.66, 0.96, edge));
    body += vec3(0.30, 0.0015, 0.006) * through * (0.12 + 0.88 * reach) * (1.0 + 0.4 * day);
    float lip = smoothstep(0.50, 0.85, edge) * (1.0 - smoothstep(0.88, 1.0, edge));
    body += vec3(0.085, 0.0006, 0.002) * lip * (0.25 + 0.75 * reach);

    // Beads inside, one for each thing at work: dim red balls with one small light each.
    float bead_shine = 0.0;
    for (int i = 0; i < BEADS; i++) {
        vec4 b = bead[i];
        if (b.z <= 0.0) continue;
        vec2 q = (place - b.xy) / b.z;
        float far_ = dot(q, q);
        if (!(far_ <= 1.2)) continue; // so that a NaN skips too
        float in_ = clamp((1.0 - sqrt(far_)) * b.z / (PIXEL * 1.4) + 0.5, 0.0, 1.0) * b.w;
        if (in_ <= 0.0) continue;
        float lit = clamp(dot(q, vec2(0.45, 0.65)), 0.0, 1.0);
        body = mix(body, vec3(0.055, 0.0004, 0.0016) + vec3(0.55, 0.006, 0.016) * lit, in_);
        vec2 g = (q - vec2(-0.34, -0.38)) * vec2(1.0, 1.25);
        bead_shine = max(bead_shine, (1.0 - smoothstep(0.03, 0.10, dot(g, g))) * in_);
    }

    // The clear coat mirrors little but the lamps: two strip lights, narrow and hard, one each side. By day the near
    // one is the window, its bar across it.
    float strip = window_at(r, mix(vec3(-0.66, -0.40, 0.63), vec3(0.64, -0.46, 0.61), day),
                            mix(vec3(0.42, -0.90, 0.0), vec3(0.58, 0.82, 0.0), day), vec2(1.30, 0.045), 0.035);
    float halo = window_at(r, mix(vec3(-0.66, -0.40, 0.63), vec3(0.64, -0.46, 0.61), day),
                           mix(vec3(0.42, -0.90, 0.0), vec3(0.58, 0.82, 0.0), day), vec2(1.30, 0.20), 0.24);
    float back = window_at(r, mix(vec3(0.80, 0.22, 0.55), vec3(-0.78, 0.30, 0.55), day), vec3(0.20, 1.0, 0.0), vec2(0.90, 0.030), 0.045);
    float big = smoothstep(0.016, 0.055, thick);
    float fresnel = 0.040 + 0.960 * pow(edge, 5.0);
    vec3 c = body;
    c += vec3(0.20, 0.0012, 0.005) * halo * (reach * 0.8 + 0.6 * sun);
    c = mix(c, white * 0.90, strip * big * smoothstep(0.42, 0.90, along + 0.45 * sun) * 0.92);
    c += vec3(0.42, 0.010, 0.018) * back * (1.0 - reach * 0.7);
    c += vec3(0.060, 0.0012, 0.002) * fresnel * (0.3 + 0.7 * reach);
    // The long streaks a tube of resin carries on the side of the lamp: broken, sharp at the heart, red around it.
    float run = smoothstep(0.30 - 0.20 * day, 0.80 - 0.20 * day, along + 0.40 * sun);
    float streak = exp(-sq((o - 0.62) / (0.055 + 0.030 * day))) * smoothstep(0.15, 0.85, side) * run * big;
    float thin = exp(-sq((o - 0.84) / 0.030)) * smoothstep(0.30, 0.90, -side) * (1.0 - 0.7 * run) * big;
    c += vec3(0.24, 0.0016, 0.005) * exp(-sq((o - 0.62) / 0.22)) * smoothstep(0.0, 0.9, side) * (0.25 + 0.75 * run);
    c = mix(c, white * 0.95, streak * 0.95);
    c += vec3(0.45, 0.012, 0.020) * thin;
    c += vec3(0.55, 0.060, 0.030) * day * sun * smoothstep(0.2, 1.0, side * o) * big;
    float glint = pow(max(dot(r, key), 0.0), 220.0);
    c += white * glint * smoothstep(0.35, 0.95, reach) * 0.8 * big;
    c = mix(c, white * 0.90, bead_shine * 0.8);
    vec3 done = encode(c);
    colour = vec4(drops(mix(page, done, cover)) + grain / 255.0 * step(0.004, done.r), 1.0);
}
