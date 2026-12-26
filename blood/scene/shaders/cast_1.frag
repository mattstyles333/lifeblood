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
    float soft = 0.012 + 0.022 * CLOUD + 0.045 * smoothstep(0.0, 0.5, p.x + p.y * 0.4);
    vec2 cell = vec2(0.135, 0.185);
    vec2 m = abs(fract((q - vec2(0.012, 0.02)) / cell) - 0.5) * cell;
    float bar = smoothstep(cell.x * 0.5 - 0.005 - soft, cell.x * 0.5 - 0.005 + soft, m.x);
    bar = max(bar, smoothstep(cell.y * 0.5 - 0.006 - soft, cell.y * 0.5 - 0.006 + soft, m.y));
    float inside = smoothstep(0.36, 0.14, q.x) * smoothstep(0.56, 0.24, q.y);
    return inside * (1.0 - 0.75 * bar);
}

vec3 wall(vec2 px) {
    float w = f.screen.x;
    vec2 p = px / w;
    vec3 tone = window_tone();
    vec3 base = mix(vec3(0.0058, 0.0034, 0.0028), vec3(0.0030, 0.0022, 0.0021), smoothstep(0.1, 1.5, p.y));
    base = mix(base, vec3(0.0032, 0.0040, 0.0075), NIGHT * 0.7);
    // The beam, broad and soft, from the upper left down to the middle.
    float along = dot(p, normalize(vec2(0.62, 0.78)));
    float across = dot(p - vec2(0.02, 0.0), normalize(vec2(0.78, -0.62)));
    float beam = exp(-sq(across / 0.26)) * exp(-along * 1.35);
    float lit = panes(p);
    float strength = mix(1.0, 0.45, CLOUD) * mix(1.0, 0.45, NIGHT) * (1.0 - 0.25 * RAIN);
    vec3 c = base + tone * (beam * 0.095 + lit * 0.72 * exp(-along * 2.0)) * strength;
    // At night a low lamp, warm, off to the right.
    c += vec3(0.085, 0.030, 0.008) * NIGHT * exp(-sq((p.x - 1.02) / 0.42) - sq((px.y - FLOOR_Y) / (w * 0.34)));
    return c;
}

// The floor under the sculpture: the stone, what it mirrors and the light thrown through the liquid.
vec3 floor_at(vec2 px) {
    float u = UNIT, w = f.screen.x;
    float dy = px.y - floor_now();
    float far = dy / (u * 26.0);
    vec3 c = wall(vec2(px.x, floor_now() - dy * 0.35)) * 0.5;
    float grain = noise(px * vec2(0.35, 0.9)) * 0.5 + noise(px * 0.08) * 0.5;
    c = mix(c, vec3(0.0075, 0.0046, 0.0038), 0.6) * (0.82 + 0.36 * grain);
    c += window_tone() * 0.034 * exp(-sq((px.x / w - 0.30) / 0.50) - sq((far - 0.30) / 0.55)) * (1.0 - 0.5 * NIGHT);
    c += vec3(0.05, 0.018, 0.005) * NIGHT * exp(-sq(px.x / w - 0.9) * 8.0 - far * far);
    float out_fade = smoothstep(u * 58.0, u * 30.0, dy);
    if (out_fade > 0.0) {
        vec2 g;
        int i;
        // The mirror image, soft, and softer the further out.
        vec2 m = vec2(px.x + sin(px.y * 0.21) * far * u * 1.5, floor_now() - dy * 1.5 - u * 0.5);
        float d = sculpture(m, g, i);
        float blur = u * 0.6 + dy * 0.22;
        float ins = smoothstep(blur, -blur, d);
        float fade = exp(-dy / (u * 9.0)) * out_fade * f.own[10].z;
        float wet = smoothstep(-blur, blur, m.y - level_of(i));
        vec3 image = mix(vec3(0.040, 0.025, 0.020), RED * 0.36, wet);
        c = mix(c, image * (1.0 + 1.1 * PULSE * wet), ins * fade * 0.6);
        c += vec3(0.5, 0.3, 0.22) * bump(d, -u, blur * 0.7) * fade * 0.16;
        // Red light thrown forward and to the right, in streaks.
        vec2 q = vec2(px.x - dy * 0.9, floor_now() - u * 7.0 - dy * 0.5);
        float dc = sculpture(q, g, i);
        float throwing = smoothstep(u * 7.0, -u * 6.0, dc) * step(level_of(i), floor_now() - u * 6.0);
        float streak = noise(vec2((px.x - dy * 1.3) / (u * 6.5), dy / (u * 9.0)));
        float thread = pow(1.0 - abs(noise(vec2((px.x - dy * 1.1) / (u * 5.0) + 7.0 + noise(px / (u * 9.0)) * 1.6, dy / (u * 3.5))) * 2.0 - 1.0), 7.0);
        float reach = smoothstep(0.0, u * 2.5, dy) * exp(-dy / (u * 6.0)) * out_fade * f.own[10].z;
        float pools = smoothstep(0.30, 0.75, noise(vec2((px.x - dy * 0.8) / (u * 11.0), dy / (u * 6.0))));
        c += RED * throwing * reach * (0.04 + 1.1 * sq(streak) * pools + 0.12 * thread * streak * pools) * (1.0 + PULSE);
        c += RED_HOT * f.own[10].z * throwing * pow(pools, 3.0) * sq(streak) * bump(dy, u * 4.0, u * 2.6) * 0.8;
        c += vec3(1.0, 0.62, 0.45) * throwing * reach * pow(thread, 3.0) * 0.012;
        // Contact: the glass stands on it.
        float touch = sculpture(vec2(px.x, floor_now() - u * 1.6), g, i);
        c *= 1.0 - 0.75 * smoothstep(u * 3.0, -u * 2.0, touch) * exp(-dy / (u * 2.6)) * f.own[10].z;
        c += RED_HOT * f.own[10].z * 0.35 * smoothstep(u * 1.0, -u * 3.0, touch) * bump(dy, u * 2.4, u * 1.2) * step(level_of(i), floor_now() - u * 8.0);
    }
    return c;
}

vec3 pet_light_on_floor(vec3 c, vec2 px) {
    if (f.pet.w <= 0.0) return c;
    float tall = f.pet.y * f.screen.y;
    vec2 p = vec2(px.x - f.screen.x * 0.5, px.y - f.pet.x * f.screen.y) / tall;
    // His shadow, away from the window, and his red given back by the stone.
    c *= 1.0 - 0.62 * f.pet.w * exp(-sq((p.x - 0.05) / 0.40) - sq(p.y / 0.06));
    c *= 1.0 - 0.28 * f.pet.w * exp(-sq((p.x - 0.55) / 0.55) - sq((p.y - 0.06) / 0.09));
    if (p.y > 0.0) c += RED * f.pet.w * 0.16 * exp(-sq(p.x / 0.36) - sq((p.y - 0.30) / 0.22));
    return c;
}

void main() {
    vec2 px = gl_FragCoord.xy * f.screen.xy / ceil(f.screen.xy * 0.5);
    float u = UNIT, w = f.screen.x, floor_y = floor_now();
    float there = f.own[10].z, sh = sunk();
    vec3 c = px.y > floor_y - u * 1.5 ? floor_at(vec2(px.x, max(px.y, floor_y))) : wall(px);
    if (abs(px.y - floor_y) <= u * 1.5)
        c = mix(wall(px), c, smoothstep(floor_y - u * 1.5, floor_y + u * 1.5, px.y));
    // The shadow each digit leaves on the wall, away from the window.
    if (px.y < floor_y && there > 0.0 && sh < 1.0) {
        vec2 g;
        int i;
        float s = sculpture(px - vec2(u * 9.0, u * 6.0), g, i);
        c *= 1.0 - 0.42 * smoothstep(u * 8.0, -u * 5.0, s) * there * (1.0 - sh);
    }
    c = pet_light_on_floor(c, px);
    // What a mark stands on: a shadow, and its red thrown down.
    for (int m = 0; m < 12; m++) {
        if (!drawn_mark(m)) continue;
        vec2 g;
        Body b;
        mark_shape(m, px, g, b);
        float half_h = b.foot - (f.boxes[m].y + 0.5 * f.boxes[m].w) * f.screen.y;
        float half_w = max(f.boxes[m].z * f.screen.x * 0.5, half_h);
        if (f.kinds[m].x < 5.5) half_w = min(half_w, half_h * 1.6);
        float below = px.y - b.foot;
        float across = (px.x - b.centre) / (half_w * 0.85);
        float spread = exp(-across * across) * exp(-sq((below - b.unit * 5.0) / (b.unit * 8.0)));
        c *= 1.0 - 0.45 * spread * f.kinds[m].y * smoothstep(-b.unit * 4.0, 0.0, below);
        if (b.level < 1e5) c += RED * 0.24 * spread * f.kinds[m].y * (1.0 + b.pulse);
    }
    colour = vec4(pack_light(c) + (hash(px) - 0.5) / 255.0, 1.0);
}
