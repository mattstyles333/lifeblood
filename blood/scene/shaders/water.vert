#version 450
#include "common.glsl"
layout(location = 0) out vec3 at;
void main() {
    vec2 corner = vec2(gl_VertexIndex & 1, gl_VertexIndex >> 1);
    at = vec3((corner.x * 2.0 - 1.0) * 60.0, 0.0, f.eye.z + corner.y * f.loop_length);
    gl_Position = f.clip * vec4(at, 1.0);
}
