#version 450
#extension GL_GOOGLE_include_directive : require
#include "ice.glsl"

// The lake: sky and far shore, then the ice, which mirrors them more the flatter it is seen and is black underfoot.
layout(location = 0) out vec4 colour;

void main() {
    vec2 px = gl_FragCoord.xy;
    vec2 p = vec2((px.x - 0.5 * f.screen.x) * f.own[0].y + 540.0, px.y * f.own[0].y - f.own[0].x);
    float time = f.own[1].x;
    vec2 lean = f.own[0].zw;
    // under the words all is black: nothing to work out
    if (words_fade(p) <= 0.0) {
        colour = vec4(0.0, 0.0, 0.0, 1.0);
        return;
    }
    vec3 c;
    float snowing = f.sky.y;     // snow outside: it drifts past, and more of it lies on the ice
    if (p.y < HORIZON) {
        vec4 rock = range_at(p + lean * vec2(4.0, 0.0));
        // behind solid rock the sky is not worked out
        c = rock.a >= 1.0 ? rock.rgb : mix(sky_at(p), rock.rgb, rock.a);
    } else {
        float down = max(p.y - HORIZON, 0.6);
        float away = FOCAL / down;                       // ground distance, in eye heights
        vec2 g = vec2((p.x - 540.0) / down, away);       // ground place
        float cos_in = down / sqrt(down * down + FOCAL * FOCAL);
        float steep = 1.0 - cos_in, steep3 = steep * steep * steep;
        float mirror = 0.012 + 0.9 * steep3 * steep3 * steep;
        // where the ice froze rough it is matt, elsewhere polished flat
        vec2 patchy = g + 0.6 * vec2(noise2(g * 1.3), noise2(g * 1.3 + 9.0));
        // (the finest of the three is only read where the other two leave it open)
        // (at the far shore all of it is one sheen, so nothing is read there)
        float matt = 0.25;
        if (down > 35.0) {
            float rough = noise2(patchy * vec2(0.55, 0.32) + 4.0) * 0.55 + noise2(patchy * vec2(1.6, 0.9)) * 0.3;
            matt = rough >= 0.62 ? 1.0 : rough + 0.15 <= 0.50 ? 0.0 : smoothstep(0.50, 0.62, rough + noise2(patchy * 4.3) * 0.15);
            // far off the patches close up into stripes, like ripples: they melt into one sheen there
            matt = mix(0.25, matt, smoothstep(35.0, 260.0, down));
        }
        // (the grain dies away with distance, or it bands like ripples)
        float grain = down > 120.0 && matt > 0.0 ? (noise2(vec2(g.x * 46.0, away * 30.0)) - 0.5) * smoothstep(120.0, 600.0, down) * matt : 0.0;
        // the shore in it: smeared down the ice, the more so the nearer, never a looking glass
        vec2 m = vec2(p.x + grain * matt * 6.0, 2.0 * HORIZON - p.y);
        float smear = 2.0 + down * 0.04 + matt * 34.0;
        vec3 seen = vec3(0.0);
        if (m.y + smear <= HORIZON - 110.0) {
            // well below the shore only open sky is in it, smooth enough to be read once
            seen = sky_tone(m);
        } else {
            for (int k = 0; k < 3; k++) {
                vec2 q = m + vec2((hash2(px + float(k)) - 0.5) * smear * 0.25, (float(k) + hash2(px * 1.3 + float(k)) - 1.5) * smear / 1.5);
                q.y = min(q.y, HORIZON - 1.0);
                vec4 rock = q.y > HORIZON - 110.0 ? range_at(q) : vec4(0.0);
                seen += rock.a > 0.99 ? rock.rgb : mix(sky_tone(q), rock.rgb, rock.a);
            }
            seen /= 3.0;
        }
        float cloud = noise2(g * vec2(1.1, 0.7) + lean * 0.12) * noise2(g * 3.7 + lean * 0.3) * 0.5;
        vec3 body = pick(vec3(8, 12, 16), vec3(5, 8, 13), vec3(10, 19, 27)) * (0.55 + 1.3 * cloud);
        for (int k = 0; k < 2; k++) {
            float deep = k == 0 ? 0.25 : 0.7;
            vec2 q = (p + lean * vec2(56.0, 36.0) * deep) / (k == 0 ? 6.0 : 4.0);
            float s = hash2(floor(q) + float(k) * 37.0);
            if (s >= 0.995)
                body += (1.0 - smoothstep(0.1, 0.42, length(fract(q) - 0.5))) * (k == 0 ? 0.14 : 0.06)
                        * pick(vec3(170, 186, 200), vec3(100, 124, 170), vec3(200, 224, 232));
        }
        c = body + seen * mirror * (1.0 - 0.6 * matt);
        vec3 snow = pick(vec3(92, 106, 132), vec3(40, 54, 86), vec3(150, 168, 188))
                    + pick(vec3(116, 66, 32), vec3(0), vec3(16, 14, 10)) * exp(-abs(p.x - SUN_X) / 330.0);
        float near_fade = smoothstep(1.4, 4.5, away);
        c += matt * snow * (0.07 + 0.10 * near_fade) * (0.7 + 1.2 * max(grain, 0.0));

        // the low sun's path: one long streak, cut up by the matt patches, gone before the figures
        float light_x = mix(SUN_X, MOON_X, MOON);
        float wide = 7.0 + down * 0.13;
        float off = (p.x - light_x - lean.x * 30.0) / wide;
        float road = exp(-off * off);
        // (polished ice keeps the streak whole and bright, a matt patch spreads it wide and dull)
        if (down < 290.0 && road > 0.001) {
            float broken = mix(0.9 + 0.2 * noise2(patchy * 2.0 + lean), 0.22 + 0.2 * hash2(floor(p / 2.0)), matt);
            c += road * broken * exp(-down / 150.0) * (1.0 - smoothstep(170.0, 290.0, down))
                 * pick(vec3(255, 162, 76), vec3(96, 120, 170), vec3(226, 222, 204)) * 1.15;
        }
        if (down < 25.0) // the far shore's glint: nothing further down
            c += exp(-pow((down - 4.0) / 3.5, 2.0)) * exp(-abs(p.x - SUN_X) / 380.0)
                 * pick(vec3(255, 176, 100), vec3(30, 44, 74), vec3(130, 138, 134));

        // thin snow the wind has laid along the cracks and in a few long tongues
        float seam = 0.0;
        if (p.x > 1.0 && p.x < 1079.0 && p.y < 1740.0)
            for (int k = 0; k < 3; k++)
                seam = max(seam, textureLod(baked, (p + vec2(1080.0 + float(k) * 7.0, float(k - 1) * 5.0)) / ATLAS, 0.0).a);
        float tongue = smoothstep(0.64, 0.84, noise2(g * vec2(0.55, 1.5) + vec2(2.0, 0.0) + 0.4 * noise2(g * 1.4)) );
        float blown = max(tongue * near_fade * 0.75, smoothstep(0.1, 0.6, seam) * 0.25);
        if (snowing > 0.0)
            blown = max(blown, snowing * smoothstep(0.30, 0.75, noise2(g * vec2(1.3, 2.2) + 5.0)) * 0.7);
        // the gusts come and go: between them no wisp is worked out, and the grains only where snow or a wisp lies
        float gust = smoothstep(0.55, 0.9, sin(time * 0.11 + 1.0)) * (1.0 - f.own[1].w);
        float wisp = 0.0;
        if (gust > 0.0) {
            vec2 q = vec2(g.x * 1.5 - time * 0.22, away * 5.0 + sin(g.x * 2.0) * 0.6);
            wisp = smoothstep(0.55, 0.9, noise2(q) * 0.6 + noise2(q * vec2(3.0, 2.0)) * 0.4);
        }
        if (blown > 0.0 || wisp > 0.0) {
            float fine = smoothstep(0.38, 0.8, noise2(vec2(g.x * 34.0 + away * 3.0, away * 21.0)) * 0.55 + noise2(vec2(g.x * 110.0, away * 60.0)) * 0.45);
            // far off the grains run into a soft drift
            fine = mix(0.32, fine, smoothstep(30.0, 420.0, down));
            c = mix(c, snow, blown * fine * (1.0 - smoothstep(300.0, 520.0, down) * 0.7));
            c += wisp * fine * gust * 0.16 * snow * smoothstep(0.0, 40.0, down);
        }

    }
    if (snowing > 0.0) {
        // flakes drifting across, the nearer the larger and quicker; still when calm
        float t = f.own[1].x * (1.0 - f.own[1].w);
        float flakes = 0.0;
        for (int k = 0; k < 3; k++) {
            float size = 34.0 + 26.0 * float(k);
            vec2 q = (p + lean * (10.0 + 16.0 * float(k))
                      + vec2(sin(t * 0.6 + p.y * 0.01 + float(k)) * 12.0 - t * (9.0 + 6.0 * float(k)),
                             -t * (26.0 + 16.0 * float(k)))) / size;
            vec2 cell = floor(q) + float(k) * 19.0;
            vec2 at = vec2(hash2(cell), hash2(cell + 3.0)) * 0.6 + 0.2;
            flakes += step(0.72, hash2(cell + 9.0)) * (1.0 - smoothstep(0.3, 1.0, length(fract(q) - at) * size / (1.6 + float(k))));
        }
        c += flakes * snowing * pick(vec3(128, 140, 160), vec3(70, 84, 116), vec3(170, 184, 200));
    }
    c *= words_fade(p) * f.own[2].w;
    c += (hash2(px) - 0.5) / 255.0;
    colour = vec4(c, 1.0);
}
