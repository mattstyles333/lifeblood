#version 450
#extension GL_GOOGLE_include_directive : require
#include "cast.glsl"
// The full size pass: the glass and what is in it, over the half size pass.
layout(location = 0) flat in vec4 reach; // cast_0.vert
layout(location = 0) out vec4 colour;

mediump vec3 behind(vec2 px) { return unpack_light(textureLod(earlier, px / f.screen.xy, 0.0).rgb); }

// The liquid at `px`, in a vessel whose surface is at `level` there: `deep` half the air inside (texels), `lower` how
// much the wall is under this place, `u` pixels a texel. Returns its colour and how much of the pixel it takes.
// Set while a small vessel is filled: too small for folds of light or a second wave.
float ball = 0.0;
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
    // Under a rain sky the wine stands darker.
    if (RAIN > 0.0) c *= 1.0 - 0.24 * RAIN * tuned;
    float warm = PLAY * tuned;
    if (warm > 0.0) {
        // Lit from within: deep amber, brightest under the surface and along the walls, and broad soft ribbons of
        // light that lie with the waves and roll over slowly.
        float x = px.x / u, s = below / u, turn = SWELL * (1.0 - f.counts.z);
        float a = s - 17.0 - 9.0 * sin(x / 19.0 + turn) - 5.0 * sin(x / 8.5 - 2.0 * turn);
        float b = s - 46.0 - 14.0 * sin(x / 27.0 - turn + 2.0) - 4.0 * sin(x / 11.0 + turn);
        float ribbon = exp(-sq(a / (a > 0.0 ? 11.0 : 2.6))) + 0.7 * exp(-sq(b / (b > 0.0 ? 16.0 : 4.0)));
        float thread = exp(-sq((a + 0.6) / 1.0)) + 0.6 * exp(-sq((b + 0.8) / 1.3));
        float crest = exp(-max(s, 0.0) / 5.0);
        mediump vec3 amber = mix(vec3(0.026, 0.0028, 0.0001), vec3(0.165, 0.022, 0.0004), thin);
        ribbon *= 1.0 - ball;
        thread *= 1.0 - ball;
        amber += AMBER * (0.52 * ribbon + 0.60 * crest + 0.55 * lower * (0.25 + 0.75 * thin));
        amber += vec3(1.0, 0.55, 0.12) * (0.62 * thread * (1.0 - 0.7 * height) + 0.55 * exp(-deep * 0.7) + 0.16 * bump(deep, 3.2, 1.1));
        c = mix(c, amber, warm);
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
    if (warm > 0.0 && ball < 0.5) {
        // The far side of the same wave, seen through the glass above the near one: a thin sheet with a lit edge.
        float x = px.x / u;
        float lift = u * MOTION * max(10.0 * sin(x / 23.0 + SWELL + 2.2) + 4.0 * sin(x / 10.0 - 2.0 * SWELL), 0.0);
        float back = smoothstep(-0.8, 0.8, below + lift) * inside * (1.0 - wet) * smoothstep(0.5, u * 1.5, lift);
        if (back > 0.0) {
            mediump vec3 film = AMBER * (0.09 + 0.95 * exp(-max(below + lift, 0.0) / (u * 2.0)));
            float share = back * 0.8 * warm;
            return vec4(mix(c, film, share / max(wet + share, 1e-3)), wet + share);
        }
    }
    return vec4(c, wet);
}

// The time's surface: tipped about `centre` and waving.
float surface(float level, float centre, float x, float u) {
    // Music: two standing waves, their nodes still, swelling and sinking. Wind: a quick ripple.
    float a = (x - centre) / u;
    // One slow heavy wave runs through all the figures, with a shorter one against it.
    if (MOTION > 0.0) level += MOTION * u * (15.0 * sin(x / (u * 22.0) - SWELL) + 5.5 * sin(x / (u * 11.5) + 2.0 * SWELL + 1.3) * sin(a / 30.0 + SWELL));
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

// Water on the glass. `bend`: where this pixel looks instead, pixels; `dark`: the rim that turns light away;
// `light`: what a drop gathers, low down and in one glint; `cover`: how much is water.
struct Water { vec2 bend; float dark, light, cover; };

// One drop, `d` from its middle in its own half width. It turns over what is behind it: a dark rim above, the light
// gathered in a crescent below, a sharp glint of the window up and to the left, its shadow just under it.
void drop(vec2 d, float r, float share, inout Water w) {
    float l = length(d);
    if (l > 1.6 || share <= 0.0) return;
    float soft = 1.3 / r;
    float in_ = 1.0 - smoothstep(1.0 - soft, 1.0 + soft * 0.3, l);
    float rim = smoothstep(0.50, 1.0, l) * in_;
    float low = smoothstep(0.05, 0.75, d.y) * (1.0 - smoothstep(0.68, 0.98, l));
    float glint = 1.0 - smoothstep(0.08, 0.20 + soft * 0.5, length(d - vec2(-0.34, -0.44)));
    float shade = smoothstep(0.95, 1.1, l) * (1.0 - smoothstep(1.1, 1.6, l)) * smoothstep(0.1, 0.8, d.y);
    w.bend -= d * r * 1.7 * in_ * share;
    w.dark = max(w.dark, (rim * (0.75 - 0.35 * d.y) + shade * 0.6) * share);
    w.light += (low * 0.75 + glint * 1.9 + rim * smoothstep(0.55, 1.0, d.y) * 0.5) * share;
    w.cover = max(w.cover, in_ * share);
}

// Standing beads, one to a cell at most, `cell` pixels wide; `share` of the cells hold one.
void beads(vec2 px, float cell, float share, float seed, inout Water w) {
    vec2 q = px / cell + seed;
    vec2 id = floor(q);
    float h = hash(id + seed);
    // Each comes and goes as the rain does: the first stay longest.
    float there = smoothstep(h, h + 0.08, share);
    if (there <= 0.0) return;
    float k = fract(h * 53.0);
    float r = cell * (0.10 + 0.24 * k * k);
    vec2 d = (q - id - 0.5) * cell - (vec2(fract(h * 37.0), fract(h * 91.0)) - 0.5) * (cell - 2.4 * r);
    // Not round: heavier below, and never two alike.
    d.x *= 1.0 + 0.30 * (fract(h * 17.0) - 0.4) + 0.10 * d.y / r;
    d.y *= 0.92 - 0.22 * fract(h * 29.0) * k;
    drop(d / r, r, there, w);
}

Water water_on(vec2 px, float u) {
    Water w = Water(vec2(0.0), 0.0, 0.0, 0.0);
    float top = f.own[8].y - f.own[8].w, tall = 2.0 * f.own[8].w;
    // A few run down, stopping and starting, along a crooked path they leave wet.
    float wide = u * 14.0;
    float x = px.x / wide;
    float n = floor(x), h = hash(vec2(n, 31.0));
    float wiped = 0.0;
    float there = smoothstep(h, h + 0.1, 0.85 * RAIN);
    if (there > 0.0) {
        float t = fract(WET_CLOCK * (0.055 + 0.075 * fract(h * 7.0)) + h * 9.0);
        t += 0.022 * sin(t * 75.0 + h * 30.0) + 0.010 * sin(t * 163.0);
        float head = top - 0.15 * tall + t * 1.45 * tall;
        float path = (fract(x) - 0.5) * wide - (fract(h * 13.0) - 0.5) * wide * 0.45
            + u * (1.3 * sin(px.y / (u * 8.0) + h * 40.0) + 1.8 * (noise(vec2(px.y / (u * 5.0), n)) - 0.5));
        float up = head - px.y;
        float r = u * (1.9 + 0.9 * fract(h * 3.0));
        drop(vec2(path, (px.y - head) * (up > 0.0 ? 0.55 : 0.85)) / r, r, there, w);
        if (up > 0.0) {
            float half_w = r * 0.42 * (0.65 + 0.6 * noise(vec2(px.y / (u * 2.6), n + 3.0)));
            float old = exp(-up / (u * 55.0));
            float a = path / half_w;
            float in_ = (1.0 - smoothstep(0.65, 1.0, abs(a))) * old * there * smoothstep(0.0, r, up);
            w.bend.x -= path * 2.2 * in_;
            w.dark = max(w.dark, in_ * smoothstep(0.35, 0.95, a) * 0.75);
            w.light += in_ * (bump(a, -0.55, 0.28) * 0.9 + 0.08);
            w.cover = max(w.cover, in_);
            wiped = in_;
            // What it leaves behind: small beads along the path.
            float step_ = u * 4.6, m = floor(px.y / step_), k = hash(vec2(n, m));
            float rr = u * (0.35 + 0.75 * fract(k * 7.0));
            if (k > 0.45) drop(vec2(path - (k - 0.72) * u * 4.0, px.y - (m + 0.5) * step_) / rr, rr, old * there, w);
        }
    }
    if (wiped < 0.3) {
        beads(px, u * 10.5, 0.42 * RAIN, 3.0, w);
        beads(px, u * 5.2, 0.55 * RAIN, 11.0, w);
        beads(px, u * 2.4, 0.50 * RAIN, 23.0, w);
    }
    return w;
}

// The water laid on the colour `col` that the glass shows there.
mediump vec3 watered(mediump vec3 col, vec2 px, Water w, float ink) {
    mediump vec3 tone = window_tone();
    float side = 1.15 - 0.55 * smoothstep(0.05, 1.3, (px.x + px.y * 0.35) / f.screen.x);
    col *= 1.0 - 0.68 * min(w.dark, 1.0) * ink;
    // A drop gathers what is behind it, the red of the liquid with it.
    col += (col * 0.9 * w.cover + tone * w.light * 0.42 * side) * ink;
    return col;
}

// Light bent through moving liquid: a soft net of bright lines.
float caustic(vec2 p, float t) {
    p += 0.7 * vec2(sin(p.y * 1.3 + t), sin(p.x * 1.1 - t));
    float a = sin(p.x * 1.9 + sin(p.y * 1.4 + t));
    float b = sin(p.y * 2.3 + sin(p.x * 1.7 - 2.0 * t) + 1.7);
    float line = max(1.0 - abs(a + b) * 1.1, 0.0);
    return line * line * line;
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
    float warm = PLAY * tuned;
    if (warm > 0.0) {
        shine_wet = mix(shine_wet, vec3(1.0, 0.43, 0.07), warm);
        line_wet = mix(line_wet, vec3(0.95, 0.27, 0.012), warm);
    }
    col += mix(tone, vec3(1.0), 0.20) * shone * mix(1.0, 0.55, CLOUD) * mix(vec3(1.08, 0.86, 0.81), shine_wet, wet * 0.85) * side;
    col += tone * vec3(1.02, 0.83, 0.79) * side * lined * mix(vec3(0.82), line_wet, wet * 0.85);
    // Weather lifts the glass's own lines again, which a flat sky would otherwise lose.
    if (RAIN + SNOW > 0.0) col += tone * lined * (0.35 * RAIN + 0.30 * SNOW) * (1.0 - 0.6 * wet);
    if (warm > 0.0) {
        // The liquid's light carried up through the walls: gold edges, and its caustics crossing the empty glass.
        col += vec3(1.0, 0.36, 0.03) * (lined * 0.80 + shone * 0.30) * warm;
        col += AMBER * (1.0 - g.through) * g.ink * 0.045 * warm;
        col += vec3(1.0, 0.40, 0.06) * caustic(px / (UNIT * 17.0), SWELL * (1.0 - f.counts.z)) * g.ink * (0.07 + 0.30 * (1.0 - g.through)) * warm * (1.0 - wet);
    }
    if (FOG > 0.0) {
        // Misted, most towards the foot, where a finger could write on it.
        float mist = FOG * g.ink * (0.35 + 0.65 * noise(px / (f.screen.x * 0.07))) * (0.30 + 0.70 * smoothstep(0.1, 0.6, px.y / f.screen.y));
        col = mix(col, tone * mix(0.16, 0.06, NIGHT), mist * 0.80);
    }
    return col;
}

mediump vec3 digit_glass(vec2 at_px, int i, mediump vec3 c, Water rain, inout float inside) {
    int now, before;
    float k, here;
    glyphs(i, now, before, k, here);
    if (here <= 0.0) return c;
    vec4 at = digit_place(i);
    // Water lies on the glass only: judged where this pixel is, not where the water makes it look.
    if (RAIN > 0.0 && rain.cover + rain.dark + rain.light > 0.0) {
        // Inside the drawn glass only, clear of its very edge.
        float on = smoothstep(1.0, 3.0, shape(now, (at_px - at.xy) / at.zw + CELL * 0.5, at.zw).depth);
        rain = Water(rain.bend * on, rain.dark * on, rain.light * on, rain.cover * on);
    }
    // Through water the glass is seen from somewhere else.
    vec2 px = at_px + rain.bend;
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
    if (RAIN > 0.0) {
        float ink = clamp(g.ink * 1.6, 0.0, 1.0);
        // A skin of water on the walls catches the window in broken upright lines.
        float film = noise(vec2(px.x / (u * 1.7), px.y / (u * 26.0) - WET_CLOCK * 0.35));
        col += window_tone() * pow(film, 5.0) * (0.04 + 0.30 * (1.0 - g.through)) * ink * RAIN;
        col = watered(col, at_px, rain, ink);
    }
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
        if (MOTION > 0.0) {
            // The music's wave is far longer than the ball: one straight tilt, its height and slope at the middle.
            float most = min(0.3, 0.2 * m.w / m.z);
            float slope = (surface(level, m.x, m.x + m.w, u) - surface(level, m.x, m.x - m.w, u)) / (2.0 * m.w);
            level += clamp(surface(level, m.x, m.x, u) - level, -m.w * 0.14, m.w * 0.14) + clamp(slope, -most, most) * (px.x - m.x);
        } else {
            level += clamp(surface(level, m.x, px.x, u) - level, -m.w * 0.22, m.w * 0.22);
        }
        level += waves * m.w * 0.09 * sin(px.x / (m.w * 0.75) + f.screen.z * 1.4 + m.y);
        float under = textureLod(baked, fields_uv(CAPSULE, q + vec2(0.0, 6.0)), 0.0).b * 255.0 / 16.0;
        float lower = clamp((g.depth - under) / max(g.depth, 1.0), 0.0, 1.0);
        float height = clamp((px.y - level) / max(m.y + m.w - level, 1.0), 0.0, 1.0);
        ball = 1.0;
        wine = liquid(px, level, g.depth, lower, height, u, pulse, back.r);
        ball = 0.0;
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
    // Most of the window holds no glass. Water on it can make a pixel look into a digit from further off.
    if (standing > 0.0 && (RAIN > 0.0 || (all(greaterThanEqual(px, reach.xy)) && all(lessThanEqual(px, reach.zw))))) {
        float sharp = 1.0 - smoothstep(0.25, 0.75, sh);
        mediump vec3 d = c;
        Water rain = Water(vec2(0.0), 0.0, 0.0, 0.0);
        if (RAIN > 0.0 && sharp > 0.0 && all(lessThan(abs(px - f.own[8].xy), f.own[8].zw * 1.15))) rain = water_on(px, f.own[10].w);
        if (sharp > 0.0)
            for (int i = 0; i < 4; i++) d = digit_glass(px, i, d, rain, inside);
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
    for (int m = 0; m < 12 && float(m) < f.counts.x; m++) { // `drawn_mark` draws none past the count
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
