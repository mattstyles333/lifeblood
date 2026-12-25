#version 450
#include "common.glsl"
layout(location = 0) in vec4 at_patch;
layout(location = 1) in vec4 normal_open;
layout(location = 0) out vec4 colour;
void main() {
    vec3 at = at_patch.xyz;
    vec3 n = normalize(normal_open.xyz);
    float open = normal_open.w;
    float patchy = at_patch.w - 0.5;
    float flat_ground = smoothstep(0.55, 0.86, n.y + patchy * 0.3);
    vec3 rock = f.high * (0.75 + 0.6 * at_patch.w);
    vec3 base = mix(rock, f.low * (0.8 + 0.7 * at_patch.w), flat_ground * (1.0 - smoothstep(15.0, 27.0, at.y + patchy * 12.0)));
    float snow = smoothstep(21.0, 31.0, at.y + patchy * 14.0) * smoothstep(0.42, 0.72, n.y);
    base = mix(base, vec3(0.74, 0.78, 0.84), snow);
    base *= mix(0.45, 1.0, smoothstep(0.0, 0.9, at.y));

    // Light wraps a little round the slopes, as it does in haze.
    float lit = max((dot(n, f.toward) + 0.18) / 1.18, 0.0);
    vec3 fill = mix(f.horizon * 0.35, mix(f.zenith, f.horizon, 0.45), n.y * 0.5 + 0.5) * open;
    vec3 c = base * (f.glow * lit * mix(0.55, 1.0, open) + fill * 1.15);
    // A bright edge where a ridge stands against the light.
    vec3 ray = normalize(at - f.eye);
    float edge = pow(1.0 - max(dot(n, -ray), 0.0), 4.0) * max(dot(ray, f.toward), 0.0);
    c += f.glow * edge * 0.10 * open;
    colour = finish(mist(c, at), gl_FragCoord.xy);
}
