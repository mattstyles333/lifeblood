#version 450
#extension GL_GOOGLE_include_directive : require
#include "voyage.glsl"

// The pilot's seat: a cockpit path traced ahead (`../tools/seat_scene.py`), each of its lights kept by itself, added up
// here as the sun stands. `seat` (binding 2) is laid out in `../tools/seat_pack.py`. Out: premultiplied.
layout(location = 0) in vec2 art;
layout(location = 1) flat in int quad;
layout(location = 0) out vec4 colour;

const vec2 SEATS = vec2(1880.0, 3032.0);
const vec2 LAMP[4] = vec2[](vec2(492.0, 1428.0), vec2(538.0, 1428.0), vec2(584.0, 1428.0), vec2(652.0, 1428.0));

vec4 seat(vec2 p) { return textureLod(earlier, p / SEATS, 0.0); }

// What the world outside throws back in, by its kind (own[13].y).
vec3 worldlight() {
    int k = int(f.own[13].y + 0.5);
    if (k == 4) return vec3(1.00, 0.62, 0.42);
    if (k == 3) return vec3(0.62, 0.78, 1.00);
    if (k == 1) return vec3(0.78, 0.88, 1.00);
    return vec3(1.00, 0.84, 0.62);
}

// The colour of the light `at` the two layers of a picture.
vec3 lit(vec4 a, vec4 b, vec3 suns) {
    vec3 l = a.rgb * a.rgb * 2.0;
    float sun = dot(l, suns);
    float world = b.r * b.r * 2.0, lamp = b.g * b.g * 2.0;
    vec3 sum = sun * sunlight() + world * worldlight() + lamp * vec3(1.0, 0.82, 0.62);
    float warm = b.b / max(a.a, 0.004);
    vec3 tint = warm < 0.5 ? mix(vec3(1.0), vec3(0.90, 1.0, 1.05), (0.5 - warm) * 2.0)
                           : mix(vec3(1.0), vec3(1.38, 0.94, 0.56), min((warm - 0.5) * 2.0, 1.0));
    return sum * tint; // premultiplied by the layer's alpha
}

vec3 developed(vec3 lin) {
    lin = max(lin - 0.0009, 0.0);
    return pow(clamp(lin * (1.0 + lin * 0.35) / (1.0 + lin * 0.9), 0.0, 1.0), vec3(1.0 / 2.2));
}

// Figure `d` at `v` of a drum window, 0..1 both ways.
float numeral(int d, vec2 v) {
    if (d > 9 || v.y < 0.0 || v.y > 1.0) return 0.0;
    return seat(vec2(float(d) * 188.0, 2740.0) + clamp(v * vec2(188.0, 292.0), vec2(0.5), vec2(187.5, 291.5))).r;
}

const float DRUM[4] = float[](150.0, 362.0, 698.0, 910.0);

vec4 counter(vec3 suns) {
    vec2 p = clamp(art, vec2(0.5), vec2(1059.5, 399.5));
    vec4 a = seat(p + vec2(0.0, 2340.0)), b = seat(clamp(p * 0.5, vec2(0.5), vec2(529.5, 199.5)) + vec2(1140.0, 1170.0));
    vec3 lin = lit(a, b, vec3(dot(suns, vec3(1.0)), 0.0, 0.0));
    vec3 rgb = developed(lin / max(a.a, 0.004)) * a.a;
    float alpha = a.a;
    for (int i = 0; i < 4; i++) {
        vec2 q = (art - vec2(DRUM[i] - 94.0, 54.0)) / vec2(188.0, 292.0);
        if (any(lessThan(q, vec2(0.0))) || any(greaterThan(q, vec2(1.0)))) continue;
        float u = q.y * 2.0 - 1.0;
        // Round the drum: its face turns away above and below.
        float v = asin(u * 0.92) / asin(0.92) * 0.5 + 0.5;
        int shift = 12 - 4 * i;
        int now = (int(f.digits.x) >> shift) & 15, before = (int(f.digits.y) >> shift) & 15;
        float ink;
        if (now == before) {
            ink = numeral(now, vec2(q.x, v));
        } else {
            // It starts hard, runs a little past its stop and settles.
            float t = clamp(f.digits.z, 0.0, 1.0) - 1.0;
            float turned = 1.0 + 2.4 * t * t * t + 1.4 * t * t;
            float at = v + turned * 1.06;
            ink = numeral(before, vec2(q.x, at)) + numeral(now, vec2(q.x, at - 1.06));
        }
        float shade = clamp(1.0 - pow(abs(u), 2.3), 0.04, 1.0);
        float side = smoothstep(0.0, 0.09, q.x) * 0.35 + 0.65;
        vec3 drum = vec3(0.075, 0.072, 0.068) * clamp(1.0 - pow(abs(u), 2.5), 0.05, 1.0);
        vec3 ivory = vec3(0.95, 0.89, 0.76) * mix(vec3(1.0), sunlight(), 0.25) * (0.12 + 0.88 * shade);
        drum = mix(drum, ivory, ink) * side;
        // The lip's shadow along the top of the window.
        drum *= smoothstep(-0.02, 0.10, q.y);
        float hole = 1.0 - a.a;
        rgb += drum * hole;
        alpha += hole;
    }
    return vec4(rgb, alpha);
}

// An instrument lamp that is on: its lens and the little it throws on the metal round it.
vec3 lamp(vec2 at, vec3 tint, float size) {
    float d = length(art - at) / size;
    return tint * ((1.0 - smoothstep(0.45, 1.0, d)) * (1.0 - 0.45 * d * d) + 0.10 / (1.0 + 2.5 * d * d) * (1.0 - smoothstep(1.0, 5.0, d)));
}

void cockpit() {
    // The three suns as they were traced, high right to low left of the window.
    float x = clamp(SUN.x * 1.8, -1.0, 1.0);
    vec3 suns = vec3(max(x, 0.0), 1.0 - abs(x), max(-x, 0.0));
    float night = f.who.w;
    if (quad == 1) {
        colour = counter(suns);
        return;
    }
    // Above the art's top the wall is its own reflection.
    vec2 p = clamp(vec2(art.x, abs(art.y)), vec2(0.5), vec2(1139.5, 2339.5));
    vec4 a = seat(p), b = seat(clamp(p * 0.5, vec2(0.5), vec2(569.5, 1169.5)) + vec2(1140.0, 0.0));
    float front = b.a;
    if (quad == 2 && front <= 0.0) discard;
    vec3 lin = lit(a, b, suns) / max(a.a, 0.004);
    // The words stand low: the console falls away into the dark under them.
    lin *= 1.0 - 0.86 * smoothstep(1520.0, 2100.0, art.y);
    lin *= 1.0 - smoothstep(2140.0, 2330.0, art.y); // and ends in black before the art does
    // By night the flood is turned down: what the window does not reach is black, and all of it under the words.
    lin = max(lin * (1.0 - 0.45 * night) - 0.0084 * night, 0.0);
    lin *= 1.0 - night * smoothstep(1400.0, 1570.0, art.y);
    // And the wall away from the window goes out altogether.
    lin *= 1.0 - night * smoothstep(525.0, 665.0, length(art - SEAT_PANE)) * (1.0 - smoothstep(1330.0, 1420.0, art.y));
    // By day too the console is turned down where the words stand.
    lin *= 1.0 - 0.82 * (1.0 - night) * smoothstep(1450.0, 1580.0, art.y);
    // Drawn narrower than the screen, its sides end in black instead of smearing.
    if (seat_scale() * 1140.0 < f.screen.x - 8.0) lin *= smoothstep(0.0, 90.0, min(art.x, 1140.0 - art.x));
    vec3 rgb = developed(lin) * a.a;
    if (quad == 2) {
        colour = vec4(rgb, a.a) * front;
        return;
    }
    // The glass: old wipes and dust, seen where the sun catches them, and the pane's own faint sheen at its rim.
    float r = length(art - SEAT_PANE) / 500.0;
    if (r < 1.0 && a.a < 1.0) {
        vec2 q = art - SEAT_PANE;
        float wipe = land(vec2(q.x * 0.8 + q.y * 0.6, (q.y * 0.8 - q.x * 0.6) * 5.0) / 1400.0).b;
        float patchy = land(q / 900.0 + 0.3).r;
        float towards = clamp(dot(q / 500.0, vec2(SUN.x, -0.8)) * 0.6 + 0.45, 0.0, 1.0);
        float dust = step(0.93, land(q / 310.0).a) * step(0.55, patchy);
        float haze = smoothstep(0.52, 0.85, wipe) * smoothstep(0.35, 0.75, patchy) * 0.055 + dust * 0.05 + pow(r, 8.0) * 0.045;
        // Thumb marks and a wiped smear low on the sun's side: nothing until its light is across them.
        float marks = 0.0;
        const vec4 THUMB[3] = vec4[](vec4(268.0, -232.0, 34.0, 0.9), vec4(318.0, -186.0, 27.0, -0.4), vec4(-150.0, -318.0, 40.0, 0.5));
        for (int i = 0; i < 3; i++) {
            vec2 e = q - THUMB[i].xy;
            float co = cos(THUMB[i].w), si = sin(THUMB[i].w);
            e = vec2(e.x * co + e.y * si, (e.y * co - e.x * si) * 0.72) / THUMB[i].z;
            float ridge = 0.62 + 0.38 * smoothstep(0.35, 0.65, land(e * 0.11 + float(i) * 0.37).g);
            marks += (1.0 - smoothstep(0.15, 1.0, length(e) + (patchy - 0.5) * 0.5)) * ridge * 0.055;
        }
        float sweep = smoothstep(0.55, 0.95, land(vec2(length(q - vec2(-420.0, 520.0)) / 60.0, atan(q.y - 520.0, q.x + 420.0) * 0.55)).b);
        marks += sweep * smoothstep(0.45, 1.0, r) * patchy * 0.07;
        float sunward = smoothstep(0.1, 0.75, dot(normalize(q + 1e-3), normalize(vec2(0.55, -0.83))) * r);
        rgb += sunlight() * (haze * towards + marks * sunward) * (1.0 - a.a);
    }
    // Lamps: one for each agent at work, and the one red one when something is asked.
    float working = f.own[12].y;
    for (int i = 0; i < 3; i++) {
        float on = clamp(working - float(i), 0.0, 1.0) * (0.92 + 0.08 * sin(f.screen.z * (2.1 + float(i) * 0.7)));
        if (on > 0.0) rgb += lamp(LAMP[i], vec3(1.0, 0.70, 0.30), 17.0) * on;
    }
    float asked = f.mood.x * (0.86 + 0.14 * sin(f.screen.z * 2.6));
    if (asked > 0.0) rgb += lamp(LAMP[3], vec3(1.0, 0.09, 0.04), 27.0) * asked;
    colour = vec4(rgb, a.a);
}

void main() {
    cockpit();
    colour.rgb *= DIM; // black behind the apps and lists, as the ship
}
