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
    vec3 c;
    if (p.y < HORIZON) {
        vec2 far = p + lean * vec2(5.0, 0.0);
        c = sky_at(p);
        vec4 rock = range_at(far);
        c = mix(c, rock.rgb, rock.a);
    } else {
        float down = max(p.y - HORIZON, 0.6);
        float away = FOCAL / down;                       // ground distance, in eye heights
        vec2 g = vec2((p.x - 540.0) / down, away);       // ground place
        float cos_in = down / sqrt(down * down + FOCAL * FOCAL);
        float mirror = 0.012 + 0.92 * pow(1.0 - cos_in, 7.0);
        // old ice is never quite level: broad slow swells and fine grain in what it mirrors
        vec2 bend = vec2(noise2(g * vec2(2.3, 0.9)) - 0.5, noise2(g * vec2(3.1, 1.4) + 9.0) - 0.5);
        vec2 m = vec2(p.x + bend.x * 26.0, 2.0 * HORIZON - p.y + bend.y * min(down * 0.16, 34.0));
        vec3 seen = sky_at(m);
        vec4 rock = range_at(m);
        seen = mix(seen, rock.rgb * 0.8, rock.a);
        // within the ice: near black, a little cloudy, darker the nearer one looks straight down
        float cloud = noise2(g * vec2(1.1, 0.7) + lean * 0.12) * noise2(g * 3.7 + lean * 0.3);
        vec3 body = pick(vec3(10, 13, 15), vec3(6, 9, 12), vec3(17, 26, 32)) * (0.55 + 1.5 * cloud);
        // fine needles and specks frozen at two depths
        for (int k = 0; k < 2; k++) {
            float deep = k == 0 ? 0.25 : 0.7;
            vec2 q = (p + lean * vec2(56.0, 36.0) * deep) / (k == 0 ? 6.0 : 4.0);
            float s = hash2(floor(q) + float(k) * 37.0);
            body += step(0.987, s) * smoothstep(0.42, 0.1, length(fract(q) - 0.5)) * (k == 0 ? 0.16 : 0.07)
                    * pick(vec3(170, 186, 200), vec3(100, 124, 170), vec3(200, 224, 232));
        }
        c = body + seen * mirror;

        // the low sun's road, broken where the ice tips; it slides along as the phone tilts
        float road = exp(-pow((p.x - SUN_X - lean.x * 60.0 - (p.y - HORIZON) * 0.02) / (14.0 + down * 0.11), 2.0));
        float tip = noise2(vec2(g.x * 9.0, away * 5.5) + lean * 2.0);
        float spark = smoothstep(0.52, 0.86, tip) + 0.25 * smoothstep(0.7, 0.95, noise2(vec2(g.x * 34.0, away * 23.0)));
        c += road * spark * exp(-down / 330.0) * pick(vec3(255, 166, 82), vec3(64, 84, 128), vec3(236, 232, 214)) * 1.25;
        float strip = exp(-pow((down - 7.0) / 5.0, 2.0)) * exp(-abs(p.x - SUN_X) / 380.0);
        c += strip * pick(vec3(255, 182, 108), vec3(40, 56, 90), vec3(150, 156, 150));

        // snow: blown into low ridges far out, and a thin dust that drifts over now and then
        float drift = smoothstep(0.60, 0.80, noise2(g * vec2(0.9, 0.28)) * 0.55 + noise2(g * vec2(5.0, 1.8)) * 0.45);
        float ridge = drift * smoothstep(0.35, 0.75, noise2(g * vec2(17.0, 9.0)) * 0.6 + noise2(g * vec2(43.0, 23.0)) * 0.4)
                      * smoothstep(3.2, 9.0, away);
        vec3 snow = pick(vec3(104, 116, 138), vec3(46, 60, 92), vec3(196, 208, 220))
                    + pick(vec3(120, 70, 36), vec3(0), vec3(20, 18, 12)) * exp(-abs(p.x - SUN_X) / 330.0);
        c = mix(c, snow, ridge * 0.8);
        float gust = smoothstep(0.55, 0.9, sin(time * 0.11 + 1.0));
        vec2 w = vec2(g.x * 1.5 - time * 0.22, away * 5.0 + sin(g.x * 2.0) * 0.6);
        float wisp = smoothstep(0.55, 0.9, noise2(w) * 0.6 + noise2(w * vec2(3.0, 2.0)) * 0.4)
                     * (0.35 + 0.65 * noise2(vec2(g.x * 30.0 - time * 3.0, away * 30.0)));
        c += wisp * gust * (1.0 - f.own[1].w) * 0.13 * snow * smoothstep(0.0, 40.0, down);
        // frost crumbs lying on top
        vec2 q = g * vec2(46.0, 26.0);
        float crumb = hash2(floor(q));
        c += step(0.982, crumb) * smoothstep(0.34, 0.1, length(fract(q) - 0.5)) * 0.3 * snow * smoothstep(1.2, 2.4, away)
             + step(0.996, crumb) * smoothstep(0.3, 0.1, length(fract(q) - 0.5)) * 0.25 * snow;

        // needs you: something red far down under Bloody's side
        vec2 red = (p - vec2(mix(800.0, f.counts.w * 1080.0, 0.6), 1270.0) - lean * vec2(70.0, 45.0)) / vec2(300.0, 190.0);
        float throb = 0.85 + 0.15 * sin(time * 1.7);
        float murk = 0.55 + 0.9 * noise2(p * 0.014 + lean) * noise2(p * 0.04);
        c += f.own[1].y * throb * murk * exp(-dot(red, red) * 1.6) * vec3(0.78, 0.035, 0.02);
    }
    c *= words_fade(p) * f.own[2].w;
    // Bloody in the ice: soft and dim, straight under the feet
    if (f.pet.w > 0.5) {
        float tall = f.pet.y * f.screen.y;
        vec2 feet = vec2(f.counts.w * f.screen.x, f.pet.x * f.screen.y);
        vec2 at = (px - feet) / tall + vec2(noise2(p * 0.035) - 0.5, 0.0) * 0.05;
        vec2 body_at = (at - vec2(0.0, 0.46)) / vec2(0.36, 0.40);
        float there = smoothstep(1.25, 0.6, length(body_at)) * smoothstep(-0.02, 0.06, at.y);
        vec3 red_skin = vec3(0.34, 0.025, 0.012) * pick(vec3(255), vec3(120, 130, 170), vec3(255)) * (1.1 - at.y * 0.6);
        c = mix(c, red_skin * f.own[2].w, there * 0.7);
        c *= 1.0 - 0.6 * smoothstep(1.0, 0.2, length(at / vec2(0.42, 0.07)));
    }
    c += (hash2(px) - 0.5) / 255.0;
    colour = vec4(c, 1.0);
}
