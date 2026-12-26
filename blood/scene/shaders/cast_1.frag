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
    float inside = smoothstep(0.34, 0.12, q.x) * smoothstep(0.52, 0.20, q.y);
    return inside * (1.0 - 0.8 * bar);
}

mediump vec3 wall(vec2 px) {
    float w = f.screen.x;
    vec2 p = px / w;
    mediump vec3 tone = window_tone();
    mediump vec3 base = mix(vec3(0.0030, 0.0021, 0.0020), vec3(0.0021, 0.0017, 0.0017), smoothstep(0.1, 1.5, p.y));
    base = mix(base, vec3(0.0022, 0.0028, 0.0055), NIGHT * 0.7);
    // The beam, soft and narrow, from the upper left.
    float along = dot(p, normalize(vec2(0.62, 0.78)));
    float across = dot(p - vec2(0.02, 0.0), normalize(vec2(0.78, -0.62)));
    float beam = exp(-sq(across / 0.19)) * exp(-along * 1.7);
    float lit = panes(p);
    float strength = mix(1.0, 0.45, CLOUD) * mix(1.0, 0.45, NIGHT) * (1.0 - 0.25 * RAIN);
    mediump vec3 c = base + tone * (beam * 0.070 + lit * 0.90 * exp(-along * 1.9)) * strength;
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
    mediump vec3 c = vec3(0.0030, 0.0021, 0.0020);
    c *= 0.90 + 0.20 * noise(px * vec2(0.30, 0.8));
    // The window on the stone, to the left, in front of the glass.
    c += window_tone() * 0.022 * exp(-sq((px.x / w - 0.16) / 0.30) - sq((far - 0.25) / 0.35)) * (1.0 - 0.5 * NIGHT);
    c += vec3(0.035, 0.012, 0.004) * NIGHT * exp(-sq(px.x / w - 0.9) * 8.0 - far * far);
    // Where stone meets wall the light lies along it.
    c += window_tone() * 0.034 * exp(-dy / (w * 0.10) - sq((px.x / w - 0.22) / 0.55)) * (1.0 - 0.5 * NIGHT);
    float reach = h * 0.10;
    if (there <= 0.0 || dy > reach) return c;
    float fade = 1.0 - dy / reach;
    int i;
    if (vessel_share() < 0.5) {
        // The mirror image: it blurs and is gone within a tenth of the window.
        vec2 m = vec2(px.x + (noise(px * vec2(0.02, 0.09)) - 0.5) * dy * 0.08, floor_y - dy * 1.3 - u * 1.0);
        float blur = 2.0 + dy * 0.18;
        float d = glass_near(m, 4.0 * (blur + u), i);
        float ins = smoothstep(blur, -blur, d);
        float wet = smoothstep(-blur, blur, m.y - level_of(i));
        float edge = bump(d, -u * 1.5, blur + u);
        mediump vec3 image = mix(vec3(0.010, 0.006, 0.005), RED * 0.16, wet) * (1.0 + 0.9 * PULSE * wet);
        c = mix(c, image, ins * sq(fade) * fade * 0.8);
        c += mix(window_tone() * 0.10, RED_HOT * 0.14, wet) * edge * sq(fade) * fade;
    }
    // Where the glass stands, and whether there is liquid low in it.
    float stand = glass_near(vec2(px.x, floor_y - u * 2.0), u * 9.0, i);
    float red = step(level_of(i), floor_y - u * 8.0);
    // Where the glass stands it keeps the light off the stone, close under it and softly round it.
    c *= 1.0 - 0.72 * smoothstep(u * 9.0, -u * 3.0, stand) * exp(-dy / (u * 5.0));
    // Red light let through, lying on the stone just in front: a tight pool, and broad ones further out where the
    // liquid's curve gathers it, leaning away from the window.
    float near = smoothstep(u * 9.0, -u * 4.0, glass_near(vec2(px.x - dy * 0.7, floor_y - u * 5.0), u * 9.0, i)) * red;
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
    c *= 1.0 - 0.85 * smoothstep(u * 2.0, -u * 1.5, stand) * exp(-dy / (u * 1.4));
    c += (RED_HOT * 0.55 * red + window_tone() * 0.05) * smoothstep(u * 0.5, -u * 3.0, stand) * bump(dy, u * 1.9, u * 0.55);
    return c;
}

mediump vec3 pet_light_on_floor(mediump vec3 c, vec2 px) {
    if (f.pet.w <= 0.0) return c;
    float tall = f.pet.y * f.screen.y;
    vec2 p = vec2(px.x - f.screen.x * f.counts.w, px.y - f.pet.x * f.screen.y) / tall;
    // His shadow, away from the window, and his red given back by the stone.
    c *= 1.0 - 0.62 * f.pet.w * exp(-sq((p.x - 0.05) / 0.40) - sq(p.y / 0.06));
    c *= 1.0 - 0.28 * f.pet.w * exp(-sq((p.x - 0.55) / 0.55) - sq((p.y - 0.06) / 0.09));
    if (p.y > 0.0) c += RED * f.pet.w * 0.10 * exp(-sq(p.x / 0.36) - sq((p.y - 0.22) / 0.18));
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
        c *= 1.0 - 0.45 * smoothstep(u * 8.0, -u * 5.0, s) * there * (1.0 - sh);
    }
    c = pet_light_on_floor(c, px);
    // What a mark or the vessel stands on: a dark line, and its red thrown down.
    for (int m = -1; m < 12; m++) {
        vec4 box;
        float weight, fill;
        if (m < 0) {
            if (vessel_share() <= 0.0) continue;
            box = vessel_box();
            weight = vessel_share() * there;
            fill = 0.42;
        } else {
            if (!drawn_mark(m)) continue;
            box = mark_box(m);
            weight = f.kinds[m].y;
            fill = mark_fill(m);
        }
        float below = px.y - (box.y + box.w);
        float across = (px.x - box.x) / box.z;
        float along = smoothstep(1.02, 0.75, abs(across));
        c *= 1.0 - 0.6 * along * weight * bump(below, 1.0, box.w * 0.10 + 2.0);
        if (fill >= 0.0 && below > 0.0) {
            float pool = along * weight * exp(-below / (min(box.w, f.screen.x * 0.06) * 0.45));
            c += RED * pool * (0.07 + 0.25 * pow(noise(vec2(px.x / (box.w * 0.55), below / (box.w * 0.3))), 3.0));
        }
    }
    colour = vec4(pack_light(c) + (hash(px) - 0.5) / 255.0, 1.0);
}
