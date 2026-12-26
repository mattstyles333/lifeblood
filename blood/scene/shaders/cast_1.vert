#version 450
#extension GL_GOOGLE_include_directive : require
#include "stage.glsl"
layout(location = 0) in vec4 place;
layout(location = 1) in vec4 face;
layout(location = 0) out vec3 normal;

void main() {
    float aspect = f.screen.x / f.screen.y;
    float a = f.own[0].x;
    mat3 turn = mat3(cos(a), 0.0, -sin(a), 0.0, 1.0, 0.0, sin(a), 0.0, cos(a));
    vec3 at = turn * place.xyz;
    at += vec3(aspect * 0.3 + f.views.y * 0.2, 0.5 - f.pet.x, 0.0);
    normal = turn * face.xyz;
    gl_Position = f.clip * vec4(at, 1.0);
}
