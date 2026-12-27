#version 450
#extension GL_GOOGLE_include_directive : require
#include "deep.glsl"

layout(location = 0) in vec2 v_at;
layout(location = 0) out vec4 colour;

void main() {
    // Cool from the water, darker underneath, a little warm on the side the jellyfish is.
    float up = clamp(0.5 - 0.55 * v_at.y, 0.0, 1.0);
    float warm = clamp(dot(v_at, vec2(-0.75, -0.66)) * 1.25, 0.0, 1.0);
    vec3 lit = mix(vec3(0.34, 0.50, 0.72), vec3(0.74, 0.86, 1.0), up);
    lit = mix(lit, vec3(1.0, 0.98, 0.82), warm);
    float edge = 1.0 - smoothstep(0.72, 1.0, max(abs(v_at.x), abs(v_at.y)));
    // Never over the time above him.
    if (f.clock.z > 0.0) edge *= smoothstep(0.0, 0.03, gl_FragCoord.y / f.screen.y - f.clock.y - f.clock.w);
    colour = vec4(mix(vec3(1.0), lit, edge), 1.0);
}
