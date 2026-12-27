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
// Distance to the border between the two nearest points, and the number of the nearest one's cell.
vec2 plates(vec2 p) {
    vec2 i = floor(p), u = fract(p);
    float a = 8.0, b = 8.0, id = 0.0;
    for (int y = -1; y <= 1; y++)
        for (int x = -1; x <= 1; x++) {
            vec2 g = vec2(x, y), at = g + vec2(hash(i + g), hash(i + g + 19.7)) - u;
            float d = dot(at, at);
            if (d < a) { b = a; a = d; id = hash(i + g + 5.3); } else if (d < b) b = d;
        }
    return vec2(sqrt(b) - sqrt(a), id);
}

// A black body's colour as a camera sees it, exposed for the melt: nothing below 750 K, dull red, orange, yellow-white.
vec3 glow(float kelvin) {
    float t = clamp((kelvin - 800.0) / 700.0, 0.0, 1.15);
    float r = 2.6 * pow(t, 2.2);
    return vec3(r, r * clamp(0.02 + 0.62 * pow(t, 3.0), 0.0, 0.75), r * 0.30 * pow(t, 8.0));
}

// The skin over the melt at `s` along the stroke and `t` across it: how torn, its wrinkles, its clumping.
vec3 skin_at(float s, float t) {
    vec2 at = vec2(fract(s / 1080.0) * 1079.0 + 0.5, 2400.5 + mod(t + 128.0, 255.0));
    return textureLod(baked, at / TEX, 0.0).rgb;
}

// The melt at `c_s` along a stroke, `c_t` across it, `d` art pixels in from its bank: the temperature seen through the
// skin, in kelvin. The skin creeps by two blended phases of the flow, faster down the middle.
float melt_along(float c_s, float c_t, float d) {
    float clock = f.own[0].w;
    float mid = smoothstep(2.0, 31.0, d);
    float speed = 13.0 + 17.0 * mid;
    float one = fract(clock / 7.0), two = fract(clock / 7.0 + 0.5);
    float w = abs(2.0 * one - 1.0);
    float s = c_s + 26.0 * (c_t / 36.0) * (c_t / 36.0);
    vec3 skin = mix(skin_at(s - speed * one, c_t), skin_at(s - speed * two + 431.0, c_t + 97.0), w);
    // Blending two skins greys them: give the contrast back.
    float same = sqrt(w * w + (1.0 - w) * (1.0 - w));
    skin.r = clamp(0.2 + (skin.r - 0.2) / same, 0.0, 1.0);
    float swell = noise(vec2((c_s - clock * 9.0) / 120.0, c_t / 50.0));
    float heat = mid * (0.5 + 1.5 * swell * swell) * (0.55 + 1.0 * skin.b);
    float dark = 925.0 + 210.0 * heat - 150.0 * skin.g * (1.0 - 0.3 * mid);
    float bright = 1120.0 + 215.0 * min(heat, 1.15) + 130.0 * skin.r;
    float open = smoothstep(0.52 - 0.34 * min(heat, 1.0), 1.12 - 0.34 * min(heat, 1.0), skin.r);
    return mix(dark, bright, open) + 40.0 * (f.own[1].x - 0.5) + 7.0 * min(f.own[1].y, 5.0);
}
float melt(Cut c) {
    return melt_along(c.s, c.t, c.d);
}

// The crust round a figure breaks into pieces: how far this pixel's piece stands in or out (art pixels), the thickness of
// its edge, and its number.
vec3 piece(vec2 p) {
    float id = noise(p / 61.0 + 4.0);
    return vec3(5.0 * (noise(p / 23.0) - 0.5) + 3.5 * (noise(p / 7.5) - 0.5), 4.0 + 8.0 * noise(p / 31.0), id);
}

// The nearest opening at an art pixel, with the piece's edge already broken off: how far inside, how cooled over (0
// live), and which figure in which cell (cell 4 the colon).
struct Hole { float d, cooled; int i, digit; };
Hole opening(Line l, vec2 p, vec3 rock) {
    Hole best = Hole(-60.0, 0.0, 4, 0);
    // Above and below the time there is nothing to cut.
    if (p.y < l.top - 40.0 || p.y > l.top + l.tall + 40.0) return best;
    int now = int(f.own[0].x), before = int(f.own[0].y);
    float turn = f.own[0].z;
    for (int i = 0; i < 4; i++) {
        float across = p.x - cell_left(l, i);
        if (across < -0.09 * l.wide || across > 1.09 * l.wide) continue;
        int a = (now >> (12 - 4 * i)) & 15, b = (before >> (12 - 4 * i)) & 15;
        int digit = a;
        float d = inside(l, i, a, p), cooled = 0.0;
        if (a != b && turn < 1.0) {
            // The new figure cracks open from its middle out, piece by piece; the old one skins over and closes.
            float open = smoothstep(0.0, 1.0, turn * 1.45 - 0.35 * rock.z);
            d -= 46.0 * (1.0 - open) + (turn < 0.02 ? 60.0 : 0.0);
            float old = inside(l, i, b, p);
            old -= 46.0 * smoothstep(0.35, 1.0, turn + 0.3 * (rock.z - 0.5)) + (turn > 0.98 ? 60.0 : 0.0);
            if (old > d) { d = old; digit = b; cooled = smoothstep(0.0, 0.65, turn); }
        }
        if (d > best.d) best = Hole(d, cooled, i, digit);
    }
    float dots = colon(l, p).d;
    if (dots > best.d) best = Hole(dots, 0.0, 4, 0);
    best.d += rock.x;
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

vec3 filmic(vec3 x) { return clamp((x * (2.3 * x + 0.04)) / (x * (2.2 * x + 0.62) + 0.13), 0.0, 1.0); }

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
        float dark = body * 0.55 * smoothstep(0.5, -0.8, facing);
        vec3 warm = vec3(0.55, 0.24, 0.045) * body * smoothstep(0.1, 1.0, facing);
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

    bool near_time = has_time && p.y > l.top - 60.0 && p.y < l.top + l.tall + 60.0;
    vec3 broke = near_time ? piece(p) : vec3(0.0, 9.0, 0.5);
    // The break follows the rock: a fold that stands proud carries the lip out over the melt.
    if (near_time) {
        float round_ = 0.25 * (rock_at(p + vec2(14.0, 0.0)).b + rock_at(p - vec2(14.0, 0.0)).b
            + rock_at(p + vec2(0.0, 14.0)).b + rock_at(p - vec2(0.0, 14.0)).b);
        broke.x -= clamp((map.b - round_) * 80.0, -2.5, 3.0);
    }
    Hole hole = Hole(-60.0, 0.0, 4, 0);
    if (has_time) hole = opening(l, p, broke);
    float thin = has_time ? crack_in(l, p) : -40.0;
    float e = max(hole.d, thin);
    bool cracked = thin > hole.d;
    float cooled = cracked ? 0.0 : hole.cooled;
    // Small broken pieces lying along the lip.
    if (near_time && !cracked && e > -10.0 && e < 8.0)
        e = mix(e, min(e, -2.0), smoothstep(0.73, 0.80, noise(p / 8.0 + 11.0)) * smoothstep(8.0, 4.0, e));

    // ---- the rock, as it was path-traced, and the melt's light raking it
    float base = pow(day ? map.g : map.r, 2.2);
    vec3 rock = day ? base * vec3(0.74, 0.98, 1.55) * 1.15 : base * vec3(0.80, 0.98, 1.35) * 0.95;
    vec4 four = textureLod(baked, (clamp(ap * 0.5, vec2(0.5), vec2(539.5, 799.5)) + vec2(0.0, ART_H)) / TEX, 0.0);
    float dots = textureLod(baked, (clamp(ap * 0.5, vec2(0.5), vec2(539.5, 799.5)) + vec2(540.0, ART_H)) / TEX, 0.0).r;
    float light = 0.0;
    if (has_time) {
        four = pow(four, vec4(2.2));
        light = four.x * slot_heat(0) + four.y * slot_heat(1) + four.z * slot_heat(2) + four.w * slot_heat(3)
            + pow(dots, 2.2);
    }
    float power = (0.8 + 0.4 * f.own[1].x + 0.04 * f.own[1].y) * (day ? 0.7 : 1.0);
    // Orange where it falls strongly, deeper red as it dies away.
    light *= smoothstep(0.0, 0.3, light) * 0.6 + 0.4;
    rock += light * power * vec3(1.0, 0.19 + 0.22 * light, 0.02 + 0.05 * light) * 2.1;
    // The lip itself: what faces the melt, a few finger widths from it.
    float grain = day ? map.g : map.r * 2.2;
    if (e <= 0.0 && e > -34.0)
        rock += glow(1130.0 - cooled * 260.0) * exp(e / 7.0) * grain * grain * 2.6 * power;
    vec3 lit = rock;

    // ---- the melt, seen down in the opening
    if (e > -1.2) {
        vec3 in_hole;
        // The crust's own thickness: the far side of the opening shows a broken wall.
        float thick = cracked ? 5.0 : broke.y + 4.0;
        float under_far = cracked ? 1.0 : opening(l, p - vec2(0.0, thick * 1.5), broke).d;
        float under_side = cracked ? 1.0 : opening(l, p - vec2(thick * 0.55, 0.0), broke).d;
        // How much of this pixel is wall, soft at its foot so no step shows.
        float wall = 1.0 - smoothstep(-2.0, 2.0, min(under_far, under_side));
        Cut flow = Cut(thin, p.y * 1.3, 0.0, 0.0, 0.0, 0.0);
        if (!cracked) {
            // Where two strokes meet, their skins tear into one another along a ragged seam.
            vec2 ragged = p + 8.0 * (vec2(noise(p / 26.0), noise(p / 26.0 + 8.0)) - 0.5);
            flow = hole.i == 4 ? colon(l, p) : figure(l, hole.i, hole.digit, ragged);
            flow.d = hole.d;
        }
        float t = melt(flow);
        // It lies below, in the shade of the wall just here.
        if (!cracked) t -= 60.0 * (1.0 - smoothstep(0.0, 9.0, min(under_far, under_side)));
        in_hole = filmic(glow(t - cooled * 520.0));
        float bank = 1.0 - smoothstep(1.0, 17.0, hole.d);
        if (!cracked) in_hole += vec3(0.022, 0.018, 0.020) * bank * skin_at(flow.s - f.own[0].w * 60.0, flow.t).g;
        if (wall > 0.0) {
            // Rough broken rock, grained like the crust: hot toward the melt, dark under the lip.
            float foot = clamp(e / (thick * 1.3), 0.0, 1.0);
            float grain = noise(p / vec2(5.0, 3.5)) * 0.6 + noise(p / vec2(13.0, 8.0) + 3.0) * 0.4;
            float hot = 900.0 + 250.0 * foot * foot + 180.0 * (grain - 0.5);
            vec3 face = filmic(glow(hot - cooled * 420.0)) + vec3(0.016, 0.010, 0.008) * grain * grain;
            in_hole = mix(in_hole, face, wall);
        }
        lit = mix(rock, in_hole, smoothstep(-1.2, 1.2, e));
    }

    // ---- rare sparks: now and then two or three spit up from one place, and are gone within a second
    if (has_time && f.own[1].z < 0.5 && p.y < l.top + l.tall && p.y > l.top - 330.0) {
        float turn = floor(clock / 9.0), age = clock - 9.0 * turn;
        if (age < 1.0) {
            vec2 from = vec2(l.left + l.wide * (0.3 + 2.6 * hash(vec2(turn, 9.0))), l.top + 0.08 * l.tall);
            for (int k = 0; k < 3; k++) {
                vec2 v = vec2((hash(vec2(turn, float(k))) - 0.5) * 260.0, -260.0 - 200.0 * hash(vec2(turn, float(k) + 4.0)));
                vec2 q = p - from - v * age - vec2(0.0, 0.5 * 320.0 * age * age);
                vec2 tail = (v + vec2(0.0, 320.0 * age)) * 0.045;
                float along = clamp(dot(q, -tail) / max(dot(tail, tail), 1.0), 0.0, 1.0);
                lit += glow(1500.0 - 350.0 * age) * 1.5 * smoothstep(3.0, 0.8, length(q + tail * along))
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
    out_colour = max(out_colour - (day ? 0.012 : 0.030), 0.0) / (day ? 0.988 : 0.970);
    // Dithered, but black stays black.
    float dither = (hash(screen_p) - 0.5) / 255.0;
    colour = vec4(out_colour + dither * step(vec3(0.004), out_colour), 1.0);
}
