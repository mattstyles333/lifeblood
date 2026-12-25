#version 450
#extension GL_GOOGLE_include_directive : require
#include "flat.glsl"
layout(location = 0) out vec4 colour;
// A round blur over the smallest copy: the middle, a near ring and a far one.
void main() {
    vec2 texel = 1.0 / vec2(textureSize(first, 0));
    vec2 at = gl_FragCoord.xy * texel;
    vec4 sum = textureLod(first, at, 0.0) * 0.16;
    for (int i = 0; i < 6; i++) {
        float turn = float(i) * 1.0471976;
        sum += textureLod(first, at + texel * 1.3 * vec2(cos(turn), sin(turn)), 0.0) * 0.085;
        sum += textureLod(first, at + texel * 2.7 * vec2(cos(turn + 0.5236), sin(turn + 0.5236)), 0.0) * 0.055;
    }
    colour = sum;
}
