#version 450
#extension GL_GOOGLE_include_directive : require
#include "candles.glsl"

// The tray and the candles on it: one triangle. How the flames burn this frame is worked out here, once.
layout(location = 0) flat out vec3 v_weigh[5];
layout(location = 5) flat out vec4 v_cup;
layout(location = 6) flat out vec4 v_rest;
layout(location = 7) flat out vec4 v_wave[2];
layout(location = 9) flat out vec2 v_last;

float far_wave(int i) {
    return f.own[0].w > 0.5 ? 1.0 : 0.82 + 0.36 * wander(seconds() * 2.6 + float(i) * 7.0);
}

void main() {
    float whole = 0.0;
    for (int i = 0; i < 4; i++) whole += 0.25 * (flicker(i, 0) + flicker(i, 1)) * 0.5;
    v_last = vec2(far_wave(8), (0.55 + 0.45 * whole) * 1.15);
    for (int i = 0; i < 5; i++) v_weigh[i] = vec3(flicker(i, 0), flicker(i, 1), flicker(i, 2));
    v_cup = vec4(flicker(6, 0), flicker(7, 0), flicker(8, 0), flicker(9, 0));
    v_rest = vec4(flicker(10, 0), flicker(11, 0), handover(f.own[1].w));
    for (int i = 0; i < 8; i++) v_wave[i / 4][i % 4] = far_wave(i);
    gl_Position = vec4(vec2((gl_VertexIndex << 1) & 2, gl_VertexIndex & 2) * 2.0 - 1.0, 0.0, 1.0);
}
