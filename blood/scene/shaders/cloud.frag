#version 450
// The bank of cloud alone, at half the picture's size; sky.frag lays it into the sky. Drawn anew every frame, so it is
// never behind the view, the light or the weather. Out: the colour times how solid, as sqrt(x / 2) so that the dark of
// night keeps its steps in 8 bits, and how solid.
#include "common.glsl"
layout(location = 0) in vec3 ray;
layout(location = 0) out mediump vec4 colour;
const float FREE = 65536.0; // noise that need not repeat

// The height of the bank's top at `x`. Higher than 0.1 over it there is no cloud, whatever the noise says.
float bank_top(float x) {
    float way = TAU * f.eye.z / LOOP;
    return 0.075 + (0.66 + 0.16 * sin(way + 1.0)) * max(x + 0.10 + 0.05 * cos(way), 0.0) - 1.8 * max(-0.05 - x, 0.0);
}

// How thick the bank of cloud is at `p`, in slopes from straight ahead. It stands to the right and leaves the upper left
// clear for the clock.
float bank(vec2 p, float detail) {
    // It changes shape on the way along the valley.
    float way = TAU * f.eye.z / LOOP;
    vec2 q = p + drift(0.010) + 0.45 * vec2(cos(way), sin(way));
    float puff = noise(q * vec2(9.0, 13.0) + 3.1, FREE) * 0.42 + noise(q * vec2(21.0, 29.0) + 11.7, FREE) * 0.30 + detail;
    // From low on the left it climbs to the right.
    float body = (bank_top(p.x) - p.y) * 5.0;
    float base = smoothstep(0.028, 0.060, p.y + 0.02 * (puff - 0.5));
    if (body > 0.0) body = 0.70 * (1.0 - exp(-body * 1.43));
    return (body + 0.95 * (puff - 0.5) - 0.02) * base - (1.0 - base) * 0.4;
}

void main() {
    colour = vec4(0.0);
    vec3 r = normalize(ray);
    vec2 p = -r.xy / r.z * vec2(1.0, -1.0); // right and up
    if (r.y <= 0.0 || p.x <= -0.16 || p.y >= 0.60 || p.y >= bank_top(p.x) + 0.1) return;
    float detail = noise(p * 52.0 + drift(0.3) + 1.3, FREE) * 0.18 + noise(p * 118.0 + drift(-0.5), FREE) * 0.10;
    float here = bank(p, detail);
    if (here <= 0.0) return;
    float d = dot(r, f.toward);
    // Lit where there is less cloud on the way to the light.
    vec2 to_light = normalize(vec2(-f.toward.x, f.toward.y) / f.toward.z + vec2(0.0, 0.12) - p + vec2(1e-4));
    float there = bank(p + to_light * 0.035, detail * 0.6);
    float face = clamp((here - there) * 2.6 + 0.10, 0.0, 1.0);
    float edge = exp(-here * 11.0);
    mediump vec3 shade = shade_air() * mix(0.80, 0.42, smoothstep(0.05, 0.55, here)) + f.glow * 0.008;
    mediump vec3 bright = f.horizon * 0.42 + f.glow * 0.24;
    mediump vec3 cloud = mix(shade, bright, face * face * mix(0.22, 0.85, smoothstep(0.05, 0.5, f.toward.y)) + edge * 0.55);
    cloud += f.glow * edge * 0.55 * pow(max(d, 0.0), 40.0);
    mediump float solid = smoothstep(0.0, 0.10, here);
    colour = vec4(sqrt(max(cloud * solid * 0.5, 0.0)), solid);
}
