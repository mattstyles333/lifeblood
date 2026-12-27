#version 450
#extension GL_GOOGLE_include_directive : require
precision highp float;
precision highp int;
#include "strand.glsl"
#include "strand_light.glsl"
#include "strand_digits.glsl"
// The page, the time on it, and the loose drops by the rows.
layout(location = 0) in vec2 place;
layout(location = 0) out vec4 colour;

// The loose drops of resin, over `c`: a small dark bead and one sharp light. Not on Home, whose words stand alone.
vec3 drops(vec3 c) {
    if (f.views.y <= 0.0) return c;
    for (int i = 0; i < MARKS; i++) {
        vec4 d = drop_of(i);
        d.w *= f.views.y;
        if (d.w <= 0.0) continue;
        vec2 half_ = d.z * vec2(1.0, 0.87), q = (place - d.xy) / half_;
        float far_ = dot(q, q);
        if (!(far_ <= 1.2)) continue; // so that a NaN skips too
        float in_ = clamp((1.0 - sqrt(far_)) * half_.y / (PIXEL * 1.4) + 0.5, 0.0, 1.0);
        if (in_ <= 0.0) continue;
        vec3 n = vec3(q, sqrt(max(1.0 - far_, 0.0)));
        float lit = clamp(dot(n.xy, vec2(0.45, 0.65)), 0.0, 1.0);
        vec3 ball = vec3(0.012, 0.0002, 0.0006) + vec3(0.42, 0.004, 0.010) * lit * lit * (1.0 - n.z * 0.6);
        vec2 g = (q - vec2(-0.34, -0.42)) * vec2(1.0, 1.5);
        ball = mix(ball, vec3(1.0, 0.80, 0.76), 0.85 * exp(-dot(g, g) * 16.0));
        c = mix(c, encode(ball), in_ * d.w);
    }
    return c;
}

void main() {
    float grain = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715)))) - 0.5;
    vec3 page = page_at(place);
    float ink = ink_at(place, PIXEL * 0.75) * f.views.x;
    page = mix(page, vec3(251.0, 242.0, 224.0) / 255.0, ink);
    // True black stays true: no grain on it.
    colour = vec4(drops(page) + grain / 255.0 * step(0.004, page.r), 1.0);
}
