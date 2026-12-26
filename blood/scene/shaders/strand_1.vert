#version 450
#extension GL_GOOGLE_include_directive : require
#include "stage.glsl"
layout(location = 0) in vec4 place; // x, y, z, how far down the strand 0..1
layout(location = 1) in vec4 face;
layout(location = 0) out vec3 normal;

void main() {
    float aspect = f.screen.x / f.screen.y;
    vec3 at = place.xyz;
    at.x += aspect * 0.34 + sin(place.w * 7.0 + f.own[0].x) * 0.02 * (1.0 - f.counts.z) + f.views.y * 0.12;
    normal = face.xyz;
    gl_Position = f.clip * vec4(at, 1.0);
}
