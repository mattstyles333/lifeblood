#version 450
#extension GL_GOOGLE_include_directive : require
#include "workshop.glsl"
layout(location = 0) out vec4 colour;

// The far side of everything: a plain porcelain wall with a sunlit of sun, and in Home's round window the hour's sky.
void main() {
    vec2 px = gl_FragCoord.xy;
    float unit = f.screen.x;
    // In widths, y up.
    vec2 p = vec2(px.x, f.screen.y - px.y) / unit;
    float H = tall(), night = night_amount();

    // The wall: brighter towards the window side, with the sun's sunlit falling across it.
    float up = p.y / H;
    vec3 wall = vec3(0.70, 0.645, 0.57) * (sky_light() * mix(0.82, 1.08, up) * (1.04 - 0.12 * p.x));
    vec2 q = p - vec2(0.62, H * 0.56) + vec2(f.mood.z, f.mood.w) * 0.02;
    q.x += q.y * 0.55;
    float sunlit = (1.0 - smoothstep(0.20, 0.30, abs(q.x))) * (1.0 - smoothstep(0.42, 0.62, abs(q.y)));
    float bars = smoothstep(0.006, 0.030, abs(q.x - 0.01));
    wall += sun_light() * sunlit * bars * 0.20 * f.views.w;
    wall *= 1.0 + 0.012 * (noise(p * 380.0) - 0.5);
    vec3 c = shown(wall);

    // The round window, where Home's building has it.
    vec2 off = home_off();
    float middle = H * (1.0 - f.own[0].z) + 0.245;
    vec2 at = (p - off - vec2(0.535, middle)) / vec2(0.405, 0.285);
    float inside = pow(pow(abs(at.x), 2.6) + pow(abs(at.y), 2.6), 1.0 / 2.6);
    if (inside < 1.06) {
        float weather = f.who.z;
        float low = low_sun();
        float h = clamp(at.y * 0.5 + 0.5, 0.0, 1.0);
        vec3 top = mix(vec3(0.46, 0.62, 0.79), vec3(0.50, 0.54, 0.72), low);
        vec3 foot = mix(vec3(0.89, 0.91, 0.92), vec3(0.99, 0.77, 0.58), low);
        vec3 sky = mix(foot, top, smoothstep(0.0, 1.0, h));
        sky = mix(sky, mix(vec3(0.165, 0.180, 0.260), vec3(0.070, 0.080, 0.140), h), night);
        // Cloud drifts; more of it in worse weather.
        float cover = weather >= 1.0 ? 0.75 : 0.34;
        vec2 cp = p * vec2(3.2, 7.0) + vec2(f.screen.z * 0.018, 0.0) - off * 2.0 + vec2(f.mood.z * 0.2, 0.0);
        float cloud = noise(cp) * 0.55 + noise(cp * 2.13) * 0.28 + noise(cp * 4.7) * 0.17;
        cloud = smoothstep(1.0 - cover - 0.12, 1.0 - cover + 0.28, cloud);
        sky = mix(sky, mix(mix(vec3(0.97, 0.96, 0.95), vec3(0.78, 0.79, 0.81), step(1.0, weather)),
            vec3(0.17, 0.18, 0.23), night), cloud * 0.85);
        // Stars.
        vec2 cell = floor(p * 55.0);
        vec2 in_cell = fract(p * 55.0) - 0.5 - (vec2(hash(cell + 3.1), hash(cell + 7.7)) - 0.5) * 0.6;
        float star = step(0.93, hash(cell)) * smoothstep(0.11, 0.03, length(in_cell));
        sky += vec3(0.75, 0.76, 0.72) * star * night * (1.0 - cloud) * (0.75 + 0.25 * sin(f.screen.z * 1.3 + hash(cell) * 40.0));
        // Rain runs down the pane; snow falls beyond it.
        if (weather == 3.0 || weather == 4.0) {
            vec2 rp = vec2(p.x * 46.0, p.y * 9.0);
            float col = floor(rp.x);
            float fall = fract(rp.y * 0.55 + f.screen.z * (0.35 + 0.3 * hash(vec2(col, 1.0))) + hash(vec2(col, 2.0)));
            float drop = smoothstep(0.16, 0.0, abs(fract(rp.x) - 0.5)) * smoothstep(0.0, 0.06, fall) * smoothstep(0.34, 0.08, fall);
            sky = mix(sky, sky * 1.22 + 0.05, drop * 0.8);
        }
        if (weather == 5.0) {
            vec2 sp = p * 34.0 + vec2(sin(f.screen.z * 0.4 + p.y * 9.0) * 0.6, f.screen.z * 1.1);
            vec2 id = floor(sp);
            float flake = step(0.72, hash(id)) * smoothstep(0.17, 0.05, length(fract(sp) - 0.5));
            sky = mix(sky, vec3(0.99), flake * 0.85);
        }
        // The pane's own soft sheen.
        sky += 0.035 * smoothstep(0.5, 0.0, abs(at.x - at.y * 0.6 + 0.35)) * (1.0 - night);
        c = mix(sky, c, smoothstep(0.985, 1.02, inside));
    }
    colour = vec4(c + (hash(px) - 0.5) / 255.0, 1.0);
}
