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

// The loose drops of lacquer on the page, over `c`: a small shadow, the round, one soft highlight.
vec3 drops(vec3 c) {
    for (int i = 0; i < MARKS; i++) {
        vec4 d = drop_of(i);
        if (d.w <= 0.0) continue;
        vec2 half_ = d.z * vec2(1.0, 0.87), q = (place - d.xy) / half_;
        if (!(dot(q, q) <= 7.0)) continue; // so that a NaN skips too
        vec2 cast_ = (place - d.xy - d.z * vec2(0.18, 0.30)) / half_;
        float shade = 0.34 * exp(-max(dot(cast_, cast_) - 0.55, 0.0) * 1.9);
        c = mix(c, vec3(0.30, 0.10, 0.09), shade * d.w);
        float far_ = dot(q, q);
        float in_ = clamp((1.0 - sqrt(far_)) * half_.y / (PIXEL * 1.4) + 0.5, 0.0, 1.0);
        if (in_ <= 0.0) continue;
        vec3 n = vec3(q, sqrt(max(1.0 - far_, 0.0)));
        float lit = clamp(dot(n, vec3(-0.56, -0.62, 0.55)) * 0.6 + 0.45, 0.0, 1.0);
        vec3 ball = mix(vec3(0.300, 0.0015, 0.008), vec3(0.720, 0.0090, 0.022), lit);
        ball += vec3(0.30, 0.02, 0.02) * pow(clamp(dot(n.xy, vec2(0.45, 0.65)), 0.0, 1.0), 2.0) * (1.0 - n.z);
        vec2 g = (q - vec2(-0.30, -0.40)) * vec2(1.0, 1.35);
        ball = mix(ball, vec3(1.0, 0.86, 0.84), 0.80 * exp(-dot(g, g) * 11.0));
        ball *= mix(1.0, 0.88, f.who.w);
        c = mix(c, encode(season_lacquer(ball)), in_ * d.w);
    }
    return c;
}

void main() {
    vec2 uv = gl_FragCoord.xy / f.screen.xy;
    vec2 here = field_at(uv);
    float d = here.x;
    vec3 white = int(f.who.z) == PET_SNOW ? vec3(0.87, 0.93, 1.0) : mix(vec3(1.0, 0.985, 0.975), vec3(1.0, 0.91, 0.77), f.who.w);
    float grain = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715)))) - 0.5;
    float ink = ink_at(place, PIXEL * 0.75) * f.views.x;
    float cover = clamp(0.5 - d / (PIXEL * 1.4), 0.0, 1.0);

    vec3 page = vec3(0.0);
    if (cover < 1.0) {
        page = page_at(place);
        if (d < OUTSIDE - 0.004) {
            // The shadow falls down and to the right: soft and wide, tighter where it nearly touches, and faintly red
            // with the light the lacquer throws back.
            float far_ = far_at(uv - vec2(0.030, 0.046 / HIGH)), by = far_at(uv - vec2(0.010, 0.016 / HIGH));
            float soft = 1.0 - smoothstep(-0.055, 0.075, far_);
            float tight = 1.0 - smoothstep(-0.020, 0.030, by);
            float shade = (0.17 * soft + 0.17 * tight) * smoothstep(OUTSIDE - 0.004, OUTSIDE - 0.05, d);
            page = mix(page, vec3(0.30, 0.10, 0.09), shade * (1.0 - 0.2 * f.who.w));
            float bounce = exp(-max(d, 0.0) / 0.022) * (0.35 + 0.65 * soft);
            page = mix(page, season_lacquer(vec3(0.86, 0.10, 0.11)), bounce * 0.085);
        }
        page = mix(page, vec3(17.0, 16.0, 16.0) / 255.0, ink);
    }
    if (cover <= 0.0) {
        colour = vec4(drops(page) + grain / 255.0, 1.0);
        return;
    }

    // The outward way, from the field about us; then the round of the liquid: flat on top, falling away at the rim.
    // A step as wide as a good part of the body smooths the ridges where pieces meet into one round.
    vec2 step_ = max(6.0, 0.30 * here.y * f.screen.x) / f.screen.xy;
    vec2 slope_of = vec2(far_at(uv + vec2(step_.x, 0.0)) - far_at(uv - vec2(step_.x, 0.0)),
                         far_at(uv + vec2(0.0, step_.y)) - far_at(uv - vec2(0.0, step_.y)));
    float steep = length(slope_of) / (2.0 * step_.x);
    vec2 out_ = slope_of / max(length(slope_of), 1e-6);
    float thick = max(here.y, 0.004);
    float o = clamp((thick + d) / thick, 0.0, 1.0);
    // Where two sides meet the way out turns over; there the surface is level.
    // A full round: the windows lie along the body, not only on its edge.
    float tilt = pow(o, 1.12) * 0.975 * smoothstep(0.10, 0.80, steep);
    vec3 n = vec3(out_ * tilt, sqrt(1.0 - tilt * tilt));
    // It is liquid: one slow broad swell crosses it, so the windows in it are never ruled lines.
    float t = TIME;
    vec2 ripple = vec2(sin(place.y * 9.0 + place.x * 4.0 - t * 0.35), sin(place.x * 11.0 - place.y * 5.0 + t * 0.27));
    n = normalize(n + vec3(ripple * 0.022 * smoothstep(0.02, 0.07, thick), 0.0));
    float nz = n.z, edge = max(1.0 - nz, 0.0); // a unit vector's z can round to over 1
    vec3 r = normalize(vec3(2.0 * nz * n.xy, 2.0 * nz * nz - 1.0) + vec3(f.mood.zw * 0.30, 0.0));

    // The body is deep colour under a clear coat: nearly wine where it is seen straight into, glowing where light
    // comes through the far side, brighter where it thins.
    vec3 key = normalize(vec3(-0.56, -0.62, 0.55));
    float wrap = clamp(dot(n, key) * 0.5 + 0.5, 0.0, 1.0);
    vec3 body = mix(vec3(0.190, 0.0008, 0.008), vec3(0.640, 0.0040, 0.016), smoothstep(0.30, 0.98, wrap));
    float stream = 0.5 + 0.5 * sin(place.y * 5.3 - place.x * 7.0 - t * 0.22 + 1.7 * sin(place.y * 2.1 + place.x * 3.0));
    body = mix(body, vec3(0.105, 0.0003, 0.005), smoothstep(0.50, 1.0, nz) * smoothstep(0.035, 0.095, thick) * (0.35 + 0.65 * stream) * 0.8);
    float away = clamp(dot(n.xy, -key.xy) * 1.25, 0.0, 1.0);
    // Light that has crossed it gathers on the side away from the key, a little inside the edge.
    float through = away * smoothstep(0.15, 0.55, edge) * (1.0 - smoothstep(0.62, 0.95, edge));
    body += vec3(0.50, 0.006, 0.012) * through;
    body = mix(body, vec3(0.64, 0.006, 0.016), (1.0 - smoothstep(0.008, 0.040, thick)) * 0.75);
    // Round him it opens like a shell: the red he is, lit as he is, deeper where it closes behind him and lighter at the
    // lip, so there is never a dark line round him or round itself.
    float shell = 0.0;
    if (f.own[10].w == 1.0 && f.own[10].z > 0.0) {
        float tall = HIS_TALL * HIGH;
        float by_him = (1.0 - smoothstep(0.50, 0.95, distance(place, vec2(f.own[10].y, HIS_FEET * HIGH - 0.505 * tall)) / tall)) * f.own[10].z;
        vec3 his = mix(vec3(0.360, 0.0022, 0.015), vec3(0.600, 0.0048, 0.022), smoothstep(0.20, 0.95, wrap));
        body = mix(body, his, by_him * 0.9);
        shell = by_him;
    }
    float lip = smoothstep(0.30, 0.80, edge) * (1.0 - smoothstep(0.85, 1.0, edge));
    body = mix(body, vec3(0.760, 0.030, 0.040), lip * (0.30 + 0.45 * shell));

    // Beads inside: glossy lit balls, each with its own window and its shadow in the liquid.
    float bead_shine = 0.0;
    for (int i = 0; i < BEADS; i++) {
        vec4 b = bead[i];
        if (b.z <= 0.0) continue;
        vec2 q = (place - b.xy) / b.z;
        float far_ = dot(q, q);
        if (!(far_ <= 6.0)) continue; // so that a NaN skips too
        vec2 cast_ = q - vec2(0.30, 0.45);
        body *= 1.0 - 0.50 * b.w * exp(-dot(cast_, cast_) * 1.4);
        float in_ = clamp((1.0 - sqrt(far_)) * b.z / (PIXEL * 1.4) + 0.5, 0.0, 1.0) * b.w;
        if (in_ <= 0.0) continue;
        vec3 bn = vec3(q, sqrt(max(1.0 - far_, 0.0)));
        float lit = clamp(dot(bn, key) * 0.6 + 0.4, 0.0, 1.0);
        vec3 ball = mix(vec3(0.36, 0.003, 0.010), vec3(0.93, 0.030, 0.045), lit);
        ball += vec3(0.90, 0.10, 0.08) * pow(clamp(dot(bn.xy, vec2(0.45, 0.65)), 0.0, 1.0), 2.0) * (1.0 - bn.z);
        body = mix(body, ball, in_);
        vec2 g = (q - vec2(-0.34, -0.38)) * vec2(1.0, 1.25);
        bead_shine = max(bead_shine, (1.0 - smoothstep(0.05, 0.13, dot(g, g))) * in_);
    }

    // The figures behind show through, bent by the liquid, darkening it.
    float behind = ink_at(place + n.xy * 0.014, PIXEL * 1.2) * f.views.x;
    body = mix(body, body * 0.13 + vec3(0.004, 0.0, 0.0004), behind * 0.82);

    // The clear coat: a broad soft window up and left with a sharp heart, broken into long patches by the liquid's
    // own swell, a narrow one low on the right, the white room above and the page below.
    float patch_ = smoothstep(0.05, 0.95, 0.5 + 0.50 * sin(place.y * 3.4 - place.x * 2.6 - t * 0.18 + 0.6 * sin(place.y * 1.8 + place.x * 1.4)));
    float broad = window_at(r, vec3(-0.58, -0.48, 0.66), vec3(0.55, -0.80, 0.0), vec2(0.90, 0.30), 0.55);
    float crisp = window_at(r, vec3(-0.62, -0.46, 0.64), vec3(0.55, -0.80, 0.0), vec2(0.45, 0.18), 0.30);
    float low = window_at(r, vec3(0.78, 0.36, 0.50), vec3(-0.35, 1.0, 0.0), vec2(0.55, 0.15), 0.32);
    float roof = window_at(r, vec3(0.05, -0.90, 0.42), vec3(1.0, 0.0, 0.0), vec2(0.60, 0.22), 0.35);
    float fresnel = 0.040 + 0.960 * pow(edge, 5.0);
    float big = smoothstep(0.018, 0.070, thick);
    vec3 c = body;
    c += vec3(0.70, 0.045, 0.055) * broad * (0.35 + 0.55 * patch_);
    c = mix(c, white * 0.95, crisp * smoothstep(0.55, 1.0, patch_) * 0.36 * big);
    c += vec3(0.60, 0.060, 0.060) * low * (0.20 + 0.30 * (1.0 - patch_));
    c += white * roof * (0.04 + fresnel) * 0.45;
    c += vec3(0.80, 0.22, 0.20) * smoothstep(0.20, 0.95, r.y) * fresnel * 0.55;
    float glint = pow(max(dot(r, normalize(vec3(-0.40, -0.66, 0.63))), 0.0), 140.0);
    c += white * glint * smoothstep(0.45, 0.95, patch_) * 0.65 * big;
    c = mix(c, white * 0.96, bead_shine);
    // His shell stays his own red.
    c = mix(season_lacquer(c), c, shell);
    // A gold thread just inside the edge: the ribbon of a present.
    if (f.own[14].w > 0.0) {
        float thread = 1.0 - smoothstep(0.8 * PIXEL, 2.2 * PIXEL, abs(d + 0.0085));
        vec3 gold = mix(vec3(0.42, 0.22, 0.035), vec3(1.0, 0.76, 0.34), smoothstep(0.2, 0.9, wrap * (0.5 + 0.5 * patch_)));
        c = mix(c, gold, thread * f.own[14].w * (1.0 - shell));
    }
    c *= mix(1.0, 0.88, f.who.w);
    vec3 done = encode(c);
    colour = vec4(drops(mix(page, done, cover)) + grain / 255.0, 1.0);
}
