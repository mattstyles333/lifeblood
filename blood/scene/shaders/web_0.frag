#version 450
#extension GL_GOOGLE_include_directive : require
#include "web.glsl"

// What is behind the web: black, or by day a misty deep grey-green morning; the far grass, out of focus.

layout(location = 0) in vec3 sky;                    // by day, from web_0.vert
layout(location = 0) out vec4 colour;

void main() {
    vec2 p = here();
    vec3 col = vec3(0.0);
    if (DAY > 0.0) col = sky * DAY;
    vec2 q = p + vec2(bend(p.y) * 0.4 + LEAN.x * 26.0, -LEAN.y * 8.0);
    if (q.y > 0.0 && q.y < LAYER_TALL - 1.0) {
        vec4 far = texture(baked, vec2(clamp(q.x, 0.5, 1079.5), float(BACK_AT) + q.y) / vec2(1080.0, TEX_TALL));
        col = mix(col, col * (1.0 - far.a * mix(1.0, 0.75, DAY)) + far.rgb, sides(q.x) * (1.0 - smoothstep(f.own[5].y, f.own[5].y + 0.05, (p.y + SHIFT) / EACH / f.screen.y)));
    }
    colour = vec4(min(col, vec3(1.0)) * SHOWN, 1.0);
}
