#version 450
#extension GL_GOOGLE_include_directive : require
#include "web.glsl"

layout(location = 0) in vec2 across;
layout(location = 1) flat in vec4 look;
layout(location = 2) flat in vec2 run;
layout(location = 0) out vec4 colour;

void main() {
    // a hair far finer than a pixel: its light is spread over the pixel it crosses
    float wide = max(look.x, 0.55 * EACH);
    float cover = clamp((wide - abs(across.x)) / EACH + 0.5, 0.0, 1.0) * min(look.x / wide * 1.15, 1.0);
    // out of focus: the same light over a wider line
    if (look.z > 0.0) {
        float spread = wide + 3.0 * look.z;
        cover = exp(-pow(across.x / spread * 1.6, 2.0)) * min(look.x * 1.6 / spread, 1.0);
    }
    vec3 silk = mix(SUN, vec3(0.86, 0.90, 0.86), DAY * 0.7);
    vec3 col = silk * cover * look.y * mix(0.62, 0.8, DAY);
    float alpha = cover * look.y * DAY * 0.3;
    // A low window's long threads end at the words, piece by piece.
    float at = gl_FragCoord.y / f.screen.y;
    if (LOW) {
        float above = 1.0 - smoothstep(WORDS - 0.02, WORDS + 0.004, at);
        col *= above;
        alpha *= above;
    }
    if (run.x < 15.5 && AGENTS > 0.0) {
        vec2 lit = carried(run.x, run.y + across.y, across.x);
        // an agent's light stays out of the status strip and ends above the words
        float kept = quiet(here().y) * (1.0 - smoothstep(WORDS - 0.04, WORDS, at));
        col += (vec3(1.0, 0.72, 0.34) * lit.x * (cover * 2.6 + 0.55 * exp(-across.x * across.x / 18.0))
            + vec3(1.0, 0.86, 0.6) * lit.y) * kept;
    }
    colour = vec4(min(col, vec3(1.0)) * SHOWN, alpha * SHOWN);
}
