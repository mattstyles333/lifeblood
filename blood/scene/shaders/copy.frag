#version 450
#extension GL_GOOGLE_include_directive : require
#include "flat.glsl"
layout(location = 0) out vec4 colour;
void main() { colour = texelFetch(first, ivec2(gl_FragCoord.xy), 0); }
