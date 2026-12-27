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
    // Cloud passing over: the light on the wall swells and fades, slowly.
    if (OVERCAST > 0.0) strength *= 1.0 - OVERCAST * 0.55 * smoothstep(0.25, 0.75, noise(p * vec2(1.6, 2.6) + vec2(f.screen.z * 0.05, 0.0)));
    mediump vec3 c = base + tone * (beam * 0.070 + lit * 0.90 * exp(-along * 1.9)) * strength;
    if (RAIN > 0.0) {
        float fade = RAIN * exp(-p.y * 0.9);
        float near = runs(p, 18.0, 3.0), far = runs(p, 46.0, 11.0);
        // On the pane's light they are shadow with a bright edge; over the rest of the wall they barely catch.
        c *= 1.0 - 0.75 * near * lit * fade;
        c += tone * (near * (0.050 + 0.55 * lit * exp(-along * 1.6)) + far * (0.022 + 0.20 * lit)) * fade;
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
    if (f.tune.a > 0.0) {
        // The music's colour: long shafts from the right, and a low glow that breathes behind the glass.
        vec2 from = p - vec2(1.22, 0.30);
        float turn = atan(from.y, -from.x);
        float shaft = smoothstep(0.42, 0.95, noise(vec2(turn * 11.0 + sin(SWELL * 0.5) * 0.8, 2.0)));
        c += f.tune.rgb * f.tune.a * shaft * 0.085 * exp(-sq(length(from) / 0.95)) * smoothstep(0.02, 0.3, length(from));
        c += f.tune.rgb * f.tune.a * (0.010 + 0.004 * sin(SWELL)) * exp(-sq((p.x - 0.5) / 0.62) - sq((px.y - FLOOR_Y + w * 0.12) / (w * 0.42)));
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
    float reach = h * (0.14 + 0.05 * RAIN);
    if (there <= 0.0 || dy > reach) return c;
    float fade = 1.0 - dy / reach;
    int i;
    if (vessel_share() < 0.5) {
        // The mirror image: polished stone holds it, blurring, for a seventh of the window; wet, for longer.
        vec2 m = vec2(px.x + (noise(px * vec2(0.02, 0.09)) - 0.5) * dy * 0.08, floor_y - dy * (1.0 - 0.2 * RAIN) - u * 1.0);
        float blur = 1.5 + dy * (0.08 - 0.03 * RAIN);
        // A wet floor breaks the image sideways.
        if (RAIN > 0.0) m.x += RAIN * (noise(vec2(px.x / (u * 9.0), px.y / (u * 1.4) + WET_CLOCK * 0.8)) - 0.5) * u * 4.0;
        float d = glass_near(m, 4.0 * (blur + u), i);
        float ins = 1.0 - smoothstep(-blur, blur, d);
        float wet = smoothstep(-blur, blur, m.y - level_of(i));
        float edge = bump(d, -u * 1.5, blur + u);
        mediump vec3 image = mix(vec3(0.010, 0.006, 0.005), RED * 0.34, wet) * (1.0 + 0.9 * PULSE * wet);
        float shown = sq(fade);
        if (RAIN > 0.0) shown = mix(shown, fade * 0.75, RAIN * (1.0 - smoothstep(u * 20.0, u * 110.0, dy)));
        shown *= 1.0 - 0.55 * f.tune.a * smoothstep(u * 4.0, u * 40.0, dy);
        c = mix(c, image, ins * shown * 0.9);
        c += mix(window_tone() * 0.20, RED_HOT * 0.30, wet) * edge * shown * (1.0 + 1.0 * RAIN);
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

// Rain striking the wet floor: flat rings that open and go, smaller and closer further back.
float rings(vec2 at, float seed) {
    float n = floor(at.y);
    at.x += hash(vec2(n, seed)) * 7.0;
    vec2 cell = floor(at);
    float h = hash(cell + seed);
    float age = fract(WET_CLOCK * (0.55 + 0.4 * h) + h * 9.0);
    vec2 d = fract(at) - 0.5 - (vec2(fract(h * 13.0), fract(h * 29.0)) - 0.5) * 0.25;
    d.x *= 1.25;
    float r = length(d);
    return (bump(r, 0.06 + 0.30 * age, 0.022) + 0.5 * bump(r, 0.02 + 0.18 * age, 0.018)) * sq(1.0 - age) * step(0.62, h);
}

// What the weather and the music leave on the floor, all the way down to the foot of the window.
mediump vec3 floor_air(mediump vec3 c, vec2 px) {
    float u = UNIT, w = f.screen.x, floor_y = floor_now();
    float dy = max(px.y - floor_y, 0.0);
    float there = f.own[10].z * (1.0 - sunk());
    // Words stand further down: what lies there is kept low.
    float words = 1.0 - 0.65 * smoothstep(w * 0.10, w * 0.32, dy);
    if (RAIN > 0.0) {
        mediump vec3 tone = window_tone();
        float gloss = noise(vec2(px.x / (u * 2.4), dy / (u * 34.0) + 3.0));
        c += RAIN * tone * (0.004 + 0.055 * pow(gloss, 4.0)) * exp(-dy / (w * 0.34)) * words;
        float near = 1.0 / (0.55 + dy / (w * 0.45));
        float ring = rings(vec2(px.x / (w * 0.22), dy / (w * 0.060)), 5.0) + rings(vec2(px.x / (w * 0.13), dy / (w * 0.036) + 0.4), 17.0) * min(near, 1.0);
        c += RAIN * mix(tone, RED_HOT, 0.18 * there) * ring * 0.20 * words;
    }
    if (SNOW > 0.0) {
        // It has settled: thick against the foot of the glass, thinning in drifts towards the front.
        float drift = noise(vec2(px.x / (u * 26.0), dy / (u * 9.0)));
        float lie = SNOW * (0.45 + 0.55 * drift) * exp(-dy / (w * 0.045));
        mediump vec3 white = vec3(0.120, 0.150, 0.215) * (1.0 - 0.45 * NIGHT) * (0.85 + 0.3 * drift);
        c = mix(c, white + RED * 0.05 * there * exp(-dy / (u * 9.0)), lie * words * smoothstep(0.0, u * 1.5, dy + u));
    }
    if (f.tune.a > 0.0 && there > 0.0) {
        // Light thrown through the liquid, fanning out over the stone and turning slowly.
        float turn = atan(px.x - w * 0.5, dy + w * 0.30);
        float ray = noise(vec2(turn * 17.0 + sin(SWELL * 0.5) * 1.3, 1.0)) * 0.7 + 0.3 * noise(vec2(turn * 47.0 - SWELL * 0.3, dy / (u * 30.0)));
        c += f.tune.rgb * f.tune.a * there * pow(ray, 4.0) * 0.36 * exp(-dy / (w * 0.20)) * smoothstep(0.0, u * 6.0, dy) * words;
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
    if ((RAIN > 0.0 || SNOW > 0.0 || FOG > 0.0 || SUN > 0.0 || f.tune.a > 0.0) && floored > 0.0 && px.y > floor_y - u)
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
