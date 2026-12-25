#version 450
#include "common.glsl"
layout(location = 0) in vec4 position_patch;
layout(location = 1) in vec4 normal_open;
layout(location = 0) out vec4 at_patch;
layout(location = 1) out vec4 normal_open_out;
void main() {
    vec3 at = position_patch.xyz;
    at.z += float(gl_InstanceIndex) * f.loop_length;
    at_patch = vec4(at, position_patch.w);
    normal_open_out = normal_open;
    gl_Position = f.clip * vec4(at, 1.0);
}
