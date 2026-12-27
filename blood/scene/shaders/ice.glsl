// Black ice, what its pipelines share. All places are art pixels, 1080 x 2340, y down.
// own[0]: how far the art is shifted down, art px per screen px, lean x, lean y. own[1]: seconds, needs you, the
// minute's change 0..1, calm. own[2]: moon 0..1, light look 0..1, the row the words start at, how much shows behind a
// page. own[3]: working agents.
#include "stage.glsl"

const vec2 ATLAS = vec2(2160.0, 2344.0);
const float ATLAS_Y = 1750.0, DATA_Y = 2328.0;
const int EACH = 1080, DEEP = 300;
const float FALL = 190.0;
const float SLOT[5] = float[](150.0, 372.0, 708.0, 930.0, 540.0); // four figures, the colon
const float ROW_Y = 1010.0;   // the middle of the figures
const float HORIZON = 560.0;

#define MOON f.own[2].x
#define DAY f.own[2].y

vec3 pick(vec3 dusk, vec3 moon, vec3 day) {
    return mix(mix(dusk, moon, MOON), day, DAY) / 255.0;
}

float hash(float n) { return fract(sin(n * 91.3458) * 47453.5453); }

float hash2(vec2 p) {
    vec3 q = fract(p.xyx * vec3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}

float noise2(vec2 p) {
    vec2 i = floor(p), k = fract(p);
    k = k * k * (3.0 - 2.0 * k);
    return mix(mix(hash2(i), hash2(i + vec2(1.0, 0.0)), k.x), mix(hash2(i + vec2(0.0, 1.0)), hash2(i + 1.0), k.x), k.y);
}

// How far the words' black has come up at art row y.
float words_fade(vec2 p) {
    float words = f.own[2].z;
    return 1.0 - smoothstep(words - mix(260.0, 190.0, DAY), words + mix(0.0, 120.0, DAY), p.y + 0.03 * (540.0 - p.x));
}

const float FOCAL = 1800.0, SUN_X = 92.0;

// The sky towards art point p (above the horizon), with the sun, and by night the moon and stars.
vec3 sky_at(vec2 p) {
    float up = clamp((HORIZON - p.y) / 560.0, 0.0, 1.0);
    vec3 c = mix(pick(vec3(96, 92, 98), vec3(20, 27, 42), vec3(176, 190, 202)),
                 pick(vec3(34, 44, 62), vec3(5, 8, 16), vec3(92, 118, 150)), smoothstep(0.0, 0.75, up));
    float warm = exp(-abs(p.x - SUN_X) / 260.0) * exp(-(HORIZON - p.y) / 120.0);
    c += pick(vec3(255, 148, 62), vec3(0), vec3(40, 34, 22)) * warm * 0.85;
    float low = exp(-max(HORIZON - p.y, 0.0) / 55.0) * exp(-abs(p.x - SUN_X) / 700.0);
    c += pick(vec3(120, 72, 36), vec3(12, 18, 30), vec3(24, 24, 22)) * low;
    float d = length((p - vec2(SUN_X, HORIZON - 26.0)) * vec2(1.0, 1.15));
    c += pick(vec3(255, 226, 170), vec3(0), vec3(255, 250, 235)) * (smoothstep(17.0, 12.0, d) + 0.55 * exp(-d / 22.0));
    if (MOON > 0.0) {
        vec2 cell = floor(p / 7.0), in_cell = fract(p / 7.0) - 0.5;
        float s = hash2(cell);
        c += MOON * step(0.975, s) * smoothstep(0.3, 0.05, length(in_cell)) * (0.15 + 0.85 * hash2(cell + 7.0))
             * (0.85 + 0.15 * sin(f.own[1].x * 1.3 + s * 90.0));
        float m = length(p - vec2(300.0, 180.0));
        c += MOON * (vec3(0.86, 0.89, 0.93) * smoothstep(23.0, 20.0, m) * (0.8 + 0.2 * noise2(p * 0.16))
             + vec3(0.10, 0.13, 0.19) * exp(-m / 70.0));
    }
    return c;
}

// Rock over the far shore at art point p: colour, and how much it stands there.
vec4 range_at(vec2 p) {
    if (p.x < 0.0 || p.x > 1080.0 || p.y < 0.0 || p.y > HORIZON + 4.0) return vec4(0.0);
    vec4 t = textureLod(baked, p / ATLAS, 0.0);
    vec3 c = t.r * pick(vec3(70, 84, 110), vec3(30, 42, 68), vec3(150, 168, 190))
           + t.g * pick(vec3(196, 118, 78), vec3(40, 52, 80), vec3(214, 208, 196));
    // the far end goes into the air
    float haze = exp(-abs(p.x - SUN_X) / 420.0) * 0.6 + 0.08;
    c = mix(c, sky_at(vec2(p.x, HORIZON - 30.0)), haze);
    return vec4(c, t.a);
}
