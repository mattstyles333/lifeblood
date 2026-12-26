#version 450
#extension GL_GOOGLE_include_directive : require
#include "deep.glsl"

layout(location = 0) in vec4 v_at;
layout(location = 0) out vec4 colour;

void main() {
    if (v_at.w < 0.5) {
        float d = length(v_at.xy);
        colour = vec4(vec3(0.62, 0.74, 0.80) * v_at.z * (1.0 - smoothstep(0.35, 1.0, d)), 0.0);
        return;
    }
    float day = f.own[3].y, t = f.own[2].x;
    vec2 at = gl_FragCoord.xy / f.screen.xy;
    // Shafts fan down from the surface, up and to the right, and slowly shift.
    vec2 from = (at - vec2(0.98, -0.20)) * vec2(aspect(), 1.0);
    float angle = atan(from.x, from.y), far = length(from);
    float ray = grain(vec2(angle * 0.55 + t * 0.0021, 0.13)).g * 0.65 + grain(vec2(angle * 1.6 - t * 0.0047, 0.53)).g * 0.55;
    ray = smoothstep(0.52, 0.86, ray);
    float shaft = ray * exp(-far * 3.1) * smoothstep(0.50, 0.16, at.y) * 1.15;
    float water = pow(max(1.0 - at.y * 1.75, 0.0), 2.2);
    vec3 col = day * (vec3(0.45, 0.66, 0.74) * shaft + vec3(0.004, 0.030, 0.062) * water);
    col += (hash(gl_FragCoord.x * 0.37 + gl_FragCoord.y * 1.91) - 0.5) / 255.0 * step(0.002, col.b);
    colour = vec4(max(col, 0.0), 0.0);
}
