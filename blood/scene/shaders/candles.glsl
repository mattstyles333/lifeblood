// The candles' numbers that both their shaders read.
// own[0]: where art (0, 0) stands on screen (px), art px per screen px, calm. own[1]: lean x, y, seconds, seconds since
// the figures changed. own[2], own[3]: the four figures now and before (15: none). own[4]: working agents, how much of
// the ask shows, the battery 0..1, how much shows behind a page.
#include "stage.glsl"
#include "candles_art.glsl"

float hash1(float n) { return fract(sin(n * 127.1 + 311.7) * 43758.5453); }

float wander(float x) {
    float i = floor(x), k = fract(x);
    k = k * k * (3.0 - 2.0 * k);
    return mix(hash1(i), hash1(i + 1.0), k);
}

float seconds() { return f.own[0].w > 0.5 ? 3.0 : f.own[1].z; }

// Which of the colon's baked heights the battery asks for: full, a third, a stump. The tallest one baked is left out:
// at that height each pair reads as a stroke, and the two no longer as a colon.
int colon_step() {
    float b = f.own[4].z;
    return b > 0.6 ? 2 : b > 0.25 ? 1 : 0;
}

// How bright group g of place p burns: irregular, and no two in step.
float flicker(int p, int g) {
    if (f.own[0].w > 0.5) return 1.0;
    float seed = float(p * 3 + g) * 17.3, t = f.own[1].z;
    float gust = smoothstep(0.58, 0.9, wander(t * 0.37 + seed)) * (1.0 + 2.0 * f.air.y);
    return 1.0 + 0.09 * (wander(t * 2.1 + seed) - 0.5) + 0.07 * (wander(t * 5.7 + seed * 2.0) - 0.5)
        + gust * 0.22 * (wander(t * 11.0 + seed) - 0.55);
}

// How much light of the figure before and of the figure now is there, `since` seconds into a change: the old one
// goes out, and only then the new one catches.
vec2 handover(float since) {
    return vec2(1.0 - smoothstep(0.08, 0.50, since), smoothstep(0.60, 1.15, since));
}

vec3 encode(vec3 c) {
    c = max(c, 0.0);
    return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
}
