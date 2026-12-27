#version 450
#define LAND_LOOK
#include "common.glsl"
layout(location = 0) in vec3 ray;
layout(location = 0) out mediump vec4 colour;
const float FREE = 65536.0; // noise that need not repeat

// The height of the bank's top at `x`. Higher than 0.1 over it there is no cloud, whatever the noise says.
float bank_top(float x) {
    float way = TAU * f.eye.z / LOOP;
    return 0.075 + (0.66 + 0.16 * sin(way + 1.0)) * max(x + 0.10 + 0.05 * cos(way), 0.0) - 1.8 * max(-0.05 - x, 0.0);
}

// How thick the bank of cloud is at `p`, in slopes from straight ahead. It stands to the right and leaves the upper left
// clear for the clock.
float bank(vec2 p, float detail) {
    // It changes shape on the way along the valley.
    float way = TAU * f.eye.z / LOOP;
    vec2 q = p + drift(0.010) + 0.45 * vec2(cos(way), sin(way));
    float puff = noise(q * vec2(9.0, 13.0) + 3.1, FREE) * 0.42 + noise(q * vec2(21.0, 29.0) + 11.7, FREE) * 0.30 + detail;
    // From low on the left it climbs to the right.
    float body = (bank_top(p.x) - p.y) * 5.0;
    float base = smoothstep(0.028, 0.060, p.y + 0.02 * (puff - 0.5));
    if (body > 0.0) body = 0.70 * (1.0 - exp(-body * 1.43));
    return (body + 0.95 * (puff - 0.5) - 0.02) * base - (1.0 - base) * 0.4;
}

void main() {
    vec3 r = normalize(ray);
    vec2 p = -r.xy / r.z * vec2(1.0, -1.0); // right and up
    float d = dot(r, f.toward);

    // Beyond the last built hills: range behind range up to the horizon, each rising out of its own mist, bluer and paler.
    // Nearest first: what a nearer one hides of the further ones and of the sky is never worked out.
    float level = r.y / r.z;
    mediump vec3 land = vec3(0.0), haze = vec3(0.0);
    mediump float open = 1.0, hazed = 0.0; // how much still shows through, and how much of that is haze
    if (level < 0.095) {
        float way = r.x / r.z + f.eye.x * 0.0004;
        haze = hazy(r);
        hazed = 1.0 - smoothstep(-0.010, 0.004, level);
        for (int i = 4; i >= 0; i--) {
            float near = float(i), size = 5.0 + 1.3 * near;
            // Lower and further apart the nearer they are, and tall and flat stretches take turns.
            float base = 0.006 - 0.016 * near - 0.0075 * near * near;
            if (level > base + 0.088 + 0.0205 * near) continue; // over its highest crest
            float tall = 0.045 + 0.065 * noise(vec2(way * 2.2 + 9.0 * near, 1.5), FREE) * (0.35 + 0.25 * near);
            float broad = base + tall * noise(vec2(way * size + 20.0 + 31.0 * near, 0.5), FREE);
            if (level > broad + 0.0195 + 0.004 * near) continue; // over anything its crags could add
            // Well under the broad line the crags, which only add, change nothing: all covered, and no snow that far down.
            bool under = level < broad - (f.snow > 0.0 ? 0.040 : 0.0005);
            float crest = broad, covers = 1.0;
            if (!under) {
                crest += (0.014 + 0.004 * near) * noise(vec2(way * size * 4.1 + 50.0 * near, 3.5), FREE)
                    + 0.005 * noise(vec2(way * size * 13.0, 7.5 + near), FREE);
                covers = smoothstep(-0.0005, 0.0005, crest - level);
                if (covers <= 0.0) continue;
            }
            float faint = (0.42 + 0.08 * near) * exp(-max(broad + 0.008 - level, 0.0) * 42.0);
            mediump vec3 range = mix(haze, far_hill(), faint);
            // Snow on the tops, ragged below, and fainter the further off.
            if (f.snow > 0.0 && !under) {
                float down = 1.0 - smoothstep(0.004, 0.040, crest - level);
                float gully = noise(vec2(way * size * 17.0 + level * 140.0 + 4.0 * near, level * 190.0), FREE) * 0.6
                    + noise(vec2(way * size * 47.0 - level * 320.0, level * 420.0 + near), FREE) * 0.4;
                float patches = 1.0 - smoothstep(0.38, 0.62, gully + 0.45 * (0.5 - down));
                mediump vec3 white = shade_air() * 0.9 + f.glow * 0.14;
                range = mix(range, mix(haze, white, 0.16 + 0.08 * near), patches * down * f.snow);
            }
            land += range * (open * covers);
            open *= 1.0 - covers;
            if (open <= 0.0) break;
        }
    }

    mediump vec3 c = haze;
    if (open > 0.0 && hazed < 1.0) {
    mediump vec3 clear_sky = sky(r);
    c = clear_sky;
    mediump float cover = 0.0;
    // Long thin streaks low in the sky, and nowhere else.
    if (r.y > 0.0 && p.y > 0.015 && p.y < 0.12) {
        vec2 s = vec2(p.x * 5.0, p.y * 60.0) + drift(0.25);
        float thin = noise(s + 5.0, FREE) * 0.55 + noise(s * vec2(2.3, 2.1) + 9.0, FREE) * 0.30 + noise(s * vec2(6.1, 4.3), FREE) * 0.15;
        thin = smoothstep(0.52, 0.80, thin) * smoothstep(0.015, 0.05, p.y) * (1.0 - smoothstep(0.07, 0.12, p.y));
        mediump vec3 warm = f.horizon * 0.85 + f.glow * (0.07 + 0.20 * pow(max(d, 0.0), 24.0));
        c = mix(c, warm, thin * 0.7);
        cover = thin * 0.5;
    }
    if (r.y > 0.0) {
        if (p.x > -0.16 && p.y < 0.60 && p.y < bank_top(p.x) + 0.1) {
            float detail = noise(p * 52.0 + drift(0.3) + 1.3, FREE) * 0.18 + noise(p * 118.0 + drift(-0.5), FREE) * 0.10;
            float here = bank(p, detail);
            if (here > 0.0) {
                // Lit where there is less cloud on the way to the light.
                vec2 to_light = normalize(vec2(-f.toward.x, f.toward.y) / f.toward.z + vec2(0.0, 0.12) - p + vec2(1e-4));
                float there = bank(p + to_light * 0.035, detail * 0.6);
                float face = clamp((here - there) * 2.6 + 0.10, 0.0, 1.0);
                float edge = exp(-here * 11.0);
                mediump vec3 shade = shade_air() * mix(0.80, 0.42, smoothstep(0.05, 0.55, here)) + f.glow * 0.008;
                mediump vec3 bright = f.horizon * 0.42 + f.glow * 0.24;
                mediump vec3 cloud = mix(shade, bright, face * face * mix(0.22, 0.85, smoothstep(0.05, 0.5, f.toward.y)) + edge * 0.55);
                cloud += f.glow * edge * 0.55 * pow(max(d, 0.0), 40.0);
                mediump float solid = smoothstep(0.0, 0.10, here);
                cloud = mix(cloud, clear_sky, 0.35 * exp(-max(p.y, 0.0) * 14.0));
                c = mix(c, cloud, solid);
                cover = max(cover, solid);
            }
        }
    }
    mediump float clear = 1.0 - cover;
    float sunny = f.sun; // in full: in half floats the sun's edge would be 1
    float edge = mix(0.99994, 0.999945, sunny);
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

    c = mix(c, haze, hazed);
    }
    colour = finish(land + open * c, gl_FragCoord.xy);
}
