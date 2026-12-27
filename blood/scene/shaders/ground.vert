#version 450
#include "common.glsl"
// Ground points and trees; terrain.blood builds both.
layout(location = 0) in vec4 position_open;
layout(location = 1) in vec4 normal_skyline;
layout(location = 0) out vec4 at_open;
layout(location = 1) out vec3 normal_lit;
layout(location = 2) out vec2 air_wood;
layout(location = 3) out vec3 broad;
layout(location = 4) out float course;
layout(location = 5) out float mist_broad;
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
    air_wood = vec2(noised(at.xz / 32.0 + drift(1.6), LOOP / 32.0).x, noise(at.xz / 32.0 + 7.3, LOOP / 32.0));
    course = stream(at.z);
    vec2 q = at.xz - (at.xz - f.eye.xz) * 0.12; // as the mist is looked up in ground.frag
    mist_broad = noise(q / 64.0 + drift(0.7), LOOP / 64.0) * 0.62 + noise(q / 16.0 + drift(-1.3), LOOP / 16.0) * 0.27;
    broad = noised(at.xz / 16.0 + 40.0, LOOP / 16.0);
    gl_Position = place(at);
}
