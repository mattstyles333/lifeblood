#version 450
#extension GL_GOOGLE_include_directive : require
// The path-traced crust (proto/volcano), the melt's light on it, and the melt itself where it has broken open.
#include "volcano.glsl"

layout(location = 0) out vec4 colour;

float hash(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * 0.1031);
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}
float noise(vec2 p) {
    vec2 i = floor(p), u = fract(p);
    u = u * u * (3.0 - 2.0 * u);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), u.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), u.x), u.y);
}
float fbm(vec2 p) {
    return 0.57 * noise(p) + 0.29 * noise(mat2(1.6, 1.2, -1.2, 1.6) * p) + 0.14 * noise(mat2(1.2, -2.9, 2.9, 1.2) * p);
}
// The melt's colour at a temperature, as a film holds it: deep red at 900 K, yellow (never white) at 1450 K. Screen space.
vec3 glow(float kelvin) {
    vec3 c = vec3(0.0);
    c = mix(c, vec3(0.118, 0.012, 0.012), smoothstep(700.0, 800.0, kelvin));
    c = mix(c, vec3(0.282, 0.035, 0.035), clamp((kelvin - 800.0) / 100.0, 0.0, 1.0));
    c = mix(c, vec3(0.502, 0.078, 0.047), clamp((kelvin - 900.0) / 100.0, 0.0, 1.0));
    c = mix(c, vec3(0.784, 0.180, 0.031), clamp((kelvin - 1000.0) / 100.0, 0.0, 1.0));
    c = mix(c, vec3(0.953, 0.337, 0.031), clamp((kelvin - 1100.0) / 80.0, 0.0, 1.0));
    c = mix(c, vec3(1.000, 0.502, 0.063), clamp((kelvin - 1180.0) / 80.0, 0.0, 1.0));
    c = mix(c, vec3(1.000, 0.675, 0.141), clamp((kelvin - 1260.0) / 80.0, 0.0, 1.0));
    c = mix(c, vec3(1.000, 0.831, 0.314), clamp((kelvin - 1340.0) / 80.0, 0.0, 1.0));
    c = mix(c, vec3(1.000, 0.925, 0.549), clamp((kelvin - 1420.0) / 80.0, 0.0, 1.0));
    return c;
}
vec3 linear(vec3 c) { return pow(clamp(c, 0.0, 1.0), vec3(2.2)); }

// The melt in a figure: the baked skin carried along the baked flow in two overlapping turns, each unseen when it starts
// again, so it creeps without a jump; its openings brighten and close. Kelvin, and the sky's sheen on the skin.
vec2 melt(Cut c, vec2 p) {
    float clock = f.own[0].w;
    vec2 v = flow_at(c.digit, c.at);
    float one = fract(clock / 6.0), two = fract(clock / 6.0 + 0.5);
    float w = abs(2.0 * one - 1.0);
    vec4 still = cell_at(c.digit, c.at);
    vec4 a = cell_at(c.digit, c.at - v * 38.0 * (one - 0.5));
    vec4 b = cell_at(c.digit, c.at - v * 38.0 * (two - 0.5));
    // Nothing is carried in from the rock.
    if (a.a < 0.49) a = still;
    if (b.a < 0.49) b = still;
    vec2 skin = mix(a.rg, b.rg, w);
    // Blending two skins greys them: give the contrast back.
    float same = sqrt(w * w + (1.0 - w) * (1.0 - w));
    float t = clamp(0.58 + (skin.r - 0.58) / mix(1.0, same, 0.8), 0.0, 1.0);
    float live = noise(p / 27.0 + vec2(0.0, clock * 0.22)) - noise(p / 41.0 + vec2(clock * 0.13, 7.0));
    float kelvin = 808.0 + 710.0 * t + 110.0 * live * t + 40.0 * (f.own[1].x - 0.5) + 7.0 * min(f.own[1].y, 5.0);
    return vec2(kelvin, skin.g);
}

// The crust round a figure as it changes: how far each piece opens ahead, and its number.
float piece(vec2 p) { return noise(p / 61.0 + 4.0); }

// The nearest opening at an art pixel: how far inside, how cooled over (0 live), and in which figure.
struct Hole { Cut c; float d, cooled; };
Hole opening(Line l, vec2 p) {
    Hole best = Hole(NOWHERE, -48.0, 0.0);
    // Above and below the time there is nothing to cut.
    if (p.y < l.top - 0.1 * l.wide || p.y > l.top + 1.36 * l.wide) return best;
    int now = int(f.own[0].x), before = int(f.own[0].y);
    float turn = f.own[0].z;
    for (int i = 0; i < 4; i++) {
        float left = cell_left(l, i), across = p.x - left;
        if (across < -0.125 * l.wide || across > 1.125 * l.wide) continue;
        int a = (now >> (12 - 4 * i)) & 15, b = (before >> (12 - 4 * i)) & 15;
        Cut c = figure(l, left, a > 9 ? 11 : a, p);
        float d = c.d, cooled = 0.0;
        if (a != b && turn < 1.0) {
            // The new figure cracks open from its middle out, piece by piece; the old one skins over and closes.
            float jag = piece(p);
            float open = smoothstep(0.0, 1.0, turn * 1.45 - 0.35 * jag);
            d -= 46.0 * (1.0 - open) + (turn < 0.02 ? 60.0 : 0.0);
            Cut old = figure(l, left, b > 9 ? 11 : b, p);
            float od = old.d - 46.0 * smoothstep(0.35, 1.0, turn + 0.3 * (jag - 0.5)) - (turn > 0.98 ? 60.0 : 0.0);
            if (od > d) { d = od; c = old; cooled = smoothstep(0.0, 0.65, turn); }
        }
        if (d > best.d) best = Hole(c, d, cooled);
    }
    Cut dots = colon(l, p);
    if (dots.d > best.d) best = Hole(dots, dots.d, 0.0);
    return best;
}

// Straight runs from one random turn to the next, -0.5..0.5.
float jag(float y, float seed) {
    float i = floor(y), u = fract(y);
    return mix(hash(vec2(i, seed)), hash(vec2(i + 1.0, seed)), u) - 0.5;
}

// The thin crack that runs from the figures to just above a question.
float crack_in(Line l, vec2 p) {
    if (f.mood.x < 0.01) return -40.0;
    for (int i = 0; i < int(f.counts.x + 0.5); i++) {
        if (f.kinds[i].x != 1.0) continue;
        vec4 box = f.boxes[i] * f.screen.xyxy * art_scale();
        float top = l.top + 0.86 * l.tall, end = min(box.y - 30.0, 0.592 * f.screen.y * art_scale());
        if (p.y < top || p.y > end) return -40.0;
        float along = (p.y - top) / max(end - top, 1.0);
        if (along > f.mood.x) return -40.0;
        float from = cell_left(l, 1) + 0.60 * l.wide, to = box.x + 0.42 * box.z;
        float x = mix(from, to, along) + jag(p.y / 83.0, 1.0) * 70.0 + jag(p.y / 23.0, 2.0) * 22.0 + jag(p.y / 7.0, 3.0) * 6.0;
        float half_wide = mix(9.0, 1.4, pow(along, 0.7)) * (0.65 + 0.7 * noise(vec2(p.y / 29.0, 4.0)));
        return half_wide - abs(p.x - x);
    }
    return -40.0;
}

// How much light figure `i`'s opening throws now: it dims as its crust skins over, and rises as the new one tears.
float slot_heat(int i) {
    int a = (int(f.own[0].x) >> (12 - 4 * i)) & 15, b = (int(f.own[0].y) >> (12 - 4 * i)) & 15;
    float turn = f.own[0].z;
    float seen = a <= 9 ? 1.0 : 0.0;
    if (a != b && turn < 1.0) seen = mix(b <= 9 ? 1.0 : 0.0, seen, turn) * (1.0 - 0.65 * sin(3.14159 * turn));
    return seen * (0.9 + 0.2 * noise(vec2(f.own[0].w * 0.8, float(i) * 7.3)));
}

layout(location = 0) flat in int over;

void main() {
    vec2 screen_p = gl_FragCoord.xy;
    vec2 p = screen_p * art_scale();
    // The second draw goes over him: the shadow he stands in and the melt's light on him.
    float tall = f.pet.y * f.screen.y * art_scale();
    vec2 from_feet = (p - vec2(f.counts.w * f.screen.x, f.pet.x * f.screen.y) * art_scale()) / max(tall, 1.0);
    if (over == 1) {
        if (f.pet.w < 0.5 || abs(from_feet.x) > 0.9 || from_feet.y > 0.3 || from_feet.y < -1.1) discard;
        // His body: a ball above his feet, warm from above and to the left.
        vec2 q = (from_feet - vec2(0.0, -0.52)) / vec2(0.46, 0.46);
        float body = smoothstep(1.12, 0.88, length(q));
        float facing = dot(q, vec2(-0.72, -0.69));
        float dark = body * 0.30 * smoothstep(0.5, -0.8, facing);
        vec3 warm = vec3(0.16, 0.070, 0.012) * body * smoothstep(0.1, 1.0, facing);
        // Under his feet the rock is his shadow, not his colour: red is for what needs the owner. A little of the
        // melt's light lies beside it.
        vec2 g = (from_feet - vec2(0.05, 0.11)) / vec2(0.62, 0.17);
        float under = exp(-dot(g, g) * 1.6) * smoothstep(-0.04, 0.05, from_feet.y);
        float lit_ground = exp(-dot(g - vec2(-0.9, 0.0), g - vec2(-0.9, 0.0)) * 1.3);
        // Gone before the edge of what is drawn for him.
        float inside = smoothstep(0.30, 0.16, from_feet.y) * smoothstep(0.90, 0.62, abs(from_feet.x));
        dark = max(dark, 0.85 * under * inside);
        warm += vec3(0.11, 0.046, 0.007) * lit_ground * inside * smoothstep(-0.02, 0.08, from_feet.y) * (1.0 - body);
        colour = vec4(warm, dark);
        return;
    }
    // The foot of the screen is black, and costs nothing: words are there.
    float shown = 1.0 - smoothstep(0.52, 0.625, screen_p.y / f.screen.y);
    // Over the far swells the night takes it: ragged, as rock is, not a ruled line.
    shown *= smoothstep(0.09, 0.23, screen_p.y / f.screen.y + (fbm(p / vec2(260.0, 90.0)) - 0.5) * 0.09
        - 0.05 * smoothstep(0.62, 0.95, screen_p.x / f.screen.x));
    if (p.y >= ART_H - 1.0 || (shown <= 0.0 && f.mood.x < 0.01)) { colour = vec4(0.0, 0.0, 0.0, 1.0); return; }
    bool day = f.who.w < 0.5;
    float clock = f.own[0].w;
    Line l = time_box();
    bool has_time = f.clock.z > 0.0;

    // The view shifts a little with the pages and the phone: what stands higher moves further.
    float rise = rock_at(p).b - 0.35;
    vec2 ap = p + vec2(f.mood.z * 46.0 + f.mood.y * 60.0, f.mood.w * 34.0) * rise;
    // Heat shimmer over the openings.
    if (has_time && f.own[1].z < 0.5) {
        float above = smoothstep(260.0, 40.0, l.top + 40.0 - p.y) * step(p.y, l.top + 40.0)
            * step(abs(p.x - 540.0), 1.7 * l.wide);
        ap.x += above * (noise(vec2(p.x / 26.0, p.y / 17.0 + clock * 3.3)) - 0.5) * 3.2;
    }
    vec3 map = rock_at(ap);

    Hole hole = Hole(NOWHERE, -48.0, 0.0);
    if (has_time) hole = opening(l, p);
    float thin = has_time ? crack_in(l, p) : -40.0;

    // ---- the rock, as it was path-traced, and the melt's light raking it
    float base = pow(day ? map.g : map.r, 2.2);
    // By night the backs of the folds are lifted, so that the moon shows silver on them; the deep stays black.
    vec3 rock = day ? base * vec3(0.74, 0.98, 1.55) * 1.15
        : base * vec3(0.80, 0.98, 1.35) * (1.0 + 1.7 * smoothstep(0.05, 0.30, map.r));
    vec4 four = textureLod(baked, (clamp(ap * 0.5, vec2(0.5), vec2(539.5, 799.5)) + vec2(0.0, ART_H)) / TEX, 0.0);
    float dots = textureLod(baked, (clamp(ap * 0.5, vec2(0.5), vec2(539.5, 799.5)) + vec2(540.0, ART_H)) / TEX, 0.0).r;
    float light = 0.0;
    if (has_time) {
        four = pow(four, vec4(1.6));
        light = four.x * slot_heat(0) + four.y * slot_heat(1) + four.z * slot_heat(2) + four.w * slot_heat(3)
            + pow(dots, 1.6);
    }
    float power = (0.85 + 0.3 * f.own[1].x + 0.04 * f.own[1].y) * (day ? 0.75 : 1.0);
    // Orange where it falls strongly, deeper red as it dies away.
    light *= smoothstep(0.0, 0.3, light) * 0.6 + 0.4;
    // It catches on the ridges nearest the figures.
    float ridge = smoothstep(0.04, 0.42, day ? map.g * 0.7 : map.r);
    rock += light * power * vec3(1.0, 0.22 + 0.24 * light, 0.02 + 0.06 * light) * (1.6 + 9.0 * ridge);
    // Warm glints where the moon's silver is, near the time.
    rock += vec3(1.0, 0.42, 0.08) * smoothstep(0.0, 0.25, light) * smoothstep(0.16, 0.5, day ? 0.0 : map.r) * 0.22 * power;
    vec3 lit = rock;

    // ---- the broken lip, and the melt down in the opening
    if (hole.c.digit >= 0) {
        vec4 cell = cell_at(hole.c.digit, hole.c.at);
        // Rock slabs standing round it: the sky on their backs, the melt on the faces turned to it.
        float cover = (hole.c.d < -3.0 ? cell.r : 1.0) * smoothstep(-47.0, -34.0, hole.d) * (1.0 - hole.cooled);
        if (hole.d < 1.0 && hole.c.d < 0.0 && cover > 0.0) {
            vec3 stone = cell.g * (day ? vec3(0.40, 0.45, 0.62) : vec3(0.24, 0.27, 0.34))
                + cell.b * power * vec3(1.05, 0.40, 0.05);
            lit = mix(lit, linear(stone), cover);
        }
        if (hole.d > -1.0) {
            vec2 m = melt(hole.c, p);
            // It lies in the rock: the broken edge above throws its shade down onto it, deeper here than there.
            // Shaded is cooler, not dimmed: yellow dimmed is olive.
            float over_it = cell_at(hole.c.digit, hole.c.at - vec2(3.0, 6.0 + 9.0 * noise(p / 31.0))).a;
            float open_above = smoothstep(0.43, 0.58, over_it);
            vec3 in_hole = linear(glow(m.x - hole.cooled * 620.0 - 330.0 * (1.0 - open_above)) * mix(0.6, 1.0, open_above)
                + m.y * vec3(0.30, 0.20, 0.22));
            lit = mix(lit, in_hole, smoothstep(-1.0, 1.0, hole.d));
        }
    }
    if (thin > -1.2) {
        // Question waiting: the crack, its melt running down it.
        float run = noise(vec2(p.x / 5.0, (p.y - clock * 13.0) / 17.0));
        float kelvin = 960.0 + 330.0 * run * smoothstep(0.0, 3.0, thin) + 60.0 * smoothstep(1.0, 6.0, thin);
        lit = mix(lit, linear(glow(kelvin)), smoothstep(-1.2, 1.2, thin));
    }

    // ---- rare sparks: now and then two or three spit up from one place, and are gone within a second
    if (has_time && f.own[1].z < 0.5 && p.y < l.top + l.tall && p.y > l.top - 330.0) {
        float turn = floor(clock / 9.0), age = clock - 9.0 * turn;
        if (age < 1.0) {
            vec2 from = vec2(l.left + l.wide * (0.3 + 2.6 * hash(vec2(turn, 9.0))), l.top + 0.08 * l.tall);
            for (int k = 0; k < 3; k++) {
                vec2 v = vec2((hash(vec2(turn, float(k))) - 0.5) * 260.0, -260.0 - 200.0 * hash(vec2(turn, float(k) + 4.0)));
                vec2 q = p - from - v * age - vec2(0.0, 0.5 * 320.0 * age * age);
                vec2 tail = (v + vec2(0.0, 320.0 * age)) * 0.032;
                float along = clamp(dot(q, -tail) / max(dot(tail, tail), 1.0), 0.0, 1.0);
                lit += glow(1500.0 - 350.0 * age) * 1.5 * smoothstep(2.4, 0.6, length(q + tail * along))
                    * (1.0 - age) * (1.0 - 0.6 * along);
            }
        }
    }

    // Words are on true black: nothing under a question or a line, the crack stops above the question.
    float clear = shown;
    for (int i = 0; i < int(f.counts.x + 0.5); i++) {
        if (f.kinds[i].x == 6.0) continue;
        vec4 box = f.boxes[i] * f.screen.xyxy;
        clear *= 1.0 - f.kinds[i].y * smoothstep(box.y - 46.0, box.y - 6.0, screen_p.y)
            * smoothstep(box.y + box.w + 46.0, box.y + box.w + 6.0, screen_p.y);
    }
    if (thin > -3.0) clear = max(clear, smoothstep(-3.0, 0.0, thin));
    // His own shadow on the crust.
    if (f.pet.w > 0.5) {
        vec2 q = (screen_p - vec2(f.counts.w * f.screen.x, f.pet.x * f.screen.y)) / (f.pet.y * f.screen.y);
        lit *= 1.0 - 0.7 * exp(-dot((q - vec2(0.14, 0.0)) * vec2(2.0, 9.0), (q - vec2(0.14, 0.0)) * vec2(2.0, 9.0)));
    }
    vec3 out_colour = pow(clamp(lit * clear, 0.0, 1.0), vec3(1.0 / 2.2));
    // A toe, so that the deep shade between folds is the screen's own black.
    out_colour = max(out_colour - (day ? 0.012 : 0.022), 0.0) / (day ? 0.988 : 0.978);
    // Dithered, but black stays black.
    float dither = (hash(screen_p) - 0.5) / 255.0;
    colour = vec4(out_colour + dither * step(vec3(0.004), out_colour), 1.0);
}
