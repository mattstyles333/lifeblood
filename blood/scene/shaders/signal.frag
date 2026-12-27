#version 450
#extension GL_GOOGLE_include_directive : require
#include "signal.glsl"
layout(location = 0) flat in vec3 colour;
layout(location = 1) flat in vec3 shape;
layout(location = 0) out vec4 light;
void main() {
    float out_to = length(gl_PointCoord * 2.0 - 1.0), r = out_to / shape.x;
    // A sharp point is a bead, a blurred one a flat disc: each is worked out only where it shows.
    float glow = shape.y < 1.0 ? exp(-r * r * 1.1) : 0.0;
    if (shape.y > 0.0) glow = mix(glow, 1.0 - smoothstep(0.2, 1.4, r), shape.y);
    vec3 c = colour * glow;
    if (shape.z > 0.0) {
        float edge = max(1.0 - out_to, 0.0);
        vec3 haze = colour * f.far * edge * edge * shape.z;
        // Noise hides the steps of 8-bit colour, and leaves black alone.
        c += haze + (hash(gl_FragCoord.xy) - 0.5) / 255.0 * step(0.0005, haze.g);
    }
    light = vec4(c, 0.0);
}
