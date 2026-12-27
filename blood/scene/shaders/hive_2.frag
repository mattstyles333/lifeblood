#version 450
#extension GL_GOOGLE_include_directive : require
#include "hive.glsl"

layout(location = 0) in vec2 texel;
layout(location = 1) flat in vec4 frame;
layout(location = 2) in vec2 place;
layout(location = 3) flat in float alpha;
layout(location = 0) out vec4 colour;

void main() {
    vec4 c = art(texel) * alpha;
    if (c.a <= 0.004) discard;
    c.rgb = dusk(c.rgb, c.a, place);
    colour = c * shows(place);
}
