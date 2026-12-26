#version 450
#extension GL_GOOGLE_include_directive : require
#include "stage.glsl"
layout(location = 0) out vec4 colour;

const vec3 GROUND = vec3(0.953, 0.945, 0.925), INK = vec3(0.067, 0.063, 0.063), RED = vec3(0.824, 0.059, 0.149);

// The placeholder: paper, the time, the marks.
void main() {
    vec2 p = gl_FragCoord.xy;
    float grain = textureLod(baked, p / 256.0, 0.0).r - 0.5;
    vec3 c = GROUND + grain * 0.012;
    c = mix(c, INK, time_line(p) * f.views.x);
    vec2 mark = mark_dot(p);
    c = mix(c, mark.y == 1.0 ? RED : INK, mark.x);
    colour = vec4(c, 1.0);
}
