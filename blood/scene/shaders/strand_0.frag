#version 450
#extension GL_GOOGLE_include_directive : require
#include "strand.glsl"
#include "strand_light.glsl"
#include "strand_digits.glsl"
// The page, and the time on it.
layout(location = 0) in vec2 place;
layout(location = 0) out vec4 colour;

void main() {
    vec3 c = mix(page_at(place), vec3(17.0, 16.0, 16.0) / 255.0, ink_at(place, PIXEL * 0.75) * f.views.x);
    colour = vec4(c + grain_at(gl_FragCoord.xy) / 255.0, 1.0);
}
