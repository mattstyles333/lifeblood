#version 450
#extension GL_GOOGLE_include_directive : require
#include "signal.glsl"
layout(location = 0) in vec2 corner;
layout(location = 1) in vec3 colour;
layout(location = 2) in vec4 shape;
layout(location = 0) out vec4 light;
void main() {
    float r = length(corner);
    if (r >= 1.0) discard;
    float c = r / shape.x;
    float core = mix(exp(-c * c * 1.1), 1.0 - smoothstep(0.35, 1.3, c), shape.y);
    float edge = 1.0 - r;
    // Around a head: a tight bright glow and a wide faint one. Around a bead: only the wide one.
    float halo = shape.z * edge * edge * 0.42;
    if (shape.w >= 1.0) halo = edge * edge * (0.26 + 1.0 * exp(-c * 0.45));
    vec3 hot = mix(colour, vec3(1.0, 0.90, 0.62) * max(colour.r, max(colour.g, colour.b)), shape.w);
    vec3 sum = hot * core * mix(1.0, 1.5, shape.w) + colour * mix(colour, vec3(1.0), 0.45) * halo; // redder as it fades, as glowing things are
    // Noise hides the steps of 8-bit colour in the glow, and leaves black alone.
    light = vec4(sum + (hash(gl_FragCoord.xy) - 0.5) / 255.0 * smoothstep(0.0, 0.02, colour.r * halo), 0.0);
}
