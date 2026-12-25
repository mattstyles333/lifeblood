#version 450
#extension GL_GOOGLE_include_directive : require
#include "flat.glsl"
layout(location = 0) out flat uint which;
void main() {
    vec4 box = f.panels[gl_InstanceIndex].box;
    // A pixel wider all round, for the soft edge.
    vec2 at = box.xy - 1.0 + vec2(gl_VertexIndex & 1, gl_VertexIndex >> 1) * (box.zw + 2.0);
    which = gl_InstanceIndex;
    gl_Position = vec4(at / f.pixels * 2.0 - 1.0, 0.0, 1.0);
}
