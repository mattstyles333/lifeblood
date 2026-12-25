#version 450
#include "common.glsl"
layout(location = 0) in vec3 ray;
layout(location = 0) out vec4 colour;
void main() {
    vec3 r = normalize(ray);
    vec3 c = sky(r);
    float d = dot(r, f.toward);
    float edge = mix(0.99955, 0.99925, f.sun);
    c += f.glow * smoothstep(edge, edge + 0.00016, d) * mix(2.2, 6.0, f.sun);
    c += f.glow * 0.30 * pow(max(d, 0.0), mix(900.0, 420.0, f.sun));
    if (f.stars > 0.0) {
        vec2 sheet = r.xy / (0.6 + abs(r.z)) * 190.0;
        vec2 cell = floor(sheet);
        float pick = hash(cell);
        vec2 off = fract(sheet) - 0.5 - 0.6 * (vec2(hash(cell + 7.1), hash(cell + 19.7)) - 0.5);
        float bright = smoothstep(0.965, 1.0, pick);
        c += f.stars * bright * smoothstep(0.03, 0.35, r.y) * exp(-dot(off, off) * 60.0) * vec3(0.75, 0.85, 1.0);
    }
    colour = finish(c, gl_FragCoord.xy);
}
