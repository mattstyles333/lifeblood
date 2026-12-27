#version 450
#extension GL_GOOGLE_include_directive : require
#include "window.glsl"

// The pane, pixel by pixel: the fog with its droplets, the figures wiped through it, the street behind, the sill.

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
    vec2 n;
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
    if (cover > w.cover) { w.cover = cover; w.n = bead.rg * 2.0 - 1.0; }
}

Wipe wipes(vec2 art) {
    Wipe w = Wipe(-20.0, 0.0, 0.5, 0.0, 0.0, vec2(0.0));
    float turned = f.own[1].z;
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
        float r = (5.0 + 11.0 * pow(hash(c + 2.0), 2.0)) * smoothstep(0.0, 0.02, life) * smoothstep(1.0, 0.7, life);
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
        sum += smoothstep(r, r * 0.25, length(p - mid)) * (0.85 - 0.22 * far) * step(hash(c + 11.0), 0.75);
    }
    return sum;
}

// Frost in the pane's corners: needles that grow out of the edge, thinning inwards.
float frost(vec2 art) {
    vec2 corner = vec2(min(art.x, 1080.0 - art.x), 1084.0 - art.y);
    float reach = length(corner * vec2(1.0, 1.1));
    float top = length(vec2(corner.x, art.y + 40.0));
    reach = min(reach, top * 1.2);
    if (reach > 330.0) return 0.0;
    vec2 p = art / 7.0 + 3.0 * vec2(noise2(art / 41.0), noise2(art / 37.0 + 9.0));
    float a = 1.0 - abs(noise2(p * vec2(1.0, 0.28)) * 2.0 - 1.0);
    float b = 1.0 - abs(noise2(p.yx * vec2(1.3, 0.3) + 17.0) * 2.0 - 1.0);
    float needles = pow(max(a, b), 5.0);
    float grow = smoothstep(330.0, 40.0, reach + 110.0 * noise2(art / 60.0));
    return min(grow * 1.6, 1.0) * (0.25 + 0.75 * needles) * (0.6 + 0.4 * noise2(art / 3.0));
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

    Car c = car();
    Wipe w = wipes(art);

    // the fog's own water, mirrored above the top of its map
    vec4 water = fetch(vec2(clamp(art.x, 0.5, PANE.x - 0.5), PANE_Y + clamp(abs(art.y), 0.5, PANE.y - 0.5)));
    vec2 n = water.rg * 2.0 - 1.0;
    // the finger left none of the drops in its track
    float cover = water.b * (1.0 - smoothstep(-5.0, -1.0, w.sd) * step(0.5, w.wiped));
    float misted = water.a;
    float bead = w.cover > 0.02 ? 1.0 : 0.0;
    if (bead > 0.0) n = w.n;
    cover = max(cover, w.cover);
    if (f.sky.x > 0.0) outside_drops(art, n, cover);

    // what light stands behind the pane here
    vec3 lamps = car_light(c, art, 34.0) * 0.55 + rooms_glow(art) + red_light(art, 34.0);
    vec3 soft = blurred(SOFT, art) + lamps;
    vec3 wide = blurred(WIDE, art) + lamps * 0.35;
    float battery = f.own[3].y;
    // Droplets scatter the lamps: a bloom round each, nearly nothing far from them.
    float glow = exp(-(pow((art.x - 540.0) / 640.0, 2.0) + pow((art.y - 640.0) / 390.0, 2.0)));
    float edge = smoothstep(0.0, 150.0, art.x) * smoothstep(1080.0, 930.0, art.x) * 0.5 + 0.5;
    float top = smoothstep(-60.0, 420.0, art.y);
    vec3 night = soft * 0.62 + wide * 0.55;
    night = night * 0.68 + lum(night) * 0.32 * vec3(0.96, 0.99, 1.06);
    night += vec3(0.0118, 0.0120, 0.0126) * glow * edge * top;
    vec3 day = soft * 0.45 + wide * 0.45 + vec3(0.070, 0.098, 0.140) * (0.45 + 0.55 * top);
    vec3 fogged = mix(night, day, DAY);
    // fog is grain, never a flat grey: each speck carries the light a little differently
    float grain = noise2(art / 1.5) - 0.5, coarse = noise2(art / vec2(90.0, 130.0)) - 0.5;
    fogged *= 1.0 + grain * 0.55 + coarse * 0.35;

    vec3 sharp = sharp_street(art) + rooms_sharp(art) + car_light(c, art, 1.0) + red_light(art, 0.0);
    // weather behind the glass
    if (f.sky.y > 0.0) {
        float flakes = snow(art) * f.sky.y;
        sharp += flakes * (wide * 4.0 + vec3(0.16, 0.18, 0.21));
        fogged += flakes * (wide * 1.5 + vec3(0.11, 0.12, 0.14));
    }
    fogged += wide * 0.3 * f.sky.w;

    // through a stroke: the street, its brightest rolled off so that no stroke is half light and half dark
    vec3 through = sharp * mix(1.25, 1.9, DAY);
    through /= 1.0 + 3.5 * lum(through) * DAY;
    through /= 1.0 + 1.9 * max(lum(through) - 0.12, 0.0) * (1.0 - step(0.5, NEEDS) * step(through.g * 8.0, through.r));
    // the films the fingertip left catch the fog's light
    float film = smoothstep(0.56, 0.86, w.streak);
    through = through * (1.0 - 0.13 * film) + fogged * 0.13 * film + lum(soft) * 0.025 * max(w.streak - 0.55, 0.0);
    vec3 base = mix(sharp * 0.72, fogged, misted);
    // lit rooms and the lamp bloom in the mist itself, where they can be told apart
    base += rooms_glow(art) * misted;
    vec3 col = mix(base, through, w.wiped);
    col += red_light(art, 16.0) * (1.6 - w.wiped);
    // the passing car's lamps swim through the mist
    col += car_light(c, art, 7.0) * 0.45 * (1.0 - w.wiped);
    // the edge of a wipe stands proud of the glass: a shade over it, a thin light under it
    float rim = exp(-pow((w.sd - 1.6) / 1.8, 2.0));
    if (rim > 0.01) {
        // which way the edge faces, from the figure's own distances a few pixels below
        Wipe below = wipes(art + vec2(0.0, 3.0));
        float falls = (below.sd - w.sd) / 3.0;
        col *= 1.0 - 0.25 * rim * smoothstep(0.0, 0.9, falls);
        col += (lum(soft) * 0.55 + lum(wide) * 0.5 + 0.009) * rim * smoothstep(0.2, 1.0, -falls) * 0.9
            * step(0.5, below.wiped + w.wiped);
    }
    col += (lum(soft) * 0.35 + 0.004) * w.tip;

    if (f.sky.y > 0.0) {
        float ice = frost(art) * f.sky.y;
        col = mix(col, soft * 0.9 + wide * 0.5 + mix(vec3(0.17, 0.21, 0.28), vec3(0.55, 0.64, 0.75), DAY), ice * 0.85);
        cover *= 1.0 - ice;
    }

    // drops: each a little lens, showing the street upside down
    if (cover > 0.004) {
        float rr = clamp(dot(n, n), 0.0, 1.0);
        vec2 seen = art - n * vec2(150.0, 190.0);
        vec3 lit = blurred(MID, seen) + car_light(c, seen, 9.0) + red_light(seen, 9.0) + rooms_glow(seen) * 2.0;
        lit *= (0.9 + 0.5 * smoothstep(-0.1, 0.9, n.y)) * (1.0 - 0.85 * smoothstep(0.5, 1.0, rr));
        // the light gathers low in the drop, and the lamp leaves a point high on it
        float crescent = smoothstep(0.35, 0.75, n.y) * smoothstep(0.95, 0.7, sqrt(rr));
        float spark = exp(-(pow((n.x + 0.3) / 0.16, 2.0) + pow((n.y + 0.42) / 0.14, 2.0)));
        vec3 gleam = blurred(WIDE, art - vec2(0.0, 60.0)) + soft * 0.3 + lum(soft) * 0.3 + mix(0.0035, 0.02, DAY);
        // a passing car sweeps over the drops
        if (c.on > 0.5) {
            vec2 d = art - c.at;
            gleam += vec3(0.10, 0.09, 0.07) * exp(-dot(d * vec2(1.0, 0.6), d * vec2(1.0, 0.6)) / 52000.0);
        }
        vec3 tint = mix(vec3(1.0, 0.86, 0.66), vec3(0.85, 0.93, 1.0), DAY);
        lit += gleam * tint * (crescent * 1.5 + spark * 3.0) * (1.0 + 1.6 * bead);
        col = mix(col, lit, cover);
    }

    // the sill under it
    if (sill.a > 0.0) {
        // the lamps in the wet wood stay dimmer than the lamps themselves
        vec3 wood = linear(sill.rgb);
        wood /= 1.0 + 3.0 * lum(wood);
        float x = art.x / 1080.0;
        // the water standing along the back of the board is as long as the battery is full
        if (battery > 0.0) {
            float row = art.y - 1102.0 - 2.5 * noise2(vec2(art.x / 37.0, 1.0));
            float along = smoothstep(battery + 0.006, battery - 0.03, x * 0.98 + 0.01);
            float creep = 1.0 + f.own[3].z * 0.6 * sin(art.x / 22.0 - TIME * 2.2);
            wood += (blurred(MID, vec2(art.x, 640.0)) * 0.9 + 0.004) * exp(-row * row / 3.0) * along * creep
                * (0.55 + 0.45 * noise2(vec2(art.x / 9.0, 4.0)));
        }
        wood += vec3(1.0, 0.012, 0.006) * NEEDS * 0.05 * exp(-pow((art.x - red_at().x) / 46.0, 2.0))
            * smoothstep(1092.0, 1104.0, art.y) * smoothstep(1160.0, 1110.0, art.y);
        if (c.on > 0.5 && art.y < 1150.0)
            wood += vec3(0.05, 0.045, 0.034) * exp(-pow((art.x - c.at.x) / 90.0, 2.0)) * noise2(art / vec2(21.0, 3.0))
                * smoothstep(1090.0, 1104.0, art.y);
        // him, dim in the damp wood
        if (f.own[3].w >= 0.0) {
            float feet = f.pet.x * f.screen.y * EACH - SHIFT;
            float tall = f.pet.y * f.screen.y * EACH;
            float across = art.x - f.own[3].w * 1080.0;
            vec2 d = vec2(across / (0.36 * tall), (art.y - feet - 0.08 * tall) / (0.13 * tall));
            float ripple = 0.7 + 0.3 * noise2(art / vec2(12.0, 2.5));
            // the wood ends at the board's front edge: nothing of him is mirrored past it
            float board = smoothstep(1162.0, 1150.0, art.y);
            // the soft shadow he stands in, and dim in the damp wood below it, himself
            vec2 under = vec2(across / (0.34 * tall), (art.y - feet) / (0.07 * tall));
            wood *= 1.0 - 0.7 * exp(-dot(under, under) * 1.4) * f.pet.w;
            wood += vec3(0.040, 0.003, 0.002) * exp(-dot(d, d) * 1.6) * step(feet - 1.0, art.y) * board * ripple * f.pet.w;
        }
        col = mix(col, wood, sill.a);
    }
    // below the board's front the wall takes nothing
    col *= smoothstep(SILL_TOP + SILL_H - 30.0, SILL_TOP + SILL_H - 58.0, art.y);
    // the top of the pane is out of reach of the lamps
    col *= mix(mix(0.25, 1.0, smoothstep(-80.0, 330.0, art.y)), 1.0, DAY);

    vec3 done = shown(col * SHOWN);
    float dither = (hash(gl_FragCoord.xy) - 0.5) / 255.0;
    colour = vec4(done + dither * step(0.001, done), 1.0);
}
