// Black ice, what its pipelines share. All places are art pixels, 1080 x 2340, y down.
// own[0]: how far the art is shifted down, art px per screen px, lean x, lean y. own[1]: seconds, needs you, the
// minute's change 0..1, calm. own[2]: moon 0..1, light look 0..1, the row the words start at, how much shows behind a
// page. own[3]: working agents.
#include "stage.glsl"

const vec2 ATLAS = vec2(2160.0, 2984.0);
const float ATLAS_Y = 1750.0, DATA_Y = 2328.0;
const int EACH = 1080, DEEP = 300;
const float FALL = 190.0;
const float SLOT[5] = float[](173.0, 392.0, 688.0, 907.0, 540.0); // four figures, the colon
const float ROW_Y = 960.0;   // the middle of the figures
const float HORIZON = 560.0;
const vec2 FACE = vec2(210.0, 320.0);
const float FACE_Y = 2344.0;

#define MOON f.own[2].x
#define DAY f.own[2].y

vec3 pick(vec3 dusk, vec3 moon, vec3 day) {
    return mix(mix(dusk, moon, MOON), day, DAY) / 255.0;
}


// The lake's colours, which only the moon and the light look change. The lake's own shaders work them out once, at the
// triangle's points, and hand them down flat; the others work one out where they use it.
#define P0 vec3(98, 84, 88), vec3(17, 24, 38), vec3(108, 132, 158)
#define P1 vec3(22, 32, 52), vec3(4, 7, 14), vec3(46, 72, 108)
#define P2 vec3(255, 138, 50), vec3(0), vec3(34, 30, 20)
#define P3 vec3(120, 68, 32), vec3(10, 16, 28), vec3(30, 32, 30)
#define P4 vec3(255, 220, 160), vec3(0), vec3(255, 248, 232)
#define P5 vec3(46, 58, 84), vec3(24, 34, 58), vec3(128, 150, 178)
#define P6 vec3(150, 84, 56), vec3(30, 42, 68), vec3(180, 178, 170)
#define P7 vec3(8, 12, 16), vec3(5, 8, 13), vec3(10, 19, 27)
#define P8 vec3(170, 186, 200), vec3(100, 124, 170), vec3(200, 224, 232)
#define P9 vec3(92, 106, 132), vec3(40, 54, 86), vec3(150, 168, 188)
#define P10 vec3(116, 66, 32), vec3(0), vec3(16, 14, 10)
#define P11 vec3(255, 162, 76), vec3(96, 120, 170), vec3(226, 222, 204)
#define P12 vec3(255, 176, 100), vec3(30, 44, 74), vec3(130, 138, 134)
#define P13 vec3(128, 140, 160), vec3(70, 84, 116), vec3(170, 184, 200)
#define PALETTE 14
#if defined(LAKE_FRAG)
layout(location = 0) flat in vec3 palette[PALETTE];
#define PAL(name, at) palette[at]
#else
#define PAL(name, at) pick(name)
#endif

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
    return 1.0 - smoothstep(words - mix(210.0, 180.0, DAY), words + mix(0.0, 120.0, DAY), p.y + 0.03 * (540.0 - p.x));
}


// Needs you: a red lamp far down in the ice, left of Bloody. The ice scatters it, so it has no edge: a soft middle in
// a wide faint halo, both gaussians, clouded only by broad smooth noise. `wide` spreads it (what a crack picks up).
vec3 ask_glow(vec2 px, vec2 p, float wide) {
    if (f.own[1].y <= 0.0) return vec3(0.0);
    vec2 spot = vec2((f.counts.w - 0.19) * f.screen.x, (f.pet.x - 0.008) * f.screen.y);
    vec2 d = (px - spot - f.own[0].zw * vec2(40.0, 26.0)) / (f.screen.x * vec2(0.12, 0.06) * wide);
    float r = dot(d, d);
    float glow = 0.7 * exp(-r * 1.5) + 0.3 * exp(-r * 0.35);
    float murk = 0.75 + 0.5 * noise2(p * 0.012 + f.own[0].zw);
    float throb = 0.85 + 0.15 * sin(f.own[1].x * 1.7);
    return f.own[1].y * throb * murk * glow * vec3(0.8, 0.03, 0.018);
}

const float FOCAL = 1800.0, SUN_X = 92.0, MOON_X = 330.0;

// The open sky's colour alone.
vec3 sky_tone(vec2 p) {
    float up = clamp((HORIZON - p.y) / 200.0, 0.0, 1.0);
    vec3 c = mix(PAL(P0, 0),
                 PAL(P1, 1), smoothstep(0.0, 0.85, up));
    float warm = exp(-abs(p.x - SUN_X) / 280.0) * exp(-(HORIZON - p.y) / 75.0);
    c += PAL(P2, 2) * warm * 0.9;
    float low = exp(-max(HORIZON - p.y, 0.0) / 30.0) * exp(-abs(p.x - SUN_X) / 700.0);
    return c + PAL(P3, 3) * low;
}

// The sky towards art point p (above the horizon), with the sun, and by night the moon and stars.
vec3 sky_at(vec2 p) {
    float up = clamp((HORIZON - p.y) / 200.0, 0.0, 1.0);
    vec3 c = mix(PAL(P0, 0),
                 PAL(P1, 1), smoothstep(0.0, 0.85, up));
    float warm = exp(-abs(p.x - SUN_X) / 280.0) * exp(-(HORIZON - p.y) / 75.0);
    c += PAL(P2, 2) * warm * 0.9;
    float low = exp(-max(HORIZON - p.y, 0.0) / 30.0) * exp(-abs(p.x - SUN_X) / 700.0);
    c += PAL(P3, 3) * low;
    float d = length((p - vec2(SUN_X, HORIZON - 14.0)) * vec2(1.0, 1.15));
    c += PAL(P4, 4) * (1.0 - smoothstep(8.0, 11.0, d) + 0.5 * exp(-d / 15.0));
    if (MOON > 0.0) {
        vec2 cell = floor(p / 6.0), in_cell = fract(p / 6.0) - 0.5;
        float s = hash2(cell);
        c += MOON * step(0.975, s) * (1.0 - smoothstep(0.05, 0.3, length(in_cell))) * (0.15 + 0.85 * hash2(cell + 7.0))
             * (0.85 + 0.15 * sin(f.own[1].x * 1.3 + s * 90.0));
        float m = length(p - vec2(MOON_X, 450.0));
        c += MOON * (vec3(0.86, 0.89, 0.93) * (1.0 - smoothstep(11.0, 13.0, m)) * (0.8 + 0.2 * noise2(p * 0.3))
             + vec3(0.09, 0.12, 0.18) * exp(-m / 40.0));
    }
    return c;
}

// The far shore at art point p: its colour through the air, and how much it stands there.
vec4 range_at(vec2 p) {
    if (p.x < 0.0 || p.x > 1080.0 || p.y < 0.0 || p.y > HORIZON + 3.0) return vec4(0.0);
    vec4 t = textureLod(baked, p / ATLAS, 0.0);
    if (t.a <= 0.0) return vec4(0.0); // clear sky: the air before nothing is not worked out
    vec3 c = t.r * PAL(P5, 5)
           + t.g * PAL(P6, 6);
    float haze = clamp(t.b * 1.5 + 0.08 + 0.45 * exp(-abs(p.x - SUN_X) / 300.0), 0.0, 0.82);
    vec3 air = sky_tone(vec2(max(p.x, 260.0), HORIZON - 40.0)) * 0.85 + sky_tone(vec2(p.x, HORIZON - 40.0)) * 0.15;
    return vec4(mix(c, air, haze), t.a);
}
