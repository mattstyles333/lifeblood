#version 450
#extension GL_GOOGLE_include_directive : require
#include "strand_shape.glsl"
// Fine rain lying on the page beside it: small still drops, a few of them new now and then.
layout(location = 0) out vec3 at; // across the drop -1..1, how much of it there is

float dice(float n) { return fract(sin(n * 12.9898 + 4.1414) * 43758.547); }

void main() {
    vec2 corner = vec2[](vec2(-1, -1), vec2(1, -1), vec2(-1, 1), vec2(-1, 1), vec2(1, -1), vec2(1, 1))[gl_VertexIndex];
    float i = float(gl_InstanceIndex);
    float age = TIME * (0.05 + 0.03 * dice(i)) + dice(i + 7.0);
    float born = floor(age);
    float u = 0.3 + 7.4 * dice(i * 3.1 + born * 1.7);
    int k = int(u);
    vec3 a, b, c;
    strand_piece(k, a, b, c);
    float t = u - float(k), v = 1.0 - t;
    vec3 p = v * v * a + 2.0 * v * t * b + t * t * c;
    vec2 d = v * (b.xy - a.xy) + t * (c.xy - b.xy);
    vec2 side = normalize(vec2(d.y, -d.x));
    float way = dice(i * 5.3 + born) > 0.5 ? 1.0 : -1.0;
    vec2 q = p.xy + side * way * (p.z * 1.15 + 0.008 + 0.075 * pow(dice(i * 9.7 + born), 2.0));
    float size = 0.0022 + 0.0075 * pow(dice(i * 2.3 + born), 3.0);
    // Never on the words.
    for (int m = 0; m < MARKS; m++) {
        vec4 b = f.boxes[m] * vec4(1.0, HIGH, 1.0, HIGH);
        if (q.x > b.x - 0.02 && q.x < b.x + b.z + 0.02 && q.y > b.y - 0.02 && q.y < b.y + b.w + 0.02) size = 0.0;
    }
    float here = int(f.who.z) == PET_RAIN ? smoothstep(0.0, 0.04, fract(age)) * smoothstep(1.0, 0.8, fract(age)) : 0.0;
    at = vec3(corner * 1.6, here);
    gl_Position = vec4(ndc_at(q + corner * size * 1.6).xy, 0.9, 1.0);
}
