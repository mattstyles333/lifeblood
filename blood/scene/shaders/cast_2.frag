#version 450
#extension GL_GOOGLE_include_directive : require
#include "stage.glsl"
layout(location = 0) out vec4 colour;

// The earlier pass, at half size: a soft light on the floor under the pet.
void main() {
    vec2 uv = gl_FragCoord.xy / (f.screen.xy * 0.5);
    vec2 from = (uv - vec2(0.5, f.pet.x)) * vec2(1.6, 6.0);
    colour = vec4(vec3(0.11, 0.09, 0.08) * exp(-dot(from, from)), 1.0);
}
