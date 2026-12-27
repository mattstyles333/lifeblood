#version 450
#extension GL_GOOGLE_include_directive : require
#include "ice.glsl"

layout(location = 0) in vec2 uv;
layout(location = 1) in vec2 art;
layout(location = 2) flat in float fade;
layout(location = 0) out vec4 colour;

void main() {
    vec4 s = textureLod(baked, uv, 0.0);
    if (s.a <= 0.004) discard;
    vec3 milk = pick(vec3(204, 213, 222), vec3(146, 162, 192), vec3(220, 232, 240));
    vec3 sun = pick(vec3(255, 182, 112), vec3(170, 192, 232), vec3(255, 244, 226));
    float warm = exp(-max(art.x - 40.0, 0.0) / 380.0);
    vec3 c = s.r * milk * 1.14 + s.g * sun * (0.14 + 0.8 * warm);
    // those low down and away from the sun get less of it: dimmer, a little blue-grey
    float shade = 0.55 * smoothstep(ROW_Y - 100.0, ROW_Y + 130.0, art.y) + 0.4 * smoothstep(150.0, 950.0, art.x);
    c *= mix(vec3(1.0), vec3(0.58, 0.66, 0.80), min(shade, 0.8));
    // the ice over them is not even: faint cold clouds lie across
    c *= 0.9 + 0.2 * noise2(art * 0.022 + 3.0);
    float a = min(s.a * 1.08, 1.0) * fade;
    colour = vec4(c * a, a) * words_fade(art) * f.own[2].w;
}
