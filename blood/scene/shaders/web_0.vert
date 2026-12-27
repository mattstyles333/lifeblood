#version 450
#extension GL_GOOGLE_include_directive : require
#include "web.glsl"

// The morning behind the web is smooth: it is worked out at the corners of a mesh, 32 art px apart, not at each pixel.
// By night there is none, and one triangle does.

layout(location = 0) out vec3 sky;

const int COLS = 34, ROWS = 73; // mirrored by WEB_SKY in web.blood
const ivec2 CORNERS[6] = ivec2[](ivec2(0, 0), ivec2(1, 0), ivec2(0, 1), ivec2(0, 1), ivec2(1, 0), ivec2(1, 1));

float soft(vec2 p) {
    vec2 i = floor(p), g = fract(p);
    g = g * g * (3.0 - 2.0 * g);
    float a = chance(i.x + 57.0 * i.y), b = chance(i.x + 1.0 + 57.0 * i.y);
    float c = chance(i.x + 57.0 * (i.y + 1.0)), d = chance(i.x + 1.0 + 57.0 * (i.y + 1.0));
    return mix(mix(a, b, g.x), mix(c, d, g.x), g.y);
}

void main() {
    sky = vec3(0.0);
    if (DAY <= 0.0) {
        vec2 t = vec2((gl_VertexIndex << 1) & 2, gl_VertexIndex & 2);
        gl_Position = vec4(t * 2.0 - 1.0, 0.0, 1.0);
        return;
    }
    vec2 at = vec2(ivec2(gl_VertexIndex / 6 % COLS, gl_VertexIndex / 6 / COLS) + CORNERS[gl_VertexIndex % 6]) / vec2(COLS, ROWS);
    gl_Position = vec4(at.x * 2.0 - 1.0, 1.0 - at.y * 2.0, 0.0, 1.0); // the stages are drawn y up
    vec2 p = at * f.screen.xy * EACH - vec2(ACROSS, SHIFT);
    float mist = soft(p * vec2(0.0028, 0.006) + vec2(SECONDS * 0.012, 0.0)) * 0.6 + soft(p * 0.009) * 0.4;
    sky = mix(vec3(0.165, 0.205, 0.180), vec3(0.235, 0.270, 0.232), exp(-(p.y - 830.0) * (p.y - 830.0) / 67600.0));
    sky *= 0.78 + 0.36 * mist;
    sky += vec3(0.10, 0.075, 0.030) * exp(-dot(p - vec2(1000.0, 120.0), p - vec2(1000.0, 120.0)) / 240000.0);
    sky = mix(sky, vec3(0.055, 0.080, 0.068), smoothstep(880.0, 1420.0, p.y));
}
