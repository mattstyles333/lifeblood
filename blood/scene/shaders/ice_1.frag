#version 450
#extension GL_GOOGLE_include_directive : require
#include "ice.glsl"

layout(location = 0) in vec2 uv;
layout(location = 1) flat in vec4 lot;
layout(location = 0) out vec4 colour;

void main() {
    vec4 s = textureLod(baked, uv, 0.0);
    if (s.a <= 0.004) discard;
    float frost = lot.x, deep = lot.y;
    vec3 sky = pick(vec3(188, 198, 208), vec3(120, 140, 176), vec3(222, 232, 240));
    vec3 milk = pick(vec3(214, 218, 220), vec3(140, 158, 190), vec3(244, 248, 250));
    vec3 sun = pick(vec3(255, 176, 100), vec3(150, 170, 210), vec3(255, 244, 228));
    // some are thick with frost, many are all but clear and show as a rim and a grey disc
    float thick = frost * frost;
    vec3 c = s.r * sky * (0.62 + 0.45 * frost) + s.b * milk * 1.1 * thick + s.g * sun * (0.15 + 1.1 * lot.z);
    float a = s.a * (0.38 + 0.55 * thick);
    // the ice between takes the light
    float keep = exp(-2.3 * max(deep - 0.04, 0.0));
    c *= keep * vec3(0.95, 1.0, 1.03);
    a *= mix(1.0, 0.55, deep);
    colour = vec4(c, a) * lot.w;
}
