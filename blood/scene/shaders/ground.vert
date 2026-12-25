#version 450
#include "common.glsl"
// Ground points and trees; terrain.blood builds both.
layout(location = 0) in vec4 position_open;
layout(location = 1) in vec4 normal_skyline;
layout(location = 0) out vec4 at_open;
layout(location = 1) out vec3 normal_lit;
void main() {
    vec3 at = position_open.xyz;
    at.z += float(gl_InstanceIndex) * f.loop_length;
    at_open = vec4(at, position_open.w);
    // Hills shade each other: the light must stand higher than the skyline in its direction.
    float slope = f.toward.y / f.toward.z, side = f.toward.x / f.toward.z;
    float skyline = mix(normal_skyline.w, normal_skyline.z, clamp(side / 0.6 + 0.5, 0.0, 1.0));
    normal_lit = vec3(normal_skyline.xy, (slope - skyline) * 9.0 + 0.5);
    // The last hills sink into the mist, so a row that comes into reach has nothing to show yet.
    at.y = mix(at.y, WATER - 40.0, smoothstep(370.0, 495.0, at.z - f.eye.z));
    gl_Position = place(at);
}
