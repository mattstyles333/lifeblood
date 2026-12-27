#version 450
#extension GL_GOOGLE_include_directive : require
#include "filings.glsl"

layout(location = 0) in vec3 along;
layout(location = 1) flat in float show;
layout(location = 0) out vec4 colour;

void main() {
    // a jagged little rod
    float wide = (1.0 - along.y * along.y) * (0.65 + 0.7 * noise2(gl_FragCoord.xy / 2.0));
    float a = (1.0 - smoothstep(wide - 0.45, wide + 0.05, abs(along.x))) * show;
    if (a <= 0.01) discard;
    float l = 0.025 + 0.10 * max(-along.x, 0.0) + 0.6 * along.z;
    vec3 c = iron(l);
    if (day_share() > 0.0) c = mix(c, iron_day(l), day_share());
    colour = sRGB(c * f.own[5].w, a, gl_FragCoord.xy);
}
