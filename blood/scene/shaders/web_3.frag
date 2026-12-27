#version 450
#extension GL_GOOGLE_include_directive : require
#include "web.glsl"

// The dry grass in the web's plane, over the web.

layout(location = 0) out vec4 colour;

void main() {
    vec2 p = here();
    vec2 q = p - vec2(bend(p.y), 0.0);
    if (q.y < 0.0 || q.y >= LAYER_TALL - 1.0 || q.x < 0.0 || q.x > 1080.0) discard;
    vec4 near = texture(baked, vec2(clamp(q.x, 0.5, 1079.5), float(FRONT_AT) + q.y) / vec2(1080.0, TEX_TALL));
    if (near.a < 0.004) discard;
    vec3 col = near.rgb * (1.0 + 0.35 * DAY) + vec3(0.02, 0.028, 0.024) * DAY * near.a;
    float kept = quiet(p.y) * sides(q.x);
    colour = vec4(min(col, vec3(1.0)) * SHOWN * kept, near.a * kept);
}
