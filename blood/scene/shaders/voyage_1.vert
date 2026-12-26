#version 450
#extension GL_GOOGLE_include_directive : require
#include "voyage.glsl"

// The time: one quad over the clock's box and the shadows' room beside it.
void main() {
    vec2 c = corner() * 0.5 + 0.5;
    vec2 from = f.clock.xy * f.screen.xy, size = f.clock.zw * f.screen.xy;
    vec2 pad = vec2(f.screen.x * 0.09);
    gl_Position = to_clip(from - pad + c * (size + 2.0 * pad));
}
