#version 450
#extension GL_GOOGLE_include_directive : require
#include "cast.glsl"
// The full size pass: the glass and what is in it, over the half size pass.
layout(location = 0) out vec4 colour;

mediump vec3 behind(vec2 px) { return unpack_light(textureLod(earlier, px / f.screen.xy, 0.0).rgb); }

// The liquid at `px`, in a vessel whose surface is at `level` there: `deep` half the air inside (texels), `lower` how
// much the wall is under this place, `u` pixels a texel. Returns its colour and how much of the pixel it takes.
vec4 liquid(vec2 px, float level, float deep, float lower, float height, float u, float pulse, float wall) {
    // Seen from a little above, the surface is a thin ellipse as wide as the air is deep; it climbs the wall a little.
    float ys = level - 2.2 * u * exp(-deep * 0.45);
    float half_e = 0.15 * deep * u;
    if (RAIN > 0.0) half_e *= 1.0 + 0.55 * RAIN;
    float below = px.y - ys;
    float inside = smoothstep(0.25, 1.4, deep);
    float wet = smoothstep(-half_e - 0.7, -half_e + 0.7, below) * inside;
    if (wet <= 0.0) return vec4(0.0);
    float breath = 1.0 + pulse * 0.9;
    // Beer's law: thin near the round wall, where the light gets through; near black where it is thick.
    float thin = exp(-deep * 0.34);
    mediump vec3 c = mix(RED_DEEP, RED, sq(thin) * 0.9 + 0.10);
    c += RED * 0.10 * smoothstep(0.35, 1.0, height);
    // The light leaves through the lower rim.
    c += RED_HOT * lower * (0.30 + 0.70 * thin) * 1.15;
    c += RED * 0.75 * sq(smoothstep(0.45, 1.0, height)) * (0.35 + 0.65 * sqrt(thin));
    c += RED_HOT * exp(-deep * 0.55) * (0.30 + 0.45 * height);
    c += RED_HOT * bump(deep, 3.2, 1.1) * (0.06 + 0.30 * sq(height));
    if (PLAY > 0.0) {
        // Folds of brighter liquid turning over slowly in it.
        float x = px.x / (u * 21.0), turn = SWELL;
        float fold = height * 8.0 + 2.1 * sin(x + turn) + 1.1 * sin(x * 2.3 - turn * 2.0 + height * 5.0);
        float wave = 0.5 + 0.5 * sin(fold), some = 0.35 + 0.65 * sin(x * 0.7 - turn) * sin(x * 0.7 - turn);
        float silk = pow(wave, 6.0) * some, thread = pow(wave, 40.0) * some;
        // The body goes deep between the folds, so they shine.
        c *= 1.0 - 0.55 * PLAY * (1.0 - silk);
        mediump vec3 hot = mix(RED_HOT, vec3(1.0, 0.85, 0.65) * max(RED_HOT.r, max(RED_HOT.g, RED_HOT.b)), 0.45);
        c += (RED_HOT * silk * 0.65 + hot * thread * 0.8) * PLAY * (1.0 - 0.3 * height);
    }
    c *= breath;
    c += vec3(0.6, 0.02, 0.02) * wall * 0.35 * thin;
    // The top face.
    float face = 1.0 - smoothstep(half_e - 0.6, half_e + 0.6, below);
    float across = clamp(below / max(half_e, 0.5) * 0.5 + 0.5, 0.0, 1.0);
    mediump vec3 skin = mix(RED * 0.34, RED * 0.95, sq(across)) * breath
        + window_tone() * 0.05 * smoothstep(0.5, 1.0, noise(vec2(px.x / (u * 16.0) + sin(f.own[5].z * 0.1) * 1.5, across * 1.5)));
    c = mix(c, skin, face);
    if (RAIN > 0.0) {
        // Drops striking the surface: rings that open on it.
        float wide = u * 15.0, n = floor(px.x / wide), h = hash(vec2(n, floor(level / (u * 40.0))));
        float age = fract(WET_CLOCK * (0.7 + 0.5 * h) + h * 5.0);
        float r = length(vec2((px.x - (n + 0.5 + (fract(h * 13.0) - 0.5) * 0.25) * wide) / (u * 7.0), below / max(half_e, 1.0)));
        float thin_ = max(u * 0.5, 1.2) / (u * 7.0);
        float ring = (bump(r, 0.12 + 0.85 * age, thin_ * 1.6) + 0.6 * bump(r, 0.5 * age, thin_ * 1.4)) * (1.0 - age);
        c += (window_tone() * 0.55 + RED_HOT * 0.35) * ring * face * RAIN;
    }
    // Its front lip, a thin bright line, and the far one, fainter.
    float fine = max(u * 0.34, 0.8);
    c += (RED_HOT * 0.90 + window_tone() * 0.14) * bump(below, half_e, fine) * (0.75 + 0.45 * exp(-deep * 0.2));
    c += (RED_HOT * 0.42 + window_tone() * 0.04) * bump(below, -half_e, fine * 0.8);
    return vec4(c, wet);
}

// The time's surface: tipped about `centre` and waving.
float surface(float level, float centre, float x, float u) {
    // Music: two standing waves, their nodes still, swelling and sinking. Wind: a quick ripple.
    float a = (x - centre) / u;
    if (PLAY > 0.0) level += PLAY * u * (9.5 * sin(a / 15.0 + 0.5) * cos(SWELL) + 4.5 * sin(a / 6.5 - 1.0) * cos(2.0 * SWELL + 1.3));
    if (WIND > 0.0) level += WIND * u * 0.9 * sin(a / 4.0 - f.screen.z * 3.0);
    return level + f.own[5].x * (x - centre)
        + f.own[5].y * (sin(x / (u * 22.0) + f.own[5].z) * 0.7 + 0.3 * sin(x / (u * 9.0) - f.own[5].z * 1.7));
}

// One thin stream of small bubbles for a working agent, uneven.
float bubbles(vec2 px, float x, float ys, float u, float seed) {
    float step_y = u * 5.0;
    float rise = f.own[7].w * u * (10.0 + 5.0 * fract(seed * 0.71));
    float n = floor((px.y + rise) / step_y);
    float h = hash(vec2(n, seed));
    if (h < 0.45) return 0.0; // gaps in the stream
    vec2 c = vec2(x + sin((n * step_y - rise) / (u * 7.0) + seed * 3.0) * u * 1.6 + (fract(h * 17.0) - 0.5) * u * 1.4,
                  (n + 0.5 + (fract(h * 31.0) - 0.5) * 0.7) * step_y - rise);
    float r = max(u * (0.18 + 0.62 * sq(fract(h * 7.3))), 1.0);
    vec2 d = (px - c) / r;
    float l = length(d);
    if (l > 1.8) return 0.0;
    return (bump(l, 0.8, 0.3) * (0.4 + 0.6 * smoothstep(-0.3, 1.0, d.y)) + bump(length(d - vec2(-0.3, -0.35)), 0.0, 0.3))
        * smoothstep(0.0, u * 5.0, px.y - ys);
}

// How far from a cell's middle any digit's glass goes, atlas texels.
const vec2 INK_REACH = vec2(57.0, 66.0);

// Beads standing on the glass, one to a cell at most: x the light each gathers, y how much it darkens behind it.
vec2 beads(vec2 px, float u, float size, float share) {
    vec2 q = px / (u * size);
    vec2 cell = floor(q);
    float h = hash(cell + size);
    if (h > share) return vec2(0.0);
    vec2 d = q - cell - 0.5 - (vec2(fract(h * 37.0), fract(h * 91.0)) - 0.5) * 0.45;
    d.y *= 0.85;
    float r = 0.10 + 0.17 * fract(h * 53.0);
    float l = length(d) / r;
    if (l > 1.15) return vec2(0.0);
    vec2 n = d / r;
    // A drop turns the picture over: dark at its upper edge, bright low down, with one sharp glint.
    float low = smoothstep(-0.15, 0.85, n.y) * (1.0 - smoothstep(0.6, 1.05, l));
    float glint = 1.0 - smoothstep(0.06, 0.34, length(n - vec2(-0.32, -0.42)));
    float rim = smoothstep(0.55, 0.95, l) * (1.0 - smoothstep(0.95, 1.15, l));
    return vec2(low * 0.65 + glint * 1.4 + rim * 0.20 * step(n.y, 0.0), rim * step(n.y, 0.3) + 0.25 * (1.0 - smoothstep(0.4, 1.0, l)) * (1.0 - low));
}

// Water on the glass itself.
mediump vec3 wet_glass(mediump vec3 col, vec2 px, float u, float ink) {
    vec2 b = beads(px, u, 6.5, 0.55 * RAIN) + beads(px + 17.0, u, 3.4, 0.45 * RAIN);
    // A few run: a head sliding down, its trail drying behind it.
    float x = px.x / (u * 9.0) + noise(vec2(px.x / (u * 9.0), px.y / (u * 11.0))) * 0.5;
    float n = floor(x), h = hash(vec2(n, 31.0));
    float head = fract(WET_CLOCK * (0.035 + 0.07 * fract(h * 7.0)) + h) * 1.5 * f.screen.y - 0.2 * f.screen.y;
    float across = (fract(x) - 0.5) * 9.0 + sin(px.y / (u * 7.0) + h * 40.0) * 0.45;
    float up = (head - px.y) / u;
    float trail = step(0.0, up) * exp(-up / 26.0) * bump(across, 0.0, 0.55) * step(0.35, h);
    float drop = (1.0 - smoothstep(0.6, 1.25, length(vec2(across, up * 0.7)))) * step(0.35, h);
    mediump vec3 tone = window_tone();
    col *= 1.0 - 0.45 * min(b.y, 1.0) * ink * RAIN;
    col += tone * (b.x * 0.30 + trail * 0.13 + drop * 0.34) * ink * RAIN;
    return col;
}

// What the glass `g` does to the picture `c`, holding `wine`.
mediump vec3 pane(mediump vec3 c, vec2 px, Glass g, vec4 wine, mediump vec3 back) {
    mediump vec3 tone = window_tone();
    float side = 1.12 - 0.40 * smoothstep(0.05, 1.3, (px.x + px.y * 0.5) / f.screen.x);
    // Empty glass is all but unseen: the room through it, a little bent, and what it mirrors.
    mediump vec3 col = back * g.through;
    col = mix(col, wine.rgb * (0.35 + 0.65 * g.through), wine.a);
    float wet = wine.a;
    // The window also lights the glass itself a little on its side, and leaves the far side to the dark.
    vec2 p = px / f.screen.x;
    col += tone * (1.0 - wet) * (1.0 - g.through * 0.5) * g.ink * 0.075 * exp(-sq(p.x / 0.58) - sq(p.y / 0.90));
    // Where the wall turns away it still catches something of the room, never a black line.
    col += tone * (1.0 - g.through) * g.ink * mix(0.022, 0.006, wet);
    // Soft at their brightest, and rosy.
    float shone = g.window / (1.0 + 0.45 * g.window) * 1.12, lined = g.rim / (1.0 + 0.45 * g.rim) * 1.12;
    mediump vec3 shine_wet = vec3(0.62, 0.16, 0.12), line_wet = vec3(0.75, 0.07, 0.05);
    if (f.tune.a * tuned > 0.0) {
        shine_wet = mix(shine_wet, f.tune.rgb * 0.75 + 0.08, f.tune.a * tuned);
        line_wet = mix(line_wet, f.tune.rgb * 0.85, f.tune.a * tuned);
    }
    col += mix(tone, vec3(1.0), 0.20) * shone * mix(1.0, 0.55, CLOUD) * mix(vec3(1.08, 0.86, 0.81), shine_wet, wet * 0.85) * side;
    col += tone * vec3(1.02, 0.83, 0.79) * side * lined * mix(vec3(0.82), line_wet, wet * 0.85);
    // Weather lifts the glass's own lines again, which a flat sky would otherwise lose.
    if (RAIN + SNOW > 0.0) col += tone * lined * (0.35 * RAIN + 0.30 * SNOW) * (1.0 - 0.6 * wet);
    if (f.tune.a * tuned > 0.0) col += f.tune.rgb * (shone + lined) * 0.30 * f.tune.a * tuned;
    if (FOG > 0.0) {
        // Misted, most towards the foot, where a finger could write on it.
        float mist = FOG * g.ink * (0.35 + 0.65 * noise(px / (f.screen.x * 0.07))) * (0.30 + 0.70 * smoothstep(0.1, 0.6, px.y / f.screen.y));
        col = mix(col, tone * mix(0.16, 0.06, NIGHT), mist * 0.80);
    }
    return col;
}

mediump vec3 digit_glass(vec2 px, int i, mediump vec3 c, inout float inside) {
    int now, before;
    float k, here;
    glyphs(i, now, before, k, here);
    if (here <= 0.0) return c;
    vec4 at = digit_place(i);
    vec2 q = (px - at.xy) / at.zw + CELL * 0.5;
    // Only as far as the widest digit reaches: cells overlap their neighbours' by much more than the glass does.
    if (any(greaterThan(abs(q - CELL * 0.5), INK_REACH))) return c;
    Glass g = shape(now, q, at.zw);
    int glyph = now;
    float deep = g.depth; // of `glyph` alone, to set against the depth under it
    if (now != before && k < 1.0) {
        // One becomes the other: the fields and the lights of both.
        Glass o = shape(before, q, at.zw);
        g = Glass(mix(o.window, g.window, k), mix(o.rim, g.rim, k), mix(o.off, g.off, k), mix(o.depth, g.depth, k),
            mix(o.through, g.through, k), mix(o.ink, g.ink, k));
        if (k < 0.5) {
            glyph = before;
            deep = o.depth;
        }
    }
    float u = at.w;
    if (SNOW > 0.0) {
        // Snow lying on every upward edge, deeper as it goes on.
        float deep_ = (3.0 + 6.0 * noise(vec2(px.x / (u * 9.0), float(i) * 7.0)) + 1.5 * noise(vec2(px.x / (u * 2.5), 1.0))) * SNOW;
        vec2 cq = q / CELL;
        float here_d = digit_distance(glyph, cq) + FAT;
        float over = digit_distance(glyph, cq - vec2(0.0, deep_ / CELL.y)) + FAT;
        float cap = smoothstep(-0.6, 0.6, here_d) * (1.0 - smoothstep(-0.6, 0.6, over));
        if (cap > 0.0) {
            float lit = 0.55 + 0.45 * smoothstep(-0.6, 0.8, digit_distance(glyph, cq + vec2(0.0, deep_ * 0.6 / CELL.y)) + FAT - here_d);
            mediump vec3 white = vec3(0.34, 0.42, 0.55) * lit * (0.85 + 0.3 * noise(px / (u * 1.3))) * (1.0 - 0.55 * NIGHT);
            mediump vec3 col = g.ink > 0.0 ? pane(c, px, g, vec4(0.0), behind(px + g.off)) : c;
            return mix(c, mix(col, white, cap), here);
        }
    }
    if (g.ink <= 0.0) return c;
    mediump vec3 back = behind(px + g.off);
    float level = surface(level_of(i), at.x, px.x, u);
    vec4 wine = vec4(0.0);
    if (g.depth > 0.2 && px.y > level - 8.0 * u) {
        float under = textureLod(baked, fields_uv(glyph, q + vec2(0.0, 6.0)), 0.0).b * 255.0 / 16.0;
        float lower = clamp((deep - under) / max(deep, 1.0), 0.0, 1.0);
        float height = clamp((px.y - level) / max(at.y + 62.0 * at.w - level, 1.0), 0.0, 1.0);
        wine = liquid(px, level, g.depth, lower, height, u, PULSE, back.r);
        if (wine.a > 0.0) {
            int agents = int(min(f.counts.y, 8.0) + 0.5);
            for (int a = 0; a < agents; a++) {
                if (a % 4 != i) continue;
                float x = at.x + (fract(float(a) * 0.618 + float(glyph) * 0.37) - 0.5) * u * 60.0;
                wine.rgb += vec3(1.0, 0.42, 0.34) * 1.15 * bubbles(px, x, level, u, float(a) + 1.7)
                    * smoothstep(1.5, 4.0, g.depth);
            }
        }
    }
    mediump vec3 col = pane(c, px, g, wine, back);
    if (RAIN > 0.0) col = wet_glass(col, px, u, g.ink * (1.0 - smoothstep(0.25, 1.0, g.through * g.through * 0.6)));
    inside = max(inside, g.ink * here);
    return mix(c, col, here);
}

// A capsule of glass with liquid to `fill` of its height (below 0 none).
mediump vec3 capsule_glass(vec2 px, vec4 m, mediump vec3 c, float fill, float pulse, float waves, float share) {
    vec2 p = px - m.xy;
    if (any(greaterThan(abs(p), m.zw * vec2(1.04, 1.12)))) return c;
    vec2 scale;
    vec2 q = capsule_cell(p, m.zw, scale);
    Glass g = shape(CAPSULE, q, scale);
    if (g.ink <= 0.0) return c;
    float u = scale.y * 1.5;
    mediump vec3 back = behind(px + g.off);
    vec4 wine = vec4(0.0);
    if (fill >= 0.0 && g.depth > 0.2) {
        float level = m.y + m.w * (0.78 - 1.56 * fill);
        // A long shelf tips no further than a short vessel would.
        level += clamp(surface(level, m.x, px.x, u) - level, -m.w * 0.22, m.w * 0.22) + waves * m.w * 0.09 * sin(px.x / (m.w * 0.75) + f.screen.z * 1.4 + m.y);
        float under = textureLod(baked, fields_uv(CAPSULE, q + vec2(0.0, 6.0)), 0.0).b * 255.0 / 16.0;
        float lower = clamp((g.depth - under) / max(g.depth, 1.0), 0.0, 1.0);
        float height = clamp((px.y - level) / max(m.y + m.w - level, 1.0), 0.0, 1.0);
        wine = liquid(px, level, g.depth, lower, height, u, pulse, back.r);
    }
    return mix(c, pane(c, px, g, wine, back), share);
}

// Sunk to the foot of the app sheet: out of focus and dim, from the bake's small soft copy.
mediump vec3 sunk_digit(vec2 px, int i, mediump vec3 c) {
    int now, before;
    float k, here;
    glyphs(i, now, before, k, here);
    if (here <= 0.0) return c;
    vec4 at = digit_place(i);
    vec2 q = (px - at.xy) / at.zw + CELL * 0.5;
    if (any(lessThan(q, vec2(-4.0))) || any(greaterThan(q, CELL + 4.0))) return c;
    vec2 size = vec2(textureSize(baked, 0));
    vec4 soft = vec4(0.0);
    for (int n = 0; n < 4; n++) {
        vec2 s = clamp(q + (vec2(n & 1, n >> 1) - 0.5) * 4.0, vec2(1.5), CELL - 1.5);
        soft += 0.25 * textureLod(baked, (vec2(float(now) * BLUR.x, 2.0 * LIGHTS.y + FIELDS.y) + s * (BLUR.x / CELL.x)) / size, 0.0);
    }
    float light = sq(soft.r) * LIGHT_MAX;
    float wet = smoothstep(-6.0, 6.0, px.y - level_of(i)) * soft.g;
    mediump vec3 col = c * (1.0 - 0.3 * soft.b) + window_tone() * (light * 0.34 + soft.b * 0.008);
    col = mix(col, RED * 0.14 + RED * 0.22 * (1.0 - soft.g), wet * 0.9);
    return mix(c, col, here);
}

mediump vec3 tone(mediump vec3 c, vec2 px) {
    // Soft shoulder, sRGB, a grain of dither: square roots and a division in place of exp, pow and sin.
    c = max(c, 0.0);
    vec3 over = (c - 0.6) / 0.4;
    c = mix(c, 1.0 - 0.4 / (1.0 + over * (1.0 + over * (0.5 + over / 6.0))), step(0.6, c));
    mediump vec3 r = sqrt(c), rr = sqrt(r);
    c = mix(c * 12.92, 0.585122381 * r + 0.783140355 * rr - 0.368262736 * sqrt(rr), step(0.0031308, c));
    highp float grain = fract(52.9829189 * fract(dot(px, vec2(0.06711056, 0.00583715))));
    return c + (grain - 0.5) / 255.0;
}

void main() {
    vec2 px = gl_FragCoord.xy;
    float there = f.own[10].z, sh = sunk(), k = vessel_share();
    mediump vec3 c = behind(px);
    float inside = 0.0;
    float standing = there * (1.0 - smoothstep(0.30, 0.80, k));
    if (standing > 0.0) {
        float sharp = 1.0 - smoothstep(0.25, 0.75, sh);
        mediump vec3 d = c;
        if (sharp > 0.0)
            for (int i = 0; i < 4; i++) d = digit_glass(px, i, d, inside);
        if (sharp < 1.0) {
            mediump vec3 soft = c;
            for (int i = 0; i < 4; i++) soft = sunk_digit(px, i, soft);
            d = mix(soft, d, sharp);
        }
        // The colon: two drops of the same glass and liquid.
        if (f.clock.z > 0.0 && f.own[15].w > 0.0 && sh < 0.75)
            for (int j = 0; j < 2; j++) d = capsule_glass(px, drop_box(j), d, 0.66, PULSE, 0.0, 1.0 - smoothstep(0.25, 0.75, sh));
        c = mix(c, d, standing);
    }
    for (int m = 0; m < 12; m++) {
        if (!drawn_mark(m)) continue;
        float kind = f.kinds[m].x;
        tuned = kind < 1.5 ? 0.0 : 1.0;
        c = capsule_glass(px, mark_box(m), c, mark_fill(m), kind < 1.5 ? PULSE : kind > 5.5 ? PULSE * k : 0.0,
            kind > 1.5 && kind < 2.5 ? 1.0 : 0.0, f.kinds[m].y);
    }
    tuned = 1.0;
    // A hint of the pet in the glass beside them.
    if (f.pet.w > 0.0 && sh < 1.0 && inside > 0.0) {
        float tall = f.pet.y * f.screen.y;
        vec2 p = (px - vec2(f.screen.x * f.counts.w, f.pet.x * f.screen.y - tall * 0.55)) / tall;
        c += RED_HOT_ * f.pet.w * 0.10 * inside * exp(-dot(p, p) * 3.2);
    }
    colour = vec4(tone(c, px), 1.0);
}
