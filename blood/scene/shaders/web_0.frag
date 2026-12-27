#version 450
#extension GL_GOOGLE_include_directive : require
#include "web.glsl"

// What is behind the web: black, or by day a misty deep grey-green morning; the far grass, out of focus.

layout(location = 0) out vec4 colour;

float soft(vec2 p) {
    vec2 i = floor(p), g = fract(p);
    g = g * g * (3.0 - 2.0 * g);
    float a = chance(i.x + 57.0 * i.y), b = chance(i.x + 1.0 + 57.0 * i.y);
    float c = chance(i.x + 57.0 * (i.y + 1.0)), d = chance(i.x + 1.0 + 57.0 * (i.y + 1.0));
    return mix(mix(a, b, g.x), mix(c, d, g.x), g.y);
}

void main() {
    vec2 p = here();
    vec3 col = vec3(0.0);
    if (DAY > 0.0) {
        float mist = soft(p * vec2(0.0028, 0.006) + vec2(SECONDS * 0.012, 0.0)) * 0.6 + soft(p * 0.009) * 0.4;
        vec3 sky = mix(vec3(0.165, 0.205, 0.180), vec3(0.235, 0.270, 0.232), exp(-pow((p.y - 830.0) / 260.0, 2.0)));
        sky *= 0.78 + 0.36 * mist;
        sky += vec3(0.10, 0.075, 0.030) * exp(-dot(p - vec2(1000.0, 120.0), p - vec2(1000.0, 120.0)) / 240000.0);
        sky = mix(sky, vec3(0.055, 0.080, 0.068), smoothstep(880.0, 1420.0, p.y));
        col = sky * DAY;
    }
    vec2 q = p + vec2(bend(p.y) * 0.4 + LEAN.x * 26.0, -LEAN.y * 8.0);
    if (q.y > 0.0 && q.y < LAYER_TALL - 1.0) {
        vec4 far = texture(baked, vec2(clamp(q.x, 0.5, 1079.5), float(BACK_AT) + q.y) / vec2(1080.0, TEX_TALL));
        col = mix(col, col * (1.0 - far.a * mix(1.0, 0.75, DAY)) + far.rgb, sides(q.x) * (1.0 - smoothstep(f.own[5].y, f.own[5].y + 0.05, (p.y + SHIFT) / EACH / f.screen.y)));
    }
    colour = vec4(min(col, vec3(1.0)) * SHOWN, 1.0);
}
