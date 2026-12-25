#version 450
#extension GL_GOOGLE_include_directive : require
#include "flat.glsl"
layout(location = 0) out vec4 colour;
// A quarter of the size each way. Each read sits between four pixels, so four of them take in all sixteen.
void main() {
    vec2 texel = 1.0 / vec2(textureSize(first, 0));
    vec2 at = gl_FragCoord.xy * 4.0 * texel;
    colour = 0.25 * (textureLod(first, at + texel * vec2(-1.0, -1.0), 0.0) + textureLod(first, at + texel * vec2(1.0, -1.0), 0.0)
        + textureLod(first, at + texel * vec2(-1.0, 1.0), 0.0) + textureLod(first, at + texel, 0.0));
}
