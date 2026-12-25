#version 450
#extension GL_GOOGLE_include_directive : require
#include "pet.glsl"
// Soft matte skin under one key light, the sky and the ground, with a light behind him on his edge. Premultiplied, so it
// goes over whatever scene is there.
layout(location = 0) in vec3 normal;
layout(location = 1) in vec3 at;
layout(location = 2) flat in vec4 ink;
layout(location = 3) in float open_sky;
layout(location = 4) flat in int kind;
layout(location = 0) out vec4 colour;

vec3 encode(vec3 c) {
    // Holds the hue as it gets bright, so his red never turns orange.
    float most = max(c.r, max(c.g, c.b));
    c *= 1.0 / (1.0 + 0.30 * most);
    c = clamp(c * 1.08, 0.0, 1.0);
    c = mix(12.92 * c, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
    float grain = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
    return c + (grain - 0.5) / 255.0;
}

void main() {
    float dim = f.pose.z;
    if (kind == GROUND) {
        float lift = f.size.w;
        vec2 p = at.xz;
        float soft = exp(-dot(p * vec2(0.85, 1.9), p * vec2(0.85, 1.9))) / (1.0 + 2.5 * lift);
        vec2 foot = vec2(abs(p.x) - 0.39, p.y - 0.1);
        float contact = exp(-dot(foot, foot) * 28.0) * clamp(1.0 - 8.0 * lift, 0.0, 1.0);
        float dark = clamp(0.55 * soft + 0.45 * contact, 0.0, 0.85);
        // His own red given back by the floor, and the ground's light.
        // Both fade to nothing well inside the quad, so its edges never show.
        float inside = max(1.0 - dot(p / vec2(2.5, 1.2), p / vec2(2.5, 1.2)), 0.0);
        dark *= inside;
        float pool = exp(-dot(p * vec2(0.55, 1.1), p * vec2(0.55, 1.1))) * inside * inside;
        vec3 back = (f.ground.rgb * 0.22 + vec3(0.05, 0.002, 0.002)) * pool * (1.0 - 0.7 * dim);
        vec3 lit = clamp(mix(12.92 * back, 1.055 * pow(back, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, back)), 0.0, 1.0);
        colour = vec4(lit * 0.22, dark);
        return;
    }
    vec3 n = normalize(normal);
    if (ink.w > 1.5) { // gives its own light
        colour = vec4(encode(ink.rgb * (0.75 + 0.25 * n.z)) * (1.0 - 0.3 * dim), 1.0);
        return;
    }
    vec3 base = ink.rgb;
    float wrap = clamp((dot(n, f.key.xyz) + 0.30) / 1.30, 0.0, 1.0);
    wrap *= wrap;
    vec3 light = f.key_colour.rgb * wrap
        + mix(f.ground.rgb, f.sky.rgb, 0.5 + 0.5 * n.y) * 0.75
        + f.ground.rgb * max(-n.y, 0.0) * 1.3; // the light from below
    // Close to the floor less of the sky gets in.
    float open = clamp(open_sky, 0.0, 1.0) * (0.55 + 0.45 * smoothstep(0.05, 0.85, at.y));
    vec3 c = base * light * open;
    // Soft things let a little light through where it turns away: warmer and redder there.
    c += base * vec3(0.20, 0.02, 0.01) * (1.0 - wrap) * open;
    float edge = 1.0 - clamp(n.z, 0.0, 1.0);
    float behind = clamp(dot(n, f.rim.xyz) * 0.9 + 0.35, 0.0, 1.0);
    c += f.rim_colour.rgb * (base * 1.6 + 0.035) * edge * edge * edge * behind * 0.9;
    vec3 half_way = normalize(f.key.xyz + vec3(0.0, 0.0, 1.0));
    float shine = max(dot(n, half_way), 0.0);
    if (ink.w > 0.55) { // glossy: beads and glass, with one small catchlight that never leaves them
        float catches = max(dot(n, vec3(-0.40, 0.52, 0.755)), 0.0);
        c += (f.key_colour.rgb * pow(shine, 90.0) * 0.5 + pow(catches, 160.0) * 1.6 + f.sky.rgb * edge * 0.5) * ink.w;
    } else {
        float s2 = shine * shine, s8 = s2 * s2 * s2 * s2;
        c += f.key_colour.rgb * s8 * s8 * s2 * s2 * 0.22 * ink.w; // broad and faint
    }
    vec3 done = encode(c);
    // Offline: the colour goes out of him, quietly.
    done = mix(done, vec3(dot(done, vec3(0.30, 0.55, 0.15))), 0.6 * dim) * (1.0 - 0.3 * dim);
    colour = vec4(done, 1.0);
}
