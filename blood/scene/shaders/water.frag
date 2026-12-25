#version 450
#include "common.glsl"
layout(location = 0) in vec3 at;
layout(location = 0) out vec4 colour;
// Waves turn a whole number of times in the ripple clock (rates are tenths) and in the loop (steps of tau / 256).
const float LAP = 6.28318530718 / 256.0;
vec2 wave(vec2 p, vec2 turns, float rate, float height) {
    vec2 k = vec2(turns.x, turns.y) * LAP;
    return k * height * cos(dot(k, p) + rate * f.ripple);
}
void main() {
    vec3 path = at - f.eye;
    float far = length(path);
    vec3 ray = path / far;
    vec2 p = at.xz;
    vec2 slope = wave(p, vec2(23.0, 31.0), 1.1, 0.030) + wave(p, vec2(-41.0, 57.0), 1.7, 0.016)
               + wave(p, vec2(97.0, 71.0), 2.6, 0.010) + wave(p, vec2(-151.0, 113.0), 3.4, 0.008);
    // Small waves only up close: further away they are finer than a pixel and would sparkle.
    slope += (wave(p, vec2(263.0, 211.0), 4.9, 0.0060) + wave(p, vec2(-331.0, 397.0), 6.1, 0.0045)
            + wave(p, vec2(617.0, -283.0), 7.7, 0.0028)) * exp(-far * 0.045);
    slope *= exp(-far * 0.010);
    vec3 n = normalize(vec3(-slope.x, 1.0, -slope.y));
    vec3 back = reflect(ray, n);
    back.y = abs(back.y);
    float fresnel = 0.03 + 0.97 * pow(1.0 - max(dot(n, -ray), 0.0), 5.0);
    vec3 mirrored = sky(back);
    // The banks stand in the way of low reflections to the sides.
    mirrored *= mix(0.42, 1.0, smoothstep(0.10, 0.42, back.y + 0.30 * (1.0 - smoothstep(0.0, 0.32, abs(back.x)))));
    vec3 deep = mix(f.zenith, f.low, 0.4) * 0.22;
    vec3 c = mix(deep, mirrored, fresnel);
    float glint = max(dot(back, f.toward), 0.0);
    c += f.glow * (0.55 * pow(glint, 260.0) + 0.09 * pow(glint, 28.0));
    colour = finish(mist(c, at), gl_FragCoord.xy);
}
