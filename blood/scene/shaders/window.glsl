// Window's shared sums: the street as it shows sharp, out of focus and in a drop, and what lives in it (a passing car,
// lit rooms, the red lamp). Places are art pixels, 1080 across, y down (window.blood). own: see window.blood.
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
    c.at = vec2(c.way > 0.0 ? x : 1080.0 - x, 800.0);
    c.on = 1.0;
    return c;
}

// Its lamps as the street shows them, `soft` pixels out of focus: two white ones ahead, a low amber one behind, and
// their light drawn down the wet road. Nothing red: red is for an ask.
vec3 car_light(Car c, vec2 art, float soft) {
    if (c.on < 0.5) return vec3(0.0);
    vec3 sum = vec3(0.0);
    for (int i = 0; i < 3; i++) {
        vec2 at = c.at + vec2(c.way * (i == 0 ? 46.0 : i == 1 ? 84.0 : -96.0), i == 2 ? 6.0 : 0.0);
        vec3 tint = i == 2 ? vec3(0.45, 0.17, 0.02) : vec3(3.4, 3.0, 2.3);
        float r = i == 2 ? 6.0 : 9.0;
        vec2 d = art - at;
        float disc = clamp((r + soft - length(d)) / (1.0 + soft * 1.6), 0.0, 1.0) * r * r / ((r + soft) * (r + soft));
        // fading in below the lamp, so that it has no edge
        float road = smoothstep(16.0, 90.0, d.y) * exp(-pow(d.x / (9.0 + soft + 0.08 * max(d.y, 0.0)), 2.0))
            * exp(-max(d.y - 34.0, 0.0) / 110.0) * (0.3 + 0.7 * noise2(vec2(art.x / 17.0, (art.y - TIME * 4.0) / 9.0))) * 0.028;
        sum += tint * (disc + road);
    }
    return sum;
}

// ---- rooms lit across the street, one for each working agent

vec3 rooms_sharp(vec2 art) {
    vec3 sum = vec3(0.0);
    vec2 p = art + vec2(f.own[0].z * 9.0, f.own[0].w * 5.0);
    for (int i = 0; i < 8; i++) {
        float lit = clamp(ROOMS_LIT - float(i), 0.0, 1.0);
        if (lit <= 0.0) continue;
        vec4 r = ROOMS[i];
        vec2 q = (p - r.xy) / r.zw;
        if (any(lessThan(q, vec2(-0.08))) || any(greaterThan(q, vec2(1.08)))) continue;
        vec2 e = smoothstep(vec2(-0.06), vec2(0.06), q) * smoothstep(vec2(1.06), vec2(0.94), q);
        float bars = 1.0 - 0.7 * max(smoothstep(0.07, 0.03, abs(q.x - 0.5)), smoothstep(0.05, 0.02, abs(q.y - 0.34)));
        float curtain = 1.0 - 0.6 * smoothstep(0.34, 0.2, q.x + 0.05 * sin(q.y * 21.0));
        sum += vec3(0.50, 0.29, 0.10) * (0.6 + 0.6 * noise2(q * vec2(3.0, 4.0) + float(i))) * e.x * e.y * bars * curtain * lit;
    }
    return sum;
}

vec3 rooms_glow(vec2 art) {
    vec3 sum = vec3(0.0);
    for (int i = 0; i < 8; i++) {
        float lit = clamp(ROOMS_LIT - float(i), 0.0, 1.0);
        if (lit <= 0.0) continue;
        vec2 d = art - ROOMS[i].xy - 0.5 * ROOMS[i].zw;
        // a warm window reads through the mist as its own small square of light in a bloom
        vec2 box = max(abs(d) - 0.5 * ROOMS[i].zw, vec2(0.0));
        sum += (vec3(0.26, 0.14, 0.040) * exp(-dot(box, box) / 130.0) + vec3(0.075, 0.042, 0.013) * exp(-dot(d, d) / 4200.0)) * lit;
    }
    return sum;
}

// ---- the one red: a steady lamp behind the glass, near him

vec2 red_at() {
    float him = f.own[3].w < 0.0 ? 0.86 : f.own[3].w;
    return vec2(him * 1080.0 - 156.0, 962.0);
}

vec3 red_light(vec2 art, float soft) {
    if (NEEDS <= 0.0) return vec3(0.0);
    vec2 d = art - red_at();
    float r = 24.0;
    float disc = clamp((r + soft - length(d)) / (1.5 + soft * 1.6), 0.0, 1.0) * r * r / ((r + soft) * (r + soft));
    float halo = exp(-dot(d, d) / 900.0) * 0.45 + exp(-dot(d, d) / 9000.0) * 0.10;
    return vec3(1.0, 0.012, 0.006) * (disc * 1.6 + halo) * NEEDS;
}

vec3 shown(vec3 c) {
    c = c / (1.0 + c * 0.55) * 1.25;
    c = mix(max(c - 0.00035, vec3(0.0)), c, DAY);
    c = clamp(c, 0.0, 1.0);
    return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031, c));
}
