// Window's shared sums: the street as it shows sharp, out of focus and in a drop, and what lives in it (a passing car,
// lit windows, the red lamp). Places are art pixels, 1080 across, y down (window.blood). own: see window.blood.
#include "stage.glsl"
#include "window_art.glsl"

#define SHIFT f.own[0].x
#define EACH f.own[0].y
#define TIME f.own[1].x
#define NEEDS f.own[1].y
#define CALM (f.own[1].w > 0.5)
#define DAY f.own[2].z
#define ROOMS_LIT f.own[2].w
#define SHOWN f.own[3].x

float hash(vec2 p) {
    vec3 q = fract(p.xyx * vec3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}

float noise2(vec2 p) {
    vec2 i = floor(p), k = fract(p);
    k = k * k * (3.0 - 2.0 * k);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), k.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + 1.0), k.x), k.y);
}

float lum(vec3 c) { return dot(c, vec3(0.25, 0.65, 0.10)); }

vec4 fetch(vec2 texel) { return textureLod(baked, texel / ART, 0.0); }

// stored as (l / (1 + l)) ^ (1 / 2.2)
vec3 linear(vec3 e) {
    vec3 l = pow(e, vec3(2.2));
    return l / max(1.0 - l, vec3(0.002));
}

vec3 blurred(vec4 map, vec2 art) {
    vec2 q = clamp((art - STREET_FROM) / STREET_SIZE * map.zw, vec2(0.5), map.zw - 0.5);
    return linear(fetch(vec2(map.x, STREET_Y + map.y) + q).rgb);
}

// The street's two depths, each moved by the lean as far as it is near.
vec3 sharp_street(vec2 art) {
    vec2 lean = vec2(f.own[0].z, f.own[0].w);
    vec2 a = clamp((art + lean * vec2(9.0, 5.0) - STREET_FROM) / STREET_SIZE * SHARP, vec2(0.5), SHARP - 0.5);
    vec2 b = clamp((art + lean * vec2(30.0, 14.0) - STREET_FROM) / STREET_SIZE * SHARP, vec2(0.5), SHARP - 0.5);
    vec3 far = linear(fetch(vec2(0.0, STREET_Y) + a).rgb);
    vec4 near = fetch(vec2(SHARP.x, STREET_Y) + b);
    return mix(far, linear(near.rgb), near.a);
}

// ---- the lamps that light the mist, from well behind it: two broad falls of light behind the time, and one lamp low at
// the side that can be made out. tools/window_sill.py has the same places, for the wood.

const vec3 LAMP_AT[3] = vec3[](vec3(170.0, 540.0, 1.0), vec3(930.0, 500.0, 0.62), vec3(62.0, 912.0, 0.70));
const vec3 LAMP_TINT[3] = vec3[](vec3(1.0, 0.56, 0.22), vec3(0.80, 0.70, 0.56), vec3(1.0, 0.54, 0.18));

vec3 pools(vec2 art) {
    // the street's lamps are turned down in the small hours (screen.w: the time of day, 0..1)
    float hour = f.screen.w * 24.0;
    float late = 1.0 - 0.3 * smoothstep(0.5, 2.0, hour) * (1.0 - smoothstep(5.0, 6.5, hour));
    // the mist is thicker here and thinner there: no lamp's light is round
    vec2 bent = art + (vec2(noise2(art / 170.0 + 3.0), noise2(art / 190.0 + 11.0)) - 0.5) * 120.0;
    vec2 a = (bent - LAMP_AT[0].xy) / vec2(360.0, 250.0), b = (bent - LAMP_AT[1].xy) / vec2(330.0, 270.0);
    vec2 c = (bent - LAMP_AT[2].xy) / vec2(1.0, 1.15);
    float low = dot(c, c);
    vec3 sum = LAMP_TINT[0] * 0.150 * exp(-dot(a, a)) + LAMP_TINT[1] * 0.105 * exp(-dot(b, b));
    // a soft core in a wide halo: no hard dot
    return late * (sum + LAMP_TINT[2] * (0.26 * exp(-low / 1500.0) + 0.11 * exp(-low / 16000.0) + 0.028 * exp(-low / 90000.0)));
}

// Towards the lamp that lights a point most.
vec2 lamp_way(vec2 art) {
    vec2 way = vec2(0.0);
    for (int i = 0; i < 3; i++) {
        vec2 d = LAMP_AT[i].xy - art;
        way += d * LAMP_AT[i].z / (dot(d, d) * sqrt(dot(d, d)) + 1.0) * 1e4;
    }
    return way / max(length(way), 1e-6);
}

// ---- the car: now and then one passes along the road, its lamps first

struct Car { vec2 at; float way; float on; };

Car car() {
    Car c = Car(vec2(-2000.0), 1.0, 0.0);
    if (CALM) return c;
    float turn = floor((TIME + 9.0) / 34.0);
    float u = fract((TIME + 9.0) / 34.0) * 34.0 - 2.0 - 20.0 * hash(vec2(turn, 3.0));
    float lasts = 5.0 + 2.5 * hash(vec2(turn, 7.0));
    if (u < 0.0 || u > lasts) return c;
    c.way = hash(vec2(turn, 11.0)) < 0.5 ? 1.0 : -1.0;
    float x = mix(-320.0, 1400.0, u / lasts);
    // below the figures
    c.at = vec2(c.way > 0.0 ? x : 1080.0 - x, 884.0);
    c.on = 1.0;
    return c;
}

// A light seen out of focus: a disc of radius r, soft over `soft` pixels more.
float bokeh(vec2 d, float r, float soft) {
    return (1.0 - smoothstep(r - 0.5 * soft - 1.5, r + soft, length(d))) * r * r / ((r + 0.5 * soft) * (r + 0.5 * soft));
}

// Its lamps: two white ones ahead, a low amber one behind. Nothing red: red is for an ask.
vec3 car_light(Car c, vec2 art, float soft) {
    if (c.on < 0.5) return vec3(0.0);
    vec3 sum = vec3(0.0);
    for (int i = 0; i < 3; i++) {
        vec2 at = c.at + vec2(c.way * (i == 0 ? 40.0 : i == 1 ? 92.0 : -110.0), i == 2 ? 8.0 : 0.0);
        vec3 tint = i == 2 ? vec3(0.34, 0.13, 0.015) : vec3(0.95, 0.86, 0.68);
        sum += tint * bokeh(art - at, i == 2 ? 13.0 : 19.0, soft);
    }
    return sum;
}

// ---- a small warm light far up the street for each working agent, five at most, no two in a row or a pair

const vec2 WORKING[5] = vec2[](vec2(244.0, 362.0), vec2(706.0, 196.0), vec2(468.0, 262.0), vec2(866.0, 404.0), vec2(330.0, 132.0));

vec3 working(vec2 art, float soft) {
    vec3 sum = vec3(0.0);
    if (ROOMS_LIT <= 0.0) return sum;
    vec2 p = art + vec2(f.own[0].z * 9.0, f.own[0].w * 5.0);
    for (int i = 0; i < 5; i++) {
        float lit = clamp(ROOMS_LIT - float(i), 0.0, 1.0);
        if (lit <= 0.0) continue;
        vec2 d = p - WORKING[i];
        sum += vec3(1.0, 0.56, 0.18) * lit * (0.55 * bokeh(d, 10.0, soft) + 0.035 * exp(-dot(d, d) / 700.0));
    }
    return sum;
}

// ---- the one red: a steady small lamp behind the glass, out of focus like the others, below the figures

vec2 red_at() { return vec2(590.0, 868.0); }

vec3 red_light(vec2 art, float soft) {
    if (NEEDS <= 0.0) return vec3(0.0);
    vec2 d = art - red_at();
    return vec3(1.0, 0.010, 0.006) * (1.1 * bokeh(d, 12.0, soft) + 0.022 * exp(-dot(d, d) / 700.0)) * NEEDS;
}

vec3 shown(vec3 c) {
    c = c / (1.0 + c * 0.55) * 1.25;
    c = mix(max(c - 0.0007, vec3(0.0)), c, DAY);
    c = clamp(c, 0.0, 1.0);
    return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031, c));
}
