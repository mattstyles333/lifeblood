#version 450
#extension GL_GOOGLE_include_directive : require
#include "ice.glsl"

layout(location = 0) in vec2 uv;
layout(location = 1) flat in vec4 lot; // milky, depth, warmth, fade
layout(location = 0) out vec4 colour;

void main() {
    vec4 s = textureLod(baked, uv, 0.0);
    if (s.a <= 0.004) discard;
    float deep = lot.y;
    vec3 milk = pick(vec3(196, 206, 216), vec3(140, 156, 186), vec3(214, 228, 236));
    vec3 sun = pick(vec3(255, 182, 112), vec3(170, 192, 232), vec3(255, 244, 226));
    vec3 c = s.r * milk * (0.7 + 0.4 * lot.x) + s.g * sun * (0.12 + 0.75 * lot.z);
    float a = s.a * (0.45 + 0.6 * lot.x);
    float keep = exp(-2.1 * max(deep - 0.04, 0.0));
    colour = vec4(c * keep * vec3(0.95, 1.0, 1.03) * a, a * mix(1.0, 0.6, deep)) * lot.w;
}
