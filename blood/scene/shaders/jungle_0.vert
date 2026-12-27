#version 450
#extension GL_GOOGLE_include_directive : require
#include "stage.glsl"
#include "jungle_atlas.glsl"
#include "jungle_drops.glsl"

// Jungle's one triangle. What holds for the whole frame is worked out here, once: how far each leaf has turned, as
// cosine and sine, and where each drop hangs or falls.
layout(location = 0) flat out vec4 v_turns[4];       // two leaves each
layout(location = 4) flat out vec4 v_x[3];           // each drop's centre across in art pixels, four each
layout(location = 7) flat out vec4 v_drop[DROPS];    // centre down, radius, stretch down, how much shows

const float BOTTOM = 1600.0; // as in jungle_0.frag

void main() {
    v_turns[3] = vec4(0.0);
    for (int i = 0; i < LAYERS; i++) {
        float a = turned(i);
        vec2 turn = vec2(cos(a), sin(a));
        if ((i & 1) == 0) v_turns[i >> 1].xy = turn;
        else v_turns[i >> 1].zw = turn;
    }
    for (int i = 0; i < 3; i++) v_x[i] = vec4(-1e5);
    for (int k = 0; k < DROPS; k++) {
        v_drop[k] = vec4(0.0);
        float much = f.own[1].w > 0.5 ? 0.0 : wet(k);
        if (much <= 0.0) continue;
        int i = ON[k];
        vec2 turn = (i & 1) == 0 ? v_turns[i >> 1].xy : v_turns[i >> 1].zw, d = TIP[k] - PIVOT[i];
        vec2 tip = PIVOT[i] + vec2(d.x * turn.x - d.y * turn.y, d.x * turn.y + d.y * turn.x)
            + vec2(LEAN[i], 0.4 * LEAN[i]) * f.own[0].zw;
        if (i == 2 || i == 3) tip.y -= max(f.own[0].x, 0.0);
        float u = mod(TIME + PHASE[k], EVERY[k]), let_go = EVERY[k] - 1.2;
        if (u < let_go) {
            float full = smoothstep(0.25 * let_go, let_go, u);
            if (full <= 0.0) continue;
            v_x[k >> 2][k & 3] = tip.x;
            v_drop[k] = vec4(tip.y + 4.0 * full, 1.5 + 4.5 * full, 1.0 + 0.35 * full, much);
        } else {
            float fall = u - let_go;
            float y = tip.y + 6.0 + 1100.0 * fall * fall;
            much *= 1.0 - smoothstep(BOTTOM - 420.0, BOTTOM - 100.0, y);
            v_x[k >> 2][k & 3] = tip.x;
            v_drop[k] = vec4(y, 5.0 - 1.5 * min(fall, 1.0), 1.0 + min(2.2 * fall, 1.6), much);
        }
    }
    gl_Position = vec4(vec2((gl_VertexIndex << 1) & 2, gl_VertexIndex & 2) * 2.0 - 1.0, 0.0, 1.0);
}
