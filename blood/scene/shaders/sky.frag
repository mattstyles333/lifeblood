#version 450
#include "common.glsl"
layout(location = 0) in vec3 ray;
layout(location = 0) out vec4 colour;
const float FREE = 65536.0; // noise that need not repeat

// How thick the bank of cloud is at `p`, in slopes from straight ahead. It stands to the right and leaves the upper left
// clear for the clock.
float bank(vec2 p, float detail) {
    vec2 q = p + drift(0.010);
    float puff = noise(q * vec2(9.0, 11.0) + 3.1, FREE) * 0.55 + noise(q * vec2(21.0, 25.0) + 11.7, FREE) * 0.28 + detail;
    // From low on the left it climbs to the right.
    float top = 0.045 + 0.95 * max(p.x + 0.075, 0.0);
    float body = (top - p.y) * 4.2;
    float base = smoothstep(0.028, 0.060, p.y + 0.02 * (puff - 0.5));
    if (body > 0.0) body = 0.70 * (1.0 - exp(-body * 1.43));
    return (body + 1.25 * (puff - 0.5) - 0.14) * base - (1.0 - base) * 0.4;
}

void main() {
    vec3 r = normalize(ray);
    vec3 c = sky(r);
    vec2 p = -r.xy / r.z * vec2(1.0, -1.0); // right and up
    float d = dot(r, f.toward);

    float cover = 0.0;
    if (r.y > 0.0) {
        // Long thin streaks low in the sky.
        vec2 s = vec2(p.x * 5.0, p.y * 60.0) + drift(0.25);
        float thin = noise(s + 5.0, FREE) * 0.55 + noise(s * vec2(2.3, 2.1) + 9.0, FREE) * 0.30 + noise(s * vec2(6.1, 4.3), FREE) * 0.15;
        thin = smoothstep(0.52, 0.80, thin) * smoothstep(0.015, 0.05, p.y) * (1.0 - smoothstep(0.07, 0.12, p.y));
        vec3 warm = f.horizon * 0.85 + f.glow * (0.07 + 0.20 * pow(max(d, 0.0), 24.0));
        c = mix(c, warm, thin * 0.7);
        cover = thin * 0.5;

        if (p.x > -0.16 && p.y < 0.60) {
            float detail = noise(p * 52.0 + drift(0.3) + 1.3, FREE) * 0.13 + noise(p * 118.0 + drift(-0.5), FREE) * 0.07;
            float here = bank(p, detail);
            if (here > 0.0) {
                // Lit where there is less cloud on the way to the light.
                vec2 to_light = normalize(vec2(-f.toward.x, f.toward.y) / f.toward.z + vec2(0.0, 0.12) - p + vec2(1e-4));
                float there = bank(p + to_light * 0.035, detail * 0.6);
                float face = clamp((here - there) * 2.6 + 0.10, 0.0, 1.0);
                float edge = exp(-here * 11.0);
                vec3 shade = shade_air() * mix(0.80, 0.50, smoothstep(0.05, 0.60, here)) + f.glow * 0.008;
                vec3 bright = f.horizon * 0.42 + f.glow * 0.24;
                vec3 cloud = mix(shade, bright, face * face * mix(0.22, 0.85, smoothstep(0.05, 0.5, f.toward.y)) + edge * 0.55);
                cloud += f.glow * edge * 0.55 * pow(max(d, 0.0), 40.0);
                float solid = smoothstep(0.0, 0.10, here);
                cloud = mix(cloud, sky(r), 0.35 * exp(-max(p.y, 0.0) * 14.0));
                c = mix(c, cloud, solid);
                cover = max(cover, solid);
            }
        }
    }
    float clear = 1.0 - cover;
    float edge = mix(0.99994, 0.999945, f.sun);
    c += f.glow * smoothstep(edge, edge + 0.00006, d) * mix(3.0, 7.0, f.sun) * clear;
    c += f.glow * (0.8 * pow(max(d, 0.0), 3600.0) + mix(0.07, 0.16, f.sun) * pow(max(d, 0.0), 420.0)) * clear;
    if (f.stars > 0.0) {
        vec2 sheet = p * 95.0;
        vec2 cell = floor(sheet);
        vec4 pick = hash4(cell.x * 5.37 + vec4(300.0, 341.0, 383.0, 427.0), vec4(cell.y * 7.13 + 240.0));
        vec2 off = fract(sheet) - 0.5 - 0.6 * (pick.yz - 0.5);
        float bright = smoothstep(0.90, 1.0, pick.x);
        c += f.stars * clear * bright * bright * 0.9 * smoothstep(0.03, 0.25, r.y) * exp(-dot(off, off) * 110.0) * mix(vec3(1.0, 0.85, 0.7), vec3(0.7, 0.85, 1.0), pick.w);
    }

    // Beyond the last built hills: range behind range up to the horizon, each rising out of its own mist, bluer and paler.
    float level = r.y / r.z;
    if (level < 0.055) {
        float way = r.x / r.z + f.eye.x * 0.0004;
        vec3 haze = hazy(r);
        c = mix(c, haze, smoothstep(0.004, -0.010, level));
        for (int i = 0; i < 5; i++) {
            float near = float(i), size = 6.0 + 2.5 * near;
            float broad = 0.004 - 0.021 * near + 0.042 * noise(vec2(way * size + 20.0 + 31.0 * near, 0.5), FREE);
            float crest = broad + 0.012 * noise(vec2(way * size * 4.1 + 50.0 * near, 3.5), FREE)
                + 0.003 * noise(vec2(way * size * 17.0, 7.5 + near), FREE);
            float faint = (0.42 + 0.08 * near) * exp(-max(broad + 0.008 - level, 0.0) * 42.0);
            c = mix(c, mix(haze, far_hill(), faint), smoothstep(-0.0005, 0.0005, crest - level));
        }
    }
    colour = finish(c, gl_FragCoord.xy);
}
