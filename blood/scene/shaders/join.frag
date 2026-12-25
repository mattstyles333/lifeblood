#version 450
#extension GL_GOOGLE_include_directive : require
#include "flat.glsl"
// The hand-over. A front runs out from the touch; `first`, the old scene, breaks into grains of light on it, and they
// settle as `second`. Away from the front a pixel is one read of one scene, untouched: 0 is exactly the old picture and
// 1 exactly the new one. Lengths are in widths of the picture.
layout(location = 0) out vec4 colour;

const float BAND = 0.62;   // how deep the front is
const float GRAINS = 46.0; // across the width
const float LATE = 0.30;   // how unevenly the grains go

float tall, reach;
vec2 middle;

// 0 before the front comes to `p`, 1 when it has passed.
float passed(vec2 p) {
    float go = 1.0 - pow(1.0 - f.progress, 1.15);
    return (go * (reach + BAND) - distance(p, middle)) / BAND;
}
vec2 window(vec2 p) { return vec2(p.x, p.y / tall); }

void main() {
    tall = f.pixels.y / f.pixels.x;
    middle = vec2(f.from.x, f.from.y * tall);
    reach = length(max(middle, vec2(1.0, tall) - middle));
    vec2 p = gl_FragCoord.xy / f.pixels.x;
    float u = passed(p);
    ivec2 pixel = ivec2(gl_FragCoord.xy);
    if (u <= 0.0) { colour = texelFetch(first, pixel, 0); return; }
    if (u >= 1.0) { colour = texelFetch(second, pixel, 0); return; }

    vec2 off = p - middle;
    vec2 out_to = off / max(length(off), 1e-4);
    // The old scene is pushed ahead of the front like water; the new one runs in behind it and comes to rest.
    vec3 old = textureLod(first, window(p - out_to * 0.055 * u * u), 0.0).rgb;
    vec3 new = textureLod(second, window(p - out_to * 0.075 * (1.0 - u) * (1.0 - u)), 0.0).rgb;
    vec3 c = old * (1.0 - smoothstep(0.0, 0.55, u)) + new * smoothstep(0.38, 1.0, u);

    // The four grains nearest to this pixel. Each starts as a patch of the old scene, tightens to a spark, drifts, and
    // spreads out into the new one.
    vec2 cell = floor(p * GRAINS - 0.5);
    vec3 light = vec3(0.0);
    for (int i = 0; i < 4; i++) {
        vec2 id = cell + vec2(i & 1, i >> 1);
        float chance = hash(id + 3.7), other = hash(id * 1.7 + 41.3);
        vec2 home = (id + 0.5 + 0.7 * (vec2(chance, other) - 0.5)) / GRAINS;
        float t = passed(home) * (1.0 + LATE) - LATE * other;
        float lit = smoothstep(0.02, 0.30, t) * (1.0 - smoothstep(0.50, 1.0, t));
        float tight = lit;
        // A pixel looks at four grains only, so each has to be gone where it stops being one of them.
        vec2 rim = 1.0 - smoothstep(0.65, 1.0, abs(p * GRAINS - 0.5 - id));
        lit *= rim.x * rim.y;
        if (lit <= 0.0) continue;
        vec2 swing = vec2(out_to.y, -out_to.x) * (chance - 0.5);
        vec2 at = home + (out_to + swing) * (t - 0.5) * 0.55 / GRAINS;
        vec3 a = textureLod(first, window(home), 0.0).rgb, b = textureLod(second, window(home), 0.0).rgb;
        vec3 ink = mix(a, b, smoothstep(0.25, 0.75, t));
        ink = max(ink, 0.55 * max(a, b));
        float bright = max(ink.r, max(ink.g, ink.b));
        ink /= max(bright, 0.05) / (0.12 + 0.88 * sqrt(bright)); // dark places give fainter sparks of the same hue
        float size = mix(0.50, 0.10 + 0.13 * chance * chance, tight);
        float r = distance(p, at) * GRAINS / size;
        float near = distance(p, at) * GRAINS;
        light += ink * lit * (exp(-r * r) * (0.55 + 0.9 * chance * chance) + 0.10 * exp(-near * near * 5.0));
    }
    c = c + light * (1.0 - 0.5 * c);
    colour = vec4(min(c, 1.0) + (hash(gl_FragCoord.xy) - 0.5) / 255.0, 1.0);
}
