#version 450
#extension GL_GOOGLE_include_directive : require
#include "glass.glsl"
layout(location = 0) in vec2 at;
layout(location = 0) out vec4 colour;
// The light below the glass: sheets folded over themselves, sharp along the fold and fading away from it.
void main() {
    colour = vec4(0.0, 0.0, 0.0, 1.0);
    float low = min(f.tall / 2.1, 1.0); // as in glass_view
    if (at.y > -0.05 * low) return;
    vec3 c = vec3(0.0);
    for (int i = 0; i < 5; i++) {
        Sheet s = f.sheets[i];
        float x = at.x - s.at.x;
        float steep = s.slope + 2.0 * s.bend * x;
        float off = (at.y - s.at.y - x * (s.slope + s.bend * x)) / sqrt(1.0 + steep * steep);
        float along = x / s.len;
        // Sharpest in its middle, and out of focus towards both ends.
        float edge = 0.007 + 0.035 * along * along;
        float below = max(-off, 0.0);
        float line = exp(-off * off / (edge * edge));
        float fill = (1.0 - smoothstep(-edge, edge, off)) * exp(-below / s.reach) * (0.16 + 0.34 * exp(-below / (0.22 * s.reach))) * exp(-along * along * 2.5);
        float air = 0.05 * exp(-abs(off) / (1.6 * s.reach));
        float power = s.power * exp(-along * along * 1.6);
        vec3 hue = s.hue < 0.5 ? f.amber : s.hue < 1.5 ? f.teal : f.violet;
        c += power * (hue * (fill + air) + hue * line * 0.85);
    }
    c *= 1.0 - smoothstep(-0.45 * low, -0.05 * low, at.y);
    colour.rgb = shown(max(c - 0.0012, 0.0), gl_FragCoord.xy);
}
