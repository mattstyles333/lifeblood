#version 450
#extension GL_GOOGLE_include_directive : require
#include "stage.glsl"

// The placeholder: black, the time in ivory, a bead for each mark.
layout(location = 0) out vec4 colour;

void main() {
    float ink = max(time_line(gl_FragCoord.xy), mark_dot(gl_FragCoord.xy).x);
    colour = vec4(vec3(0.90, 0.88, 0.84) * ink, 1.0);
}
