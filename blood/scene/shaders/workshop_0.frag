#version 450
#extension GL_GOOGLE_include_directive : require
#include "workshop.glsl"
layout(location = 0) out vec4 colour;

// How much cloud is at a place: broad heaps, their edges rounded into billows. Where even the fullest billows would
// stay under `clear`, they are not worked out: no cloud is there.
float heap(vec2 q, float clear) {
    float broad = noise(q) * 0.66 + noise(q * 2.1 + 5.0) * 0.34;
    if (broad * 0.82 + 0.2242 - 0.08 <= clear) return -1.0; // the billows add at most 0.22 + 0.121 + 0.06655, times 0.55
    float billow = 0.0, part = 0.22;
    vec2 b = q * 3.6;
    for (int k = 0; k < 3; k++) {
        billow += part * (1.0 - abs(noise(b) * 2.0 - 1.0));
        b = mat2(1.6, 1.2, -1.2, 1.6) * b;
        part *= 0.55;
    }
    return broad * 0.82 + billow * 0.55 - 0.08;
}

// The far side of everything: a plain porcelain wall with a sunlit of sun, and in Home's window the hour's sky.
void main() {
    vec2 px = gl_FragCoord.xy;
    float unit = f.screen.x;
    // In widths, y up.
    vec2 p = vec2(px.x, f.screen.y - px.y) / unit;
    float H = tall(), night = night_amount();

    // The window, where Home's building has it: a wide rounded opening on the top floor.
    vec2 off = home_off();
    vec2 from = p - off - window_at();
    vec2 at = from / WINDOW_HALF;
    float inside = pow(pow(abs(at.x), WINDOW_SQUARE) + pow(abs(at.y), WINDOW_SQUARE), 1.0 / WINDOW_SQUARE);
    // Well inside the window none of the wall shows.
    vec3 c = inside > 0.995 ? porcelain(p) : vec3(0.0);
    if (inside < 1.04) {
        int weather = int(f.who.z);
        bool cold = weather == PET_COLD;
        float low = low_sun();
        float h = clamp(at.y * 0.5 + 0.55, 0.0, 1.0);
        bool dull = overcast();
        vec3 top = mix(vec3(0.30, 0.46, 0.66), vec3(0.36, 0.40, 0.60), low);
        vec3 foot = mix(vec3(0.80, 0.85, 0.89), vec3(0.98, 0.74, 0.57), low);
        if (cold) { // clear and crisp: a harder, bluer sky
            top = mix(vec3(0.16, 0.39, 0.70), vec3(0.24, 0.32, 0.60), low);
            foot = mix(vec3(0.72, 0.85, 0.95), vec3(0.94, 0.74, 0.66), low);
        }
        if (dull) {
            top = vec3(0.36, 0.40, 0.46);
            foot = vec3(0.70, 0.72, 0.75);
        }
        vec3 sky = mix(foot, top, smoothstep(0.0, 1.0, h));
        sky = mix(sky, mix(vec3(0.150, 0.190, 0.310), vec3(0.045, 0.065, 0.135), h), night);
        // Heaped cloud, lit from above: separate heaps with billowed heads and flatter, shaded bellies. More of it in
        // worse weather.
        float cover = weather == PET_CLOUD ? 0.68 : dull ? 0.80 : cold ? 0.28 : 0.47;
        vec2 cp = p * vec2(3.4, 4.6) + vec2(f.screen.z * 0.012, 0.0) - off * 2.0 + vec2(f.mood.z * 0.2, 0.0);
        float dense = heap(cp, 1.0 - cover);
        float cloud = smoothstep(1.0 - cover, 1.0 - cover + 0.07, dense);
        float above = cloud > 0.0 ? heap(cp + vec2(-0.07, 0.20), -1e4) : dense; // only a cloud has a shade
        float shade = smoothstep(-0.10, 0.20, above - dense + 0.04);
        vec3 bright = dull ? vec3(0.78, 0.79, 0.82) : mix(vec3(0.99, 0.98, 0.97), vec3(1.0, 0.86, 0.76), low);
        vec3 under = dull ? vec3(0.30, 0.33, 0.39) : mix(vec3(0.60, 0.67, 0.78), vec3(0.62, 0.52, 0.64), low);
        vec3 body = mix(bright, under, shade);
        body = mix(body, mix(vec3(0.20, 0.23, 0.34), vec3(0.085, 0.10, 0.17), shade), night);
        sky = mix(sky, body, cloud * 0.94);
        if (night > 0.0) {
            // The moon, over the ledge.
            float moon = length(from / 0.39 - vec2(0.62, -0.18));
            sky += night * (1.0 - cloud * 0.8) * (vec3(0.80, 0.84, 0.90) * (1.0 - smoothstep(0.072, 0.085, moon)) * (0.85 + 0.15 * noise(at * 30.0))
                + vec3(0.10, 0.13, 0.22) * exp(-moon * moon * 14.0));
            // Stars.
            vec2 cell = floor(p * 55.0);
            vec2 in_cell = fract(p * 55.0) - 0.5 - (vec2(hash(cell + 3.1), hash(cell + 7.7)) - 0.5) * 0.6;
            float star = step(0.93, hash(cell)) * (1.0 - smoothstep(0.03, 0.11, length(in_cell)));
            sky += vec3(0.75, 0.76, 0.72) * star * night * (1.0 - cloud) * (0.75 + 0.25 * sin(f.screen.z * 1.3 + hash(cell) * 40.0));
        }
        // Rain runs down the pane; snow falls beyond it.
        if (weather == PET_RAIN) {
            vec2 rp = vec2(p.x * 46.0, p.y * 9.0);
            float col = floor(rp.x);
            float fall = fract(rp.y * 0.55 + f.screen.z * (0.35 + 0.3 * hash(vec2(col, 1.0))) + hash(vec2(col, 2.0)));
            float drop = (1.0 - smoothstep(0.0, 0.16, abs(fract(rp.x) - 0.5))) * smoothstep(0.0, 0.06, fall) * (1.0 - smoothstep(0.08, 0.34, fall));
            sky = mix(sky, sky * 1.22 + 0.05, drop * 0.8);
        }
        if (weather == PET_SNOW) {
            vec2 sp = p * 34.0 + vec2(sin(f.screen.z * 0.4 + p.y * 9.0) * 0.6, f.screen.z * 1.1);
            vec2 id = floor(sp);
            float flake = step(0.72, hash(id)) * (1.0 - smoothstep(0.05, 0.17, length(fract(sp) - 0.5)));
            sky = mix(sky, vec3(0.99), flake * 0.85);
        }
        // The pane's own soft sheen.
        sky += 0.035 * (1.0 - smoothstep(0.0, 0.5, abs(at.x - at.y * 0.6 + 0.35))) * (1.0 - night);
        // The reveal's shade round the glass.
        sky *= 1.0 - 0.16 * smoothstep(0.90, 1.0, inside);
        c = mix(sky, c, smoothstep(0.995, 1.01, inside));
    }
    // At night the lamp on the top ledge throws a warm ring on what is behind it.
    vec2 lamp = p - off - vec2(0.905, tall() * (1.0 - f.own[0].z) + 0.13);
    c += vec3(0.40, 0.24, 0.09) * night * exp(-dot(lamp, lamp) * 60.0);
    colour = vec4(c + (hash(px) - 0.5) / 255.0, 1.0);
}
