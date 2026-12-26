#version 450
#extension GL_GOOGLE_include_directive : require
#include "strand.glsl"
#include "strand_light.glsl"
#include "strand_digits.glsl"
// The page again wherever something lies over it, shaded. Opaque, and the darkest wins the depth test, so two ribbons
// over each other (a bend, a branch) make one shadow instead of adding up.
layout(location = 0) in vec4 across;
layout(location = 1) in vec2 place;
layout(location = 0) out vec4 colour;

void main() {
    float d = abs(across.x), core = across.y;
    // Soft and wide, and a tighter darker heart where it nearly touches.
    float wide = 1.0 - smoothstep(0.0, 1.0, d);
    float near = 1.0 - smoothstep(core * 0.4, core * 1.9, d);
    float a = (0.14 * wide * wide + 0.36 * near * near) * across.z * (1.0 - smoothstep(0.70, 1.0, d));
    // The red light the lacquer throws back onto the page round its foot.
    float bounce = exp(-pow((d - core * 1.30) / (core * 0.65), 2.0)) * 0.045 * across.z * (1.0 - smoothstep(0.70, 1.0, d));
    if (a + bounce < 0.002) discard;
    vec3 c = mix(page_at(place), vec3(0.20, 0.11, 0.09), a * (1.0 - 0.15 * f.who.w));
    c = mix(c, vec3(0.90, 0.12, 0.10), bounce);
    c = mix(c, vec3(17.0, 16.0, 16.0) / 255.0, ink_at(place, PIXEL * 0.75) * f.views.x);
    gl_FragDepth = 0.999 - 0.09 * clamp(2.0 * (a + bounce), 0.0, 1.0);
    colour = vec4(c + grain_at(gl_FragCoord.xy) / 255.0, 1.0);
}
