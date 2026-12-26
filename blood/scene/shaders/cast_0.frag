#version 450
#extension GL_GOOGLE_include_directive : require
#include "stage.glsl"
layout(location = 0) out vec4 colour;

const vec3 GROUND = vec3(0.043, 0.039, 0.039), INK = vec3(0.957, 0.937, 0.910), RED = vec3(0.882, 0.071, 0.169);

// The placeholder: the dark, the window light of the earlier pass, the time, the marks.
void main() {
    vec2 p = gl_FragCoord.xy;
    vec3 c = GROUND + texture(earlier, p / f.screen.xy).rgb;
    c = mix(c, INK, time_line(p) * f.views.x);
    vec2 mark = mark_dot(p);
    c = mix(c, mark.y == 1.0 ? RED : INK, mark.x);
    colour = vec4(c, 1.0);
}
