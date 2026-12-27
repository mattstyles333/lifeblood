#version 450
#extension GL_GOOGLE_include_directive : require
#include "cast.glsl"
// The one triangle over the whole picture, and the box outside which no digit or drop of the colon reaches a pixel:
// from its top left to its bottom right, window pixels.
layout(location = 0) flat out vec4 reach;

void main() {
    gl_Position = vec4(vec2((gl_VertexIndex << 1) & 2, gl_VertexIndex & 2) * 2.0 - 1.0, 0.0, 1.0);
    vec2 from = vec2(1e9), to = vec2(-1e9);
    float sh = sunk();
    // As cast_0.frag asks: INK_REACH for the standing glass, a cell and 4 texels more for the soft one.
    vec2 texels = sh > 0.25 ? CELL * 0.5 + 4.0 : vec2(57.0, 66.0);
    for (int i = 0; i < 4; i++) {
        int now, before;
        float k, here;
        glyphs(i, now, before, k, here);
        if (here <= 0.0) continue;
        vec4 at = digit_place(i);
        from = min(from, at.xy - texels * at.zw);
        to = max(to, at.xy + texels * at.zw);
    }
    if (f.clock.z > 0.0 && f.own[15].w > 0.0 && sh < 0.75)
        for (int j = 0; j < 2; j++) {
            vec4 d = drop_box(j);
            from = min(from, d.xy - d.zw * vec2(1.04, 1.12));
            to = max(to, d.xy + d.zw * vec2(1.04, 1.12));
        }
    reach = vec4(from - 1.0, to + 1.0);
}
