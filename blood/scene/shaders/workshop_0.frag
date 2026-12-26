#version 450
#extension GL_GOOGLE_include_directive : require
#include "stage.glsl"
layout(location = 0) out vec4 colour;

const vec3 RED = vec3(0.882, 0.071, 0.169);

// The placeholder: porcelain by day, lamp-lit by night, the time, the marks.
void main() {
    vec2 p = gl_FragCoord.xy;
    bool night = f.who.w > 0.5;
    vec3 ground = night ? vec3(0.102, 0.090, 0.082) : vec3(0.914, 0.902, 0.878);
    vec3 ink = night ? vec3(0.957, 0.937, 0.910) : vec3(0.090, 0.082, 0.078);
    vec3 c = mix(ground, ink, time_line(p) * f.views.x);
    vec2 mark = mark_dot(p);
    c = mix(c, mark.y == 1.0 ? RED : ink, mark.x);
    colour = vec4(c, 1.0);
}
