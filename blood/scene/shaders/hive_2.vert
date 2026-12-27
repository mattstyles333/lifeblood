#version 450
#extension GL_GOOGLE_include_directive : require
#include "hive.glsl"

// Sprites over the comb: instance 0 the hanging drop, 1 the drop that has let go, 2.. a bee for each agent at work.
layout(location = 0) out vec2 texel;
layout(location = 1) flat out vec4 frame; // the sprite's rect in the atlas
layout(location = 2) out vec2 place;      // art px
layout(location = 3) flat out float alpha;

void main() {
    vec2 corner = vec2(gl_VertexIndex & 1, gl_VertexIndex >> 1);
    alpha = 1.0;
    vec2 from, size, to, span;
    float cycle = f.own[6].y;
    // It hangs, grows heavy, lets go at 0.80 and a new one swells.
    float stretch = 1.0 + 0.34 * smoothstep(0.62, 0.80, cycle);
    float fallen = max(cycle - 0.80, 0.0) * 17.0; // seconds
    if (gl_InstanceIndex == 0) {
        from = DROP_AT;
        size = vec2(60.0, 160.0);
        to = DROP_ON;
        float swell = cycle > 0.80 ? 0.45 + 0.55 * smoothstep(0.0, 2.6, fallen) : 1.0;
        span = size * vec2(1.0, cycle > 0.80 ? swell : stretch);
    } else if (gl_InstanceIndex == 1) {
        from = DROP_AT + vec2(0.0, 86.0);
        size = vec2(60.0, 56.0);
        to = DROP_ON + vec2(0.0, 86.0 * 1.34 + 700.0 * fallen * fallen);
        span = size;
        alpha = cycle > 0.80 ? 1.0 - smoothstep(0.25, 0.55, fallen) : 0.0;
    } else {
        vec4 bee = f.own[7 + gl_InstanceIndex - 2];
        int k = int(bee.z) * 4 + int(bee.w);
        from = BEE_AT + vec2(float(k % 15), float(k / 15)) * BEE;
        size = vec2(BEE);
        to = bee.xy - 0.5 * BEE;
        span = size;
    }
    frame = vec4(from, size);
    texel = from + 0.5 + corner * (size - 1.0);
    place = to + corner * span;
    gl_Position = put(place);
}
