#version 450
#extension GL_GOOGLE_include_directive : require
#include "cast.glsl"
// The half size pass: the room behind the glass, the floor, every shadow and reflection.
layout(location = 0) out vec4 colour;

// The window's light where it falls on the wall, upper left. `p` is in window widths.
float panes(vec2 p) {
    p += TILT * vec2(0.012, 0.008);
    if (RAIN > 0.0) {
        // Water running down the glass bends the light.
        vec2 q = vec2(p.x * 26.0, p.y * 7.0 - WET_CLOCK * 0.55);
        float run = noise(vec2(q.x, floor(q.x) * 7.1 + q.y));
        p.x += RAIN * 0.016 * (run - 0.5) + RAIN * 0.004 * sin(p.y * 90.0 + run * 9.0);
    }
    vec2 q = vec2(p.x - p.y * 0.22, p.y - p.x * 0.66);
    float soft = 0.008 + 0.022 * CLOUD + 0.040 * smoothstep(0.0, 0.5, p.x + p.y * 0.4);
    vec2 cell = vec2(0.135, 0.185);
    vec2 m = abs(fract((q - vec2(0.012, 0.02)) / cell) - 0.5) * cell;
    float bar = smoothstep(cell.x * 0.5 - 0.005 - soft, cell.x * 0.5 - 0.005 + soft, m.x);
    bar = max(bar, smoothstep(cell.y * 0.5 - 0.006 - soft, cell.y * 0.5 - 0.006 + soft, m.y));
    float inside = (1.0 - smoothstep(0.12, 0.34, q.x)) * (1.0 - smoothstep(0.20, 0.52, q.y));
    return inside * (1.0 - 0.8 * bar);
}

// Water on the window: in each narrow column a drop slides down now and then and leaves its wet run. `p` in window widths.
float runs(vec2 p, float columns, float seed) {
    p.x -= p.y * 0.04;
    p.x -= WIND * 0.10 * p.y;
    float x = p.x * columns + sin(p.y * 17.0 + seed) * 0.16 + noise(vec2(p.x * columns, p.y * 6.0 + seed)) * 0.45;
    float n = floor(x), h = hash(vec2(n, seed));
    float head = fract(WET_CLOCK * (0.05 + 0.09 * fract(h * 7.0)) + h) * 3.2 - 0.3;
    float across = abs(fract(x) - 0.5);
    float up = head - p.y;
    float trail = step(0.0, up) * exp(-up * 3.5) * (1.0 - smoothstep(0.05, 0.22, across));
    float drop = 1.0 - smoothstep(0.15, 0.45, length(vec2(across * 1.3, up * columns * 0.45)));
    return max(trail * (0.35 + 0.65 * noise(vec2(n, p.y * 70.0))), drop);
}

mediump vec3 wall(vec2 px) {
    float w = f.screen.x;
    vec2 p = px / w;
    mediump vec3 tone = window_tone();
    // Away from the light the room is black, not a dark grey: an OLED's pixels are off there.
    mediump vec3 base = vec3(0.0);
    // The beam, soft and narrow, from the upper left.
    float along = dot(p, normalize(vec2(0.62, 0.78)));
    float across = dot(p - vec2(0.02, 0.0), normalize(vec2(0.78, -0.62)));
    float beam = exp(-sq(across / 0.19)) * exp(-along * 1.7) * (1.0 - smoothstep(0.7, 1.5, along));
    float lit = panes(p);
    float strength = mix(1.0, 0.45, CLOUD) * mix(1.0, 0.45, NIGHT) * (1.0 - 0.25 * RAIN);
    // Rain darkens the room but the window stays clear to see; snow gives back a flat bright light; sun a hard one.
    if (RAIN > 0.0) { strength = mix(strength, mix(0.62, 0.34, NIGHT), RAIN); base *= mix(vec3(1.0), vec3(0.55, 0.75, 1.0), RAIN); }
    if (SNOW > 0.0) { strength = mix(strength, mix(0.70, 0.36, NIGHT), SNOW); }
    if (SUN > 0.0) strength *= 1.0 + 0.85 * SUN;
    // Rain: the window stands colder and clearer.
    if (RAIN > 0.0) strength *= 1.0 + 0.9 * RAIN;
    // With music the room is lit by the liquid, the window hardly at all.
    if (PLAY > 0.0) strength *= 1.0 - 0.80 * PLAY;
    // Cloud passing over: the light on the wall swells and fades, slowly.
    if (OVERCAST > 0.0) strength *= 1.0 - OVERCAST * 0.55 * smoothstep(0.25, 0.75, noise(p * vec2(1.6, 2.6) + vec2(f.screen.z * 0.05, 0.0)));
    mediump vec3 c = base + tone * (beam * 0.070 + lit * 0.90 * exp(-along * 1.9)) * strength;
    if (RAIN > 0.0) {
        float fade = RAIN * exp(-p.y * 0.9);
        float near = runs(p, 18.0, 3.0), far = runs(p, 46.0, 11.0);
        // On the pane's light they are shadow with a bright edge; over the rest of the wall they barely catch.
        c *= 1.0 - 0.75 * near * lit * fade;
        c += tone * (near * (0.020 + 0.50 * lit * exp(-along * 1.6)) + far * (0.008 + 0.18 * lit)) * fade;
        // The rain in the air: seen only where the window's light falls through it.
        float seen = clamp(beam + lit * 0.5, 0.0, 1.0) * RAIN;
        if (seen > 0.004) {
            float x = (px.x - px.y * (0.10 + 0.25 * WIND)) / (w * 0.011);
            float n = floor(x), h = hash(vec2(n, 41.0));
            float y = fract(px.y / (w * (0.20 + 0.15 * h)) - WET_CLOCK * (2.2 + h) + h * 7.0);
            c += tone * bump(fract(x), 0.5, 0.16) * smoothstep(0.55, 1.0, y) * step(0.45, h) * seen * 0.075;
        }
    }
    if (SNOW > 0.0) {
        // The shadows of flakes falling past the window, soft, on the light it throws.
        for (int layer = 0; layer < 2; layer++) {
            vec2 q = p * (layer == 0 ? 17.0 : 29.0);
            q.y -= f.screen.z * (layer == 0 ? 0.55 : 0.42);
            q.x += sin(q.y * 0.9 + float(layer) * 2.0) * 0.35 - WIND * q.y * 0.2;
            vec2 cell = floor(q);
            float h = hash(cell + float(layer) * 7.0);
            vec2 d = fract(q) - 0.5 - (vec2(fract(h * 13.0), fract(h * 29.0)) - 0.5) * 0.5;
            float flake = step(0.45, h) * (1.0 - smoothstep(0.04, 0.17, length(d)));
            c += tone * flake * SNOW * (0.020 + 0.20 * lit) * exp(-p.y * 0.8);
        }
    }
    if (PLAY > 0.0) {
        // Music: warm light falling in from the upper right in two or three soft shafts, and the liquid's own glow
        // behind the glass.
        float side = p.x * 0.66 + (p.y - FLOOR_Y / w) * 0.75;
        float run = p.x * 0.75 - p.y * 0.66;
        float shafts = bump(side, 0.10, 0.060) + 0.6 * bump(side, -0.12, 0.030) + 0.45 * bump(side, 0.27, 0.022);
        shafts *= 0.80 + 0.20 * noise(vec2(side * 40.0, run * 3.0 - SWELL * 0.3 * (1.0 - f.counts.z)));
        c += vec3(1.0, 0.24, 0.015) * PLAY * shafts * 0.13 * smoothstep(0.02, 0.75, run + 0.35) * exp(-sq((px.y - FLOOR_Y) / (w * 0.85)));
        c += AMBER * PLAY * (0.020 + 0.005 * sin(SWELL * (1.0 - f.counts.z))) * exp(-sq((p.x - 0.5) / 0.55) - sq((px.y - FLOOR_Y + w * 0.10) / (w * 0.30)));
    }
    if (FOG > 0.0) {
        // Seen only where light passes through it: the dark stays black.
        float drift = 0.55 + 0.75 * noise(p * vec2(2.2, 4.0) + vec2(f.screen.z * 0.04, 0.0));
        c = mix(c, tone * mix(0.060, 0.022, NIGHT), FOG * drift * clamp(lit + beam * 0.4, 0.0, 1.0));
    }
    // The red the liquid gives back to the room around it.
    c += RED * 0.012 * exp(-sq((p.x - 0.5) / 0.55) - sq((px.y - FLOOR_Y + w * 0.12) / (w * 0.30))) * f.own[10].z * (1.0 - sunk());
    // At night a low lamp, warm, off to the right.
    c += vec3(0.075, 0.028, 0.008) * NIGHT * exp(-sq((p.x - 1.02) / 0.42) - sq((px.y - FLOOR_Y) / (w * 0.34)));
    return c;
}

// The floor under the sculpture: dark polished stone, what it mirrors and the light thrown through the liquid.
// `sculpture`, behind a cheap look at the box the digits stand in: further than `margin` pixels from it nothing of them
// reaches, neither shadow nor mirror image.
float glass_near(vec2 px, float margin, out int which) {
    vec2 past = abs(px - f.own[8].xy) - f.own[8].zw;
    which = 0;
    return sunk() <= 0.0 && max(past.x, past.y) > margin + UNIT * 32.0 ? 1e4 : sculpture(px, which);
}

// Rain striking the thin water on the floor: rings seen flat, opening and dying, smaller and closer further back.
// Returns the water's tilt, towards the eye above 0.
float ripples(vec2 at, float seed, float share) {
    float n = floor(at.y);
    at.x += hash(vec2(n, seed)) * 7.0;
    vec2 cell = floor(at);
    float h = hash(cell + seed);
    if (h > share) return 0.0;
    float age = fract(WET_CLOCK * (0.6 + 0.5 * fract(h * 7.0)) + h * 37.0);
    vec2 d = fract(at) - 0.5 - (vec2(fract(h * 13.0), fract(h * 29.0)) - 0.5) * 0.12;
    float r = length(d);
    if (r > 0.5) return 0.0;
    float off = r - (0.04 + 0.38 * age);
    float wave = exp(-sq(off / 0.050)) * sin(off * 75.0) + 0.6 * exp(-sq((r - 0.20 * age) / 0.030)) * sin((r - 0.20 * age) * 100.0);
    return wave * sq(1.0 - age) * (0.3 + 0.7 * d.y / max(r, 0.01)) * (1.0 - smoothstep(0.40, 0.50, r));
}

float wet_rings(vec2 px, float dy) {
    float w = f.screen.x;
    float share = 0.75 * RAIN;
    // Perspective: rows pack together towards the wall.
    float far = sqrt(max(dy, 0.0) / w) * 5.0;
    return ripples(vec2(px.x / (w * 0.20), far * 3.2), 5.0, share) + ripples(vec2(px.x / (w * 0.115) + 0.37, far * 5.3 + 0.5), 17.0, share)
        + 0.8 * ripples(vec2(px.x / (w * 0.065) + 0.71, far * 7.9 + 0.2), 29.0, share * 0.8);
}

// The figures in the water: their glass and what is in it, upside down, longer than they stand, broken sideways into
// short strokes by the moving surface.
mediump vec3 wet_mirror(mediump vec3 c, vec2 px, float floor_y, float tilt) {
    float u = UNIT, w = f.screen.x, dy = px.y - floor_y;
    float rough = 0.35 + dy / (u * 45.0);
    float a = noise(vec2(px.x / (u * 13.0), dy / (u * 1.5) - WET_CLOCK * 1.1));
    float b = noise(vec2(px.x / (u * 4.0), dy / (u * 0.9) + WET_CLOCK * 1.7));
    vec2 m = vec2(px.x + ((a - 0.5) * 6.0 + (b - 0.5) * 2.5) * u * min(rough, 2.2), floor_y - dy * 0.68 - u * 1.0 + tilt * u * 7.0);
    int i;
    float d = glass_near(m, u * 8.0, i);
    float fade = 1.0 - smoothstep(f.screen.y * 0.06, f.screen.y * 0.27, dy);
    // Gaps where the stone stands out of the water, more of them the further from the foot.
    float patch_ = smoothstep(0.30, 0.55, noise(vec2(px.x / (u * 30.0) + 7.0, dy / (u * 5.0))));
    float held = mix(1.0, 0.25 + 0.75 * patch_, smoothstep(0.0, u * 30.0, dy)) * fade * (0.75 + 0.5 * a);
    float ins = 1.0 - smoothstep(-u, u * 1.5, d);
    if (ins > 0.0) {
        int now, before;
        float k, here;
        glyphs(i, now, before, k, here);
        vec4 at = digit_place(i);
        Glass g = now <= 9 && d < u * 1.5 ? shape(now, (m - at.xy) / at.zw + CELL * 0.5, at.zw) : NOTHING;
        float wet = smoothstep(-u, u, m.y - level_of(i)) * smoothstep(0.3, 2.0, g.depth);
        mediump vec3 image = window_tone() * (g.window * 0.26 + g.rim * 0.34 + 0.010);
        image += mix(RED * 0.20, RED_HOT * 0.36, exp(-g.depth * 0.3)) * wet * (1.0 + PULSE) + RED_HOT * g.rim * 0.35 * wet;
        c = mix(c, image, ins * held * 0.92);
    }
    // The bright rim of each figure, drawn out in the water below it.
    c += mix(window_tone() * 0.26, RED_HOT * 0.40, step(level_of(i), m.y)) * bump(d, -u * 2.0, u * 1.6) * held * (0.4 + 1.2 * b * b);
    return c;
}

mediump vec3 floor_at(vec2 px) {
    float u = UNIT, w = f.screen.x, h = f.screen.y;
    float floor_y = floor_now();
    float dy = px.y - floor_y;
    float there = f.own[10].z * (1.0 - sunk());
    float far = dy / (w * 0.22);
    mediump vec3 c = vec3(0.0);
    // The window on the stone, to the left, in front of the glass.
    c += window_tone() * 0.022 * exp(-sq((px.x / w - 0.16) / 0.30) - sq((far - 0.25) / 0.35)) * (1.0 - 0.5 * NIGHT);
    c += vec3(0.035, 0.012, 0.004) * NIGHT * exp(-sq(px.x / w - 0.9) * 8.0 - far * far);
    // Where stone meets wall the light lies along it.
    c += window_tone() * 0.034 * exp(-dy / (w * 0.10) - sq((px.x / w - 0.22) / 0.55)) * (1.0 - 0.5 * NIGHT);
    float reach = h * (0.14 + 0.14 * RAIN);
    if (there <= 0.0 || dy > reach) return c;
    float fade = 1.0 - dy / reach;
    int i;
    float tilt = 0.0;
    if (RAIN > 0.0) tilt = wet_rings(px, dy);
    if (vessel_share() < 0.5) {
        mediump vec3 dry = c;
        // The mirror image: polished stone holds it, blurring, for a seventh of the window; wet, for longer.
        vec2 m = vec2(px.x + (noise(px * vec2(0.02, 0.09)) - 0.5) * dy * 0.08, floor_y - dy * (1.0 - 0.2 * RAIN) - u * 1.0);
        float blur = 1.5 + dy * 0.08;
        float d = glass_near(m, 4.0 * (blur + u), i);
        float ins = 1.0 - smoothstep(-blur, blur, d);
        float wet = smoothstep(-blur, blur, m.y - level_of(i));
        float edge = bump(d, -u * 1.5, blur + u);
        mediump vec3 image = mix(vec3(0.010, 0.006, 0.005), RED * 0.34, wet) * (1.0 + 0.9 * PULSE * wet);
        float shown = sq(fade);
        shown *= 1.0 - 0.72 * PLAY * smoothstep(u * 4.0, u * 40.0, dy);
        c = mix(c, image, ins * shown * 0.9);
        c += mix(window_tone() * 0.20, RED_HOT * 0.30, wet) * edge * shown;
        // Rain lays water on the stone, and the dry mirror gives way to it.
        if (RAIN > 0.0) c = mix(c, wet_mirror(dry, px, floor_y, tilt) * (1.0 - (0.80 + 0.17 * PLAY) * smoothstep(f.screen.x * 0.04, f.screen.x * 0.18, dy)), smoothstep(0.0, 0.5, RAIN));
    }
    // Where the glass stands, and whether there is liquid low in it.
    float stand = glass_near(vec2(px.x, floor_y - u * 2.0), u * 9.0, i);
    float red = step(level_of(i), floor_y - u * 8.0);
    // Where the glass stands it keeps the light off the stone, close under it and softly round it.
    c *= 1.0 - 0.72 * (1.0 - smoothstep(-u * 3.0, u * 9.0, stand)) * exp(-dy / (u * 5.0));
    // Red light let through, lying on the stone just in front: a tight pool, and broad ones further out where the
    // liquid's curve gathers it, leaning away from the window.
    float near = (1.0 - smoothstep(-u * 4.0, u * 9.0, glass_near(vec2(px.x - dy * 0.7, floor_y - u * 5.0), u * 9.0, i))) * red;
    float pool = exp(-dy / (u * 3.2)) * near;
    c += RED * pool * (0.60 + 0.40 * noise(vec2(px.x / (u * 12.0), dy / (u * 5.0)))) * (1.0 + PULSE);
    float along = px.x - dy * 0.9;
    float bend = noise(vec2(along / (u * 20.0), dy / (u * 12.0))) * u * 7.0;
    float lobe = noise(vec2((along + bend) / (u * 15.0), dy / (u * 9.0) + 4.0));
    float out_there = near * smoothstep(0.0, u * 2.5, dy) * fade;
    c += RED * 0.85 * smoothstep(0.40, 0.95, lobe) * exp(-dy / (u * 11.0)) * out_there;
    // Their bright hearts.
    c += (RED_HOT * 0.22 + vec3(0.03, 0.010, 0.006)) * sq(smoothstep(0.55, 0.92, lobe)) * exp(-dy / (u * 8.0)) * out_there;
    // The dark line where it touches, and the bright one just under it.
    c *= 1.0 - 0.85 * (1.0 - smoothstep(-u * 1.5, u * 2.0, stand)) * exp(-dy / (u * 1.4));
    c += (RED_HOT * 0.55 * red + window_tone() * 0.05) * (1.0 - smoothstep(-u * 3.0, u * 0.5, stand)) * bump(dy, u * 1.9, u * 0.55);
    return c;
}

// What the weather and the music leave on the floor, all the way down to the foot of the window.
mediump vec3 floor_air(mediump vec3 c, vec2 px) {
    float u = UNIT, w = f.screen.x, floor_y = floor_now();
    float dy = max(px.y - floor_y, 0.0);
    float there = f.own[10].z * (1.0 - sunk());
    // Words stand further down: what lies there is kept low.
    float words = 1.0 - 0.65 * smoothstep(w * 0.10, w * 0.32, dy);
    // Rain and music together make the brightest water: it goes darker still under the words.
    if (PLAY * RAIN > 0.0) words *= 1.0 - 0.75 * PLAY * RAIN * smoothstep(w * 0.06, w * 0.22, dy);
    if (RAIN > 0.0) {
        mediump vec3 tone = window_tone();
        // The window's light lying long in the water, from the upper left, in short broken strokes.
        float stroke = noise(vec2(px.x / (u * 9.0), dy / (u * 1.2) - WET_CLOCK * 0.9));
        float column = noise(vec2(px.x / (u * 6.0) + 3.0, dy / (u * 60.0)));
        float window = 0.25 + exp(-sq((px.x / w - 0.20) / 0.26));
        c += RAIN * tone * window * (0.002 + 0.085 * pow(column, 3.0) * smoothstep(0.35, 0.85, stroke)) * exp(-dy / (w * 0.42)) * words;
        // The rings: the near side of each swell takes the window's light, the far side the dark.
        float tilt = wet_rings(px, dy);
        mediump vec3 lit = mix(tone, RED_HOT, 0.45 * there * exp(-dy / (w * 0.20)) * bump(px.x / w, 0.5, 0.45));
        c *= 1.0 - 0.6 * clamp(-tilt, 0.0, 1.0) * RAIN;
        c += lit * clamp(tilt, 0.0, 1.0) * (0.20 + 0.34 * window) * words * RAIN * smoothstep(0.0, u * 3.0, dy);
        // A drop's little splash, here and there, a fleck of light.
        vec2 q = vec2(px.x, dy * 3.0) / (u * 14.0);
        float hs = hash(floor(q) + floor(WET_CLOCK * 5.0 + hash(floor(q)) * 5.0));
        c += lit * step(0.965, hs) * (1.0 - smoothstep(0.05, 0.14, length((fract(q) - 0.5) * vec2(1.6, 1.0)))) * 0.30 * words * RAIN * exp(-dy / (w * 0.35));
        if (f.pet.w > 0.0) {
            // The pet in the water, broken as the figures are.
            float tall = f.pet.y * f.screen.y;
            float sway = (noise(vec2(px.x / (u * 5.0), dy / (u * 1.4) - WET_CLOCK)) - 0.5) * u * 7.0;
            vec2 p = vec2(px.x + sway - f.screen.x * f.counts.w, px.y - f.pet.x * f.screen.y) / tall;
            float body = (1.0 - smoothstep(0.7, 1.1, length(vec2(p.x / 0.46, (p.y - 0.55) / 0.55)))) * step(0.0, p.y);
            c = mix(c, RED_ * 0.22, body * f.pet.w * RAIN * 0.85 * (1.0 - smoothstep(0.3, 1.2, p.y)));
        }
    }
    if (SNOW > 0.0) {
        // It has settled: thick against the foot of the glass, thinning in drifts towards the front.
        float drift = noise(vec2(px.x / (u * 26.0), dy / (u * 9.0)));
        float lie = SNOW * (0.45 + 0.55 * drift) * exp(-dy / (w * 0.045));
        mediump vec3 white = vec3(0.120, 0.150, 0.215) * (1.0 - 0.45 * NIGHT) * (0.85 + 0.3 * drift);
        c = mix(c, white + RED * 0.05 * there * exp(-dy / (u * 9.0)), lie * words * smoothstep(0.0, u * 1.5, dy + u));
    }
    if (PLAY > 0.0 && there > 0.0) {
        // Caustics: the light bent through the moving liquid lies on the stone in long bright folds, spreading
        // towards the front.
        float turn = SWELL * (1.0 - f.counts.z);
        float spread = 1.0 + dy / (w * 0.16);
        vec2 q = vec2((px.x - w * 0.5) / spread / (u * 15.0), dy / (u * 6.5) / sqrt(spread));
        q.x -= q.y * 0.55;
        q += 0.8 * vec2(sin(q.y * 0.9 + turn), sin(q.x * 0.7 - turn));
        float a = max(1.0 - abs(sin(q.y * 1.5 + sin(q.x * 1.1 + turn) * 1.6)) * 1.5, 0.0);
        float b = max(1.0 - abs(sin(q.x * 0.9 + q.y * 0.6 + sin(q.y * 1.3 - turn) + 2.0)) * 1.7, 0.0);
        float light = a * a * (0.35 + 0.65 * b) + 0.45 * b * b * a;
        float reach = exp(-dy / (w * 0.17)) * smoothstep(0.0, u * 5.0, dy) * exp(-sq((px.x / w - 0.5) / 0.55));
        c += vec3(1.0, 0.27, 0.012) * PLAY * there * (light * 0.34 + 0.014) * (1.0 - 0.4 * RAIN) * reach * words;
    }
    if (FOG > 0.0) c = mix(c, window_tone() * mix(0.040, 0.016, NIGHT), FOG * exp(-dy / (w * 0.14)) * (0.5 + 0.5 * noise(vec2(px.x / (u * 30.0) + f.screen.z * 0.05, dy / (u * 12.0)))));
    if (SUN > 0.0) {
        // The window's bars laid hard across the stone.
        vec2 q = vec2(px.x / w + dy / w * 0.9, dy / w);
        float bars = smoothstep(0.012, 0.03, abs(fract(q.x / 0.16) - 0.5) * 0.16) * smoothstep(0.008, 0.02, abs(fract(q.y / 0.09) - 0.5) * 0.09);
        c += window_tone() * SUN * bars * 0.040 * (1.0 - smoothstep(0.25, 0.75, q.x)) * exp(-dy / (w * 0.22)) * (1.0 - NIGHT);
    }
    return c;
}

mediump vec3 pet_light_on_floor(mediump vec3 c, vec2 px) {
    if (f.pet.w <= 0.0) return c;
    float tall = f.pet.y * f.screen.y;
    vec2 p = vec2(px.x - f.screen.x * f.counts.w, px.y - f.pet.x * f.screen.y) / tall;
    // His shadow, away from the window, and his red given back by the stone.
    c *= 1.0 - 0.62 * f.pet.w * exp(-sq((p.x - 0.05) / 0.40) - sq(p.y / 0.06));
    c *= 1.0 - 0.28 * f.pet.w * exp(-sq((p.x - 0.55) / 0.55) - sq((p.y - 0.06) / 0.09));
    if (p.y > 0.0) c += RED_ * f.pet.w * 0.10 * exp(-sq(p.x / 0.36) - sq((p.y - 0.22) / 0.18));
    return c;
}

void main() {
    vec2 px = gl_FragCoord.xy * f.screen.xy / ceil(f.screen.xy * 0.5);
    float u = UNIT, floor_y = floor_now();
    float there = f.own[10].z, sh = sunk();
    mediump vec3 c = wall(px);
    // The floor leaves as the app sheet rises: its edge would travel down the page under the icons, so it is gone early.
    float floored = 1.0 - smoothstep(0.0, 0.14, sh);
    if (floored > 0.0 && px.y > floor_y - u * 2.0)
        c = mix(c, floor_at(vec2(px.x, max(px.y, floor_y))), floored * smoothstep(floor_y - u * 2.0, floor_y + u * 0.5, px.y));
    // The shadow each digit leaves on the wall, away from the window.
    if (px.y < floor_y && there > 0.0 && sh < 1.0 && vessel_share() < 0.5) {
        int i;
        float s = glass_near(px - vec2(u * 9.0, u * 6.0), u * 8.0, i);
        c *= 1.0 - 0.45 * (1.0 - smoothstep(-u * 5.0, u * 8.0, s)) * there * (1.0 - sh);
    }
    if ((RAIN > 0.0 || SNOW > 0.0 || FOG > 0.0 || SUN > 0.0 || PLAY > 0.0) && floored > 0.0 && px.y > floor_y - u)
        c = mix(c, floor_air(c, px), floored);
    c = pet_light_on_floor(c, px);
    // What a mark stands on: a dark line, and its red thrown down.
    for (int m = 0; m < 12; m++) {
        if (!drawn_mark(m)) continue;
        tuned = f.kinds[m].x < 1.5 ? 0.0 : 1.0;
        vec4 box = mark_box(m);
        float weight = f.kinds[m].y, fill = mark_fill(m);
        float below = px.y - (box.y + box.w);
        float across = (px.x - box.x) / box.z;
        float along = 1.0 - smoothstep(0.75, 1.02, abs(across));
        c *= 1.0 - 0.6 * along * weight * bump(below, 1.0, box.w * 0.10 + 2.0);
        if (fill >= 0.0 && below > 0.0) {
            float pool = along * weight * exp(-below / (min(box.w, f.screen.x * 0.06) * 0.45));
            c += RED * pool * (0.07 + 0.25 * pow(noise(vec2(px.x / (box.w * 0.55), below / (box.w * 0.3))), 3.0));
        }
    }
    colour = vec4(pack_light(c) + (hash(px) - 0.5) / 255.0, 1.0);
}
