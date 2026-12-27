#version 450
#extension GL_GOOGLE_include_directive : require
#include "signal.glsl"
layout(location = 0) in vec3 point; // x, z, seed
layout(location = 0) flat out vec3 colour;
layout(location = 1) flat out vec3 shape; // core radius as a part of the sprite, softness, haze
void main() {
    vec2 p = vec2(point.x * f.spread, point.y);
    float ring;
    vec3 at = lifted(p, ring);
    gl_Position = f.clip * vec4(at, 1.0);
    float d = gl_Position.w;

    float soft = blur(d);
    float sharp = f.pixels * 0.0185 * (0.8 + 0.4 * point.z) / d;
    // A point smaller than a pixel is drawn a pixel wide and fainter, so it never flickers.
    float least = max(sharp, 0.95);
    float core = length(vec2(least, soft));
    float light = 2.15 * mix(0.85, 1.35, smoothstep(20.0, 45.0, d)) * (sharp / least) * mix(1.0, 0.30, smoothstep(2.0, 13.0, soft));

    float height = at.y / 2.2;
    float crest = smoothstep(-0.9, 1.0, height);
    light *= 0.36 + 0.60 * crest + 0.75 * pow(crest, 4.0) * smoothstep(16.0, 34.0, d); // fine bright ridges far off
    // Broad slow patches of brighter field, so it is never even.
    light *= 0.85 + 0.35 * sin(dot(p, vec2(0.071, 0.052)) + f.swells[3].z) * sin(dot(p, vec2(-0.043, 0.083)) - f.swells[0].z);
    light *= seen(at);
    light *= exp(-max(d - 30.0, 0.0) * 0.0045) * (1.0 - smoothstep(140.0, 185.0, d));

    vec3 c = mix(f.close, f.middle, smoothstep(9.0, 24.0, d));
    c = mix(c, f.far, smoothstep(30.0, 75.0, d));
    c = c * light * (1.0 + 2.6 * ring) + f.middle * ring * 1.6 * light;

    // Light from the trails and the heads.
    for (uint i = 0u; i < f.pulse_count; i++) {
        Pulse q = f.pulses[i];
        vec2 off = p - q.from;
        float s = dot(off, q.way);
        float side = dot(off, vec2(-q.way.y, q.way.x)) - sway(q, s);
        float behind = q.head - s;
        float on = smoothstep(-0.4, 0.4, behind) * step(s, q.len) * smoothstep(-1.0, 1.0, s);
        float reach = 0.35 + 0.012 * d;
        float near = trail_light(q, behind) * on * (exp(-side * side / (reach * reach)) + 0.22 * exp(-abs(side) / (reach * 2.2)));
        float to_head = length(vec2(side, behind)) / (1.0 + 0.02 * d);
        near += 1.1 * q.head_power * exp(-to_head * 0.95);
        near = min(near * q.power, 1.4);
        vec3 warm = f.accent * mix(f.accent, vec3(1.0), 0.5);
        c = mix(c, warm * light * 1.5, min(near * 1.3, 1.0)) + warm * near * light * 1.1;
    }

    float size = core * 1.7 + 0.8;
    // A few points on the crests carry a wide faint glow for their neighbours.
    float haze = point.z < 0.2 ? 0.07 * crest * crest * smoothstep(8.0, 18.0, d) / (1.0 + 5.0 * ring) : 0.0;
    if (haze > 0.012) size = max(size, clamp(f.pixels * 0.50 / d, 12.0, 46.0));
    c /= max(1.0, max(c.r, max(c.g, c.b)) / 0.92); // keeps its hue instead of clipping to white
    colour = c;
    float flat_ = smoothstep(1.0, 5.0, soft);
    // Past `reach` core radii a point adds under a quarter of a colour step, which rounds to nothing: the square ends
    // there. A soft disc is whole up to 1.4.
    float reach = sqrt(max(log(1020.0 * max(c.r, max(c.g, c.b)) * (1.0 - flat_)), 0.0) / 1.1);
    if (flat_ > 0.0) reach = max(reach, 1.4);
    if (haze == 0.0) size = min(size, core * reach);
    shape = vec3(core / max(size, 1e-4), flat_, haze);
    gl_PointSize = 2.0 * size;
    if (light < 0.004 || size <= 0.0) gl_Position = vec4(2.0, 2.0, 2.0, 1.0); // nothing to see: outside the picture
}
