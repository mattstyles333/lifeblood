#version 450
#extension GL_GOOGLE_include_directive : require
#include "window.glsl"

// The pane, pixel by pixel: the fog with its droplets, the figures wiped through it, the street behind, the sill.

layout(location = 1) flat in vec4 passing;    // the car (window_0.vert)
layout(location = 0) out vec4 colour;

// Where the five wiped places stand: four figures and the colon, their cells' middles.
const float ACROSS[5] = float[](160.0, 382.0, 698.0, 920.0, 540.0);
const float MIDDLE = 618.0;

struct Wipe {
    float sd;      // inside the stroke, pixels
    float wiped;   // how clear the finger has made the glass here
    float streak;
    float tip;     // the water a moving finger pushes before it
    float cover;   // beads
    vec2 n;        // their surface's slope
    float high;
};

int figure_of(float told, int place) {
    if (place == 4) return told < 10000.0 || int(told) != 65535 ? 10 : -1;
    int n = (int(told) >> (12 - 4 * place)) & 15;
    return n > 9 ? -1 : n;
}

vec4 cell(int c, vec2 q) {
    return fetch(vec2(float(c % 8), float(c / 8)) * CELL_PX + clamp(q, vec2(0.5), CELL_PX - 0.5));
}

// One figure at q of its cell. `drawn` is how far the finger has got (1 done), `held` how much the fog has left of it.
void figure(inout Wipe w, int n, vec2 q, float drawn, float held) {
    if (n < 0 || held <= 0.0 || drawn <= 0.0) return;
    vec4 shape = cell(n, q);
    float sd = (shape.r - 0.5) * 32.0, when = shape.g;
    float there = 1.0, tip = 0.0;
    if (drawn < 1.0) {
        // the finger's end is round: the edges of the stroke lag its middle
        float reach = drawn * 1.08 - 0.05 * (1.0 - clamp(sd / 24.0, 0.0, 1.0));
        there = smoothstep(when - 0.008, when + 0.008, reach);
        tip = exp(-pow((reach - when - 0.014) / 0.014, 2.0)) * smoothstep(-4.0, 4.0, sd);
    }
    float wiped = smoothstep(-1.3, 1.3, sd) * there * held;
    if (wiped > w.wiped) { w.wiped = wiped; w.streak = shape.b; }
    if (there > 0.5 && held > 0.5) w.sd = max(w.sd, sd);
    w.tip = max(w.tip, tip);
    vec4 bead = cell(11 + n, q);
    float cover = bead.b * there * held;
    if (cover > w.cover) { w.cover = cover; w.n = bead.rg * 2.0 - 1.0; w.high = bead.a; }
}

Wipe wipes(vec2 art) {
    Wipe w = Wipe(-20.0, 0.0, 0.5, 0.0, 0.0, vec2(0.0), 0.0);
    float turned = f.own[1].z;
    if (abs(art.y - MIDDLE) > 0.5 * CELL_PX.y) return w; // above or below every figure
    for (int i = 0; i < 5; i++) {
        vec2 q = art - vec2(ACROSS[i], MIDDLE) + 0.5 * CELL_PX;
        if (any(lessThan(q, vec2(0.0))) || any(greaterThan(q, CELL_PX))) continue;
        int now = figure_of(f.own[2].x, i), before = figure_of(f.own[2].y, i);
        if (now == before || turned >= 1.0) {
            figure(w, now, q, 1.0, 1.0);
            continue;
        }
        // the fog breathes back over the old figure in patches, then the new one is written
        float breath = clamp(turned / 0.42, 0.0, 1.0) * 1.5;
        float patchy = 0.7 * noise2(art / 46.0) + 0.3 * noise2(art / 13.0);
        figure(w, before, q, 1.0, 1.0 - smoothstep(patchy - 0.1, patchy + 0.25, breath - 0.15));
        figure(w, now, q, smoothstep(0.0, 1.0, clamp((turned - 0.3) / 0.7, 0.0, 1.0)), 1.0);
    }
    return w;
}

// Rain: heavier drops standing on the outside of the pane, coming and going.
void outside_drops(vec2 art, inout vec2 n, inout float cover) {
    vec2 size = vec2(58.0, 74.0), at = floor(art / size);
    for (int j = -1; j <= 0; j++) {
        vec2 c = at + vec2(0.0, float(j));
        float life = fract(TIME * (0.03 + 0.05 * hash(c + 5.0)) + hash(c + 9.0));
        if (hash(c) > 0.7 * f.sky.x) continue;
        float r = (5.0 + 11.0 * pow(hash(c + 2.0), 2.0)) * smoothstep(0.0, 0.02, life) * (1.0 - smoothstep(0.7, 1.0, life));
        vec2 mid = (c + 0.2 + 0.6 * vec2(hash(c + 3.0), hash(c + 4.0))) * size;
        vec2 u = (art - mid) / max(r, 0.01);
        u.y /= 1.25;
        u.y -= 0.14 * (1.0 - min(u.x * u.x, 1.0));
        float d = length(u) * (1.0 + 0.08 * sin(3.0 * atan(u.y, u.x) + c.x));
        float k = clamp((1.0 - d) * r / 2.0 + 0.5, 0.0, 1.0) * 0.85;
        if (k > cover) { cover = k; n = clamp(u, -1.0, 1.0); }
    }
}

// Snow falling behind the glass, three depths, soft.
float snow(vec2 art) {
    float sum = 0.0;
    for (int i = 0; i < 3; i++) {
        float far = float(i);
        float size = 150.0 - 34.0 * far;
        vec2 p = art + vec2(sin(TIME * 0.5 + far * 2.0 + art.y / 190.0) * 24.0, -TIME * (62.0 - 14.0 * far));
        vec2 c = floor(p / size);
        vec2 mid = (c + 0.2 + 0.6 * vec2(hash(c + far), hash(c + 7.0 + far))) * size;
        float r = (9.0 - 2.4 * far) * (0.6 + 0.8 * hash(c + 3.0));
        sum += (1.0 - smoothstep(r * 0.25, r, length(p - mid))) * (0.85 - 0.22 * far) * step(hash(c + 11.0), 0.75);
    }
    return sum;
}

void main() {
    vec2 art = gl_FragCoord.xy * EACH - vec2(0.0, SHIFT);
    vec4 sill = vec4(0.0);
    if (art.y > SILL_TOP) {
        if (art.y >= SILL_TOP + SILL_H - 30.0) {
            colour = vec4(0.0, 0.0, 0.0, 1.0);
            return;
        }
        sill = fetch(vec2(clamp(art.x, 0.5, PANE.x - 0.5), SILL_Y + art.y - SILL_TOP));
    }

    Car c = Car(passing.xy, passing.z, passing.w);
    Wipe w = wipes(art);

    // the fog's own water, mirrored above the top of its map
    vec4 water = fetch(vec2(clamp(art.x, 0.5, PANE.x - 0.5), PANE_Y + clamp(abs(art.y), 0.5, PANE.y - 0.5)));
    vec2 n = water.rg * 2.0 - 1.0;
    // the finger left none of the drops in its track
    float cover = water.b * (1.0 - smoothstep(-5.0, -1.0, w.sd) * step(0.5, w.wiped));
    float misted = water.a;
    // where the finger's water lies there is none of the fog's own
    cover *= 1.0 - smoothstep(0.0, 0.3, w.cover);
    if (f.sky.x > 0.0) outside_drops(art, n, cover);

    // what light stands behind the pane here
    vec3 lamps = car_light(c, art, 14.0) * 0.55 + car_light(c, art, 110.0) * 3.0 + working(art, 16.0) + red_light(art, 22.0);
    // the street out of focus is worked out only where something shows it
    vec3 pool = pools(art);
    bool shows = DAY > 0.0 || f.sky.y > 0.0 || w.tip > 0.0 || cover > 0.004 || w.cover > 0.004;
    vec3 soft = shows ? blurred(SOFT, art) : vec3(0.0);
    float battery = f.own[3].y;
    float top = smoothstep(-60.0, 420.0, art.y);
    // by night the mist is all but black but for what the lamps give it
    vec3 night = vec3(0.0021, 0.0024, 0.0030) * top + pool;
    // by day a deep steel blue, brighter at the top
    vec3 day = mix(vec3(0.068, 0.093, 0.133), vec3(0.020, 0.032, 0.058), smoothstep(0.0, 1.02, art.y / 1060.0)) + soft * 0.045;
    vec3 fogged = mix(night, day, DAY);
    // fog is grain, never a flat grey: each speck carries the light a little differently
    float grain = noise2(art / 1.5) - 0.5, coarse = noise2(art / vec2(90.0, 130.0)) - 0.5;
    fogged *= 1.0 + grain * mix(0.95, 0.55, DAY) + coarse * 0.30;
    if (DAY < 1.0) fogged += pool * 1.3 * smoothstep(0.68, 0.95, noise2(art / 2.6 + 31.0)) * (1.0 - DAY);
    fogged += lamps * 0.8;
    // weather behind the glass
    float flakes = 0.0;
    if (f.sky.y > 0.0) {
        flakes = snow(art) * f.sky.y;
        fogged += flakes * (soft + vec3(0.05, 0.056, 0.066));
    }
    if (f.sky.w > 0.0) fogged += blurred(WIDE, art) * 0.25 * f.sky.w;
    vec3 col = fogged;
    // Most of the pane is wholly misted and unwiped: what lies behind it shows nowhere there, and is not worked out.
    if (w.wiped > 0.0 || misted < 1.0) {
        // through a stroke the glass is clear: the dark street and its lights out of focus
        vec3 sharp = sharp_street(art) + working(art, 3.0) + car_light(c, art, 6.0) + red_light(art, 2.0);
        sharp += flakes * (soft * 3.0 + vec3(0.14, 0.16, 0.19));
        vec3 through = sharp;
        through /= 1.0 + 0.8 * max(lum(through) - 0.25, 0.0);
        // the finest films the fingertip left: they show only where light passes behind them
        through *= 1.0 + (w.streak - 0.5) * mix(0.14, 0.10, DAY);
        through += lum(through) * mix(0.05, 0.03, DAY) * smoothstep(0.66, 0.92, w.streak);
        // towards a stroke's edge the bent glass gathers less light: no lamp behind it breaks a figure's shape
        through *= min(1.0, mix(mix(0.016, 1.0, DAY), 1.0, smoothstep(5.0, 22.0, w.sd)) / max(lum(through), 1e-4));
        // by day the street shows in its own soft shapes, its lightest still well under the mist beside the stroke
        if (DAY > 0.0) {
            float seen = max(lum(through), 1e-4);
            float held = 0.40 * lum(day) * mix(0.06, 1.0, pow(clamp(seen / 0.32, 0.0, 1.0), 0.7));
            through *= mix(1.0, held / seen, DAY);
        }
        // the colon's two presses are dark dots: no lamp behind them fills one
        if (abs(art.x - 540.0) < 45.0) through *= min(1.0, mix(0.0035, 0.030, DAY) / max(lum(through), 1e-4));
        col = mix(mix(sharp * 0.72, fogged, misted), through, w.wiped);
    }
    col += (lum(soft) * 0.2 + 0.006) * w.tip;

    // drops: each a little lens. A dark body, and a sharp point of the lamp on the side away from it.
    if (cover > 0.004) {
        float rr = clamp(dot(n, n), 0.0, 1.0);
        vec2 way = lamp_way(art);
        vec2 seen = art - n * vec2(120.0, 150.0);
        vec3 lamp = pool * 2.4 + soft * 0.4 + vec3(0.050, 0.056, 0.068) * mix(1.0, 0.7, DAY);
        vec3 lit = blurred(MID, seen) * 0.8 + car_light(c, seen, 12.0) + red_light(seen, 12.0) * 1.4
            + working(seen, 8.0) + pools(seen) * 0.5 + fogged * mix(0.45, 0.62, DAY);
        lit *= 1.0 - 0.75 * smoothstep(0.45, 1.0, rr);
        vec2 p = n + way * 0.46;
        float spark = exp(-dot(p, p) / 0.042);
        float crescent = smoothstep(0.35, 0.95, dot(n, -way)) * (1.0 - smoothstep(0.68, 1.0, sqrt(rr))) * smoothstep(0.25, 0.6, sqrt(rr));
        float own = 0.35 + 1.3 * pow(noise2(art / 11.0 + 3.0), 2.0);
        // a passing car sweeps over the drops
        if (c.on > 0.5) {
            vec2 d = (art - c.at) * vec2(1.0, 0.6);
            lamp += vec3(0.16, 0.14, 0.11) * exp(-dot(d, d) / 46000.0);
        }
        lamp += red_light(art - way * 30.0, 40.0) * 0.6;
        vec3 gleam = mix(lamp, vec3(0.45, 0.55, 0.68) + soft, DAY);
        // the beads a finger left are the heaviest water on the pane, and glint the most
        lit += gleam * own * (spark * mix(3.0, 1.4, DAY) + crescent * 0.9);
        col = mix(col, lit, cover);
    }

    // the water the finger pushed aside: flattened beads, each a dark little lens with the lamp in it
    if (w.cover > 0.004) {
        vec2 s = w.n;
        float m = length(s);
        vec2 way = lamp_way(art);
        // it shows the street upside down and small, and hardly anything near its steep edge
        vec2 seen = art + s * vec2(170.0, 200.0);
        vec3 lit = sharp_street(seen) * 0.55 + pools(seen) * 0.35 + car_light(c, seen, 8.0) + red_light(seen, 8.0)
            + working(seen, 6.0) + fogged * 0.04;
        lit = mix(lit, sharp_street(seen) * 0.8 + fogged * 0.25, DAY);
        lit *= 1.0 - mix(0.88, 0.60, DAY) * smoothstep(0.35, 0.92, m);
        vec3 lamp = mix(pool * 3.2 + soft * 0.5 + vec3(0.085, 0.082, 0.078), vec3(0.34, 0.43, 0.58), DAY);
        lamp += car_light(c, art, 60.0) * 0.5 + red_light(art, 40.0);
        // no two catch it alike
        float own = 0.35 + 1.5 * pow(noise2(art / 9.0 + 41.0), 2.0);
        vec2 p = s + way * 0.42;
        float spark = exp(-dot(p, p) / 0.018);
        float crescent = smoothstep(0.55, 0.95, dot(s / max(m, 1e-3), -way)) * smoothstep(0.42, 0.66, m) * (1.0 - smoothstep(0.80, 0.98, m));
        lit += lamp * own * (spark * mix(6.5, 2.6, DAY) + crescent * mix(2.2, 0.9, DAY));
        col = mix(col, lit, w.cover);
    }

    // the sill under it
    if (sill.a > 0.0) {
        // the lamps in the wet wood stay dimmer than the lamps themselves
        vec3 wood = linear(sill.rgb);
        wood /= 1.0 + 3.0 * lum(wood);
        // the lamps stand high and far to the sides: the board holds them only dimly
        wood *= mix(0.55, 0.8, DAY);
        float x = art.x / 1080.0;
        // the water standing along the back of the board is as long as the battery is full
        if (battery > 0.0) {
            float row = art.y - 1102.0 - 2.5 * noise2(vec2(art.x / 37.0, 1.0));
            float along = 1.0 - smoothstep(battery - 0.03, battery + 0.006, x * 0.98 + 0.01);
            float creep = 1.0 + f.own[3].z * 0.6 * sin(art.x / 22.0 - TIME * 2.2);
            wood += (blurred(MID, vec2(art.x, 640.0)) * 0.4 + vec3(0.075, 0.048, 0.022)) * exp(-row * row / 3.0) * along * creep
                * (0.55 + 0.45 * noise2(vec2(art.x / 9.0, 4.0)));
        }
        wood += vec3(1.0, 0.012, 0.006) * NEEDS * 0.03 * exp(-pow((art.x - red_at().x) / 16.0, 2.0))
            * smoothstep(1092.0, 1104.0, art.y) * (1.0 - smoothstep(1110.0, 1160.0, art.y));
        if (c.on > 0.5 && art.y < 1150.0)
            wood += vec3(0.05, 0.045, 0.034) * exp(-pow((art.x - c.at.x) / 90.0, 2.0)) * noise2(art / vec2(21.0, 3.0))
                * smoothstep(1090.0, 1104.0, art.y);
        // him, dim in the damp wood
        if (f.own[3].w >= 0.0) {
            float feet = f.pet.x * f.screen.y * EACH - SHIFT;
            float tall = f.pet.y * f.screen.y * EACH;
            float across = art.x - f.own[3].w * 1080.0;
            float ripple = noise2(art / vec2(14.0, 2.5));
            // the soft shadow he stands in
            vec2 under = vec2(across / (0.40 * tall), (art.y - feet) / (0.08 * tall));
            wood *= 1.0 - 0.75 * exp(-dot(under, under) * 1.4) * f.pet.w;
            // dim in the damp wood below him, his own shape: two feet, then his round body, foreshortened
            vec2 q = vec2((across + (ripple - 0.5) * 7.0) / tall, (art.y - feet) / (0.62 * tall));
            float body = 1.0 - smoothstep(0.86, 1.06, length((q - vec2(0.0, 0.56)) / vec2(0.43, 0.40)));
            float legs = 1.0 - smoothstep(0.8, 1.2, length((vec2(abs(q.x) - 0.17, q.y - 0.09)) / vec2(0.09, 0.12)));
            // the wood ends at the board's front edge: nothing of him is mirrored past it
            float board = 1.0 - smoothstep(1176.0, 1198.0, art.y);
            float like = max(body, legs) * step(0.0, q.y) * board * (0.6 + 0.6 * ripple) * (1.0 - 0.5 * q.y);
            // lit from the lamp's side only, as he is
            float side = mix(1.7, 0.45, smoothstep(-0.30, 0.25, q.x));
            wood = mix(wood, mix(vec3(0.105, 0.0095, 0.0042), vec3(0.110, 0.010, 0.007), DAY) * mix(side, 1.0, DAY),
                clamp(like * 1.25, 0.0, 1.0) * 0.9 * f.pet.w);
        }
        col = mix(col, wood, sill.a);
    }
    // below the board's front the wall takes nothing
    col *= 1.0 - smoothstep(SILL_TOP + SILL_H - 58.0, SILL_TOP + SILL_H - 30.0, art.y);
    // the top of the pane is out of reach of the lamps
    col *= mix(mix(0.25, 1.0, smoothstep(-80.0, 330.0, art.y)), 1.0, DAY);

    vec3 done = shown(col * SHOWN);
    float dither = (hash(gl_FragCoord.xy) - 0.5) / 255.0;
    colour = vec4(done + dither * step(0.001, done), 1.0);
}
