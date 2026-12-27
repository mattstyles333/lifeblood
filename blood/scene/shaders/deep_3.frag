#version 450
#extension GL_GOOGLE_include_directive : require
#include "deep.glsl"

layout(location = 0) in vec4 v_at;
layout(location = 0) out vec4 colour;

void main() {
    if (v_at.w > 0.1 && v_at.w < 0.5) {
        float d = length(v_at.xy);
        colour = vec4(vec3(0.62, 0.74, 0.80) * v_at.z * (1.0 - smoothstep(0.55, 1.0, d)) * (0.75 + 0.5 * d * d) * f.own[15].x, 0.0);
        return;
    }
    if (v_at.w < 0.5) {
        float d = length(v_at.xy);
        colour = vec4(vec3(0.62, 0.74, 0.80) * v_at.z * (1.0 - smoothstep(0.35, 1.0, d)) * f.own[15].x, 0.0);
        return;
    }
    float day = f.own[3].y, t = f.own[2].x;
    vec2 at = gl_FragCoord.xy / f.screen.xy;
    // The same place by day: a blue column, brightest at the top, black before the words.
    vec3 col = vec3(0.0);
    if (day > 0.0) {
        float shaft = 0.0;
        if (at.y < 0.52) { // no shaft reaches further
            float x = at.x * aspect() + at.y * 0.16;
            float a = grain(vec2(x * 0.55 + t * 0.0060, 0.21 + at.y * 0.05)).r;
            float b = grain(vec2(x * 1.35 - t * 0.0085, 0.67 - at.y * 0.04)).g;
            shaft = smoothstep(0.42, 0.95, a * 0.6 + b * 0.55) * (1.0 - smoothstep(0.0, 0.52, at.y));
        }
        float water = pow(1.0 - smoothstep(-0.05, 0.66, at.y), 1.7);
        col = day * (vec3(0.008, 0.130, 0.255) * water + vec3(0.075, 0.190, 0.245) * shaft * water);
    }
    // By night one faint cool beam falls from above the top right corner, in soft rays, and is black before the time.
    float low = f.clock.z > 0.0 ? max(min(f.clock.y - 0.015, 0.44), 0.001) : 0.44;
    if (day < 1.0 && at.y < low) {
        vec2 from = vec2((at.x - 1.02) * aspect(), at.y + 0.07);
        float away = length(from), lean = atan(-from.x, from.y);
        float rays = grain(vec2(lean * 0.62 + t * 0.0022, 0.37)).r * 0.65 + grain(vec2(lean * 1.45 - t * 0.0031, 0.81)).g * 0.55;
        float beam = exp(-(lean - 0.50) * (lean - 0.50) * 9.0) * (0.45 + 0.9 * smoothstep(0.38, 0.86, rays)) * exp(-away * 4.6);
        col += (1.0 - day) * vec3(0.230, 0.320, 0.380) * beam * (1.0 - smoothstep(low * 0.35, low, at.y));
    }
    col += (hash(gl_FragCoord.x * 0.37 + gl_FragCoord.y * 1.91) - 0.5) / 255.0 * step(0.002, col.b);
    colour = vec4(max(col, 0.0) * f.own[15].x, 0.0);
}
