#version 450
#extension GL_GOOGLE_include_directive : require
#include "workshop.glsl"
layout(location = 0) in vec3 normal;
layout(location = 1) in vec3 place;
layout(location = 2) in vec4 light;
layout(location = 3) in vec4 more;
layout(location = 4) flat in int material;
layout(location = 0) out vec4 colour;

// Mirrors ALBEDO in tools/workshop_bake_geo.py.
const vec3 ALBEDO[16] = vec3[](
    vec3(0.66, 0.58, 0.49), vec3(0.76, 0.69, 0.60), vec3(0.66, 0.575, 0.47), vec3(0.50, 0.47, 0.43),
    vec3(0.58, 0.008, 0.018), vec3(0.62, 0.008, 0.022), vec3(0.03, 0.027, 0.024), vec3(0.085, 0.20, 0.022),
    vec3(0.78, 0.73, 0.65), vec3(1.0, 0.78, 0.45), vec3(0.72, 0.65, 0.55), vec3(0.82, 0.76, 0.66),
    vec3(0.45, 0.39, 0.32), vec3(0.58, 0.55, 0.50), vec3(0.68, 0.57, 0.43), vec3(0.09, 0.08, 0.07));

void main() {
    vec3 n = normalize(normal);
    vec3 albedo = ALBEDO[material];
    vec3 v = normalize(eye() - place);
    float night = night_amount();

    // Terrazzo: pale chips in the decks, a much quieter grain where words stand.
    if (material == 2 || material == 1 || material == 0) {
        // Chips of two sizes, each set turned its own way so that no rows show.
        vec2 q = vec2(place.x + place.y * 0.13, place.z + place.y);
        float amount = material == 2 ? 0.34 : material == 1 ? 0.10 : 0.035;
        for (int k = 0; k < 2; k++) {
            vec2 g = (k == 0 ? mat2(0.8, 0.6, -0.6, 0.8) * q * 165.0 : mat2(0.5, -0.87, 0.87, 0.5) * q * 310.0);
            g += 0.7 * vec2(noise(g * 0.43), noise(g * 0.43 + 17.0));
            vec2 id = floor(g);
            float kind = hash(id + float(k) * 31.0);
            vec2 from = fract(g) - 0.5 - (vec2(hash(id + 2.0), hash(id + 5.0)) - 0.5) * 0.5;
            float chip = smoothstep(0.34, 0.20, length(from * vec2(1.0, 0.7 + hash(id + 9.0))));
            albedo *= 1.0 + chip * amount * (kind > 0.86 ? -1.0 : kind > 0.66 ? 0.6 : 0.0);
        }
        albedo *= 1.0 + 0.030 * (noise(place.xy * 9.0 + place.z * 7.0) - 0.5);
    }
    if (material == 11) albedo *= 1.0 - 0.28 * step(0.62, fract(more.z * 85.0)) * step(abs(place.x - 0.5), 9.0);

    // The sun through the leaves and frames of a window up and to the left: soft bands that cross floors and wall alike.
    vec2 ray = vec2(place.x + place.y * 0.62 - place.z * 0.9, place.y - place.x * 0.35 - place.z * 0.6) + f.mood.zw * 0.02;
    float pane = smoothstep(-0.30, 0.45, sin(ray.x * 7.4 + 0.7)) * (0.55 + 0.45 * smoothstep(-0.6, 0.1, sin(ray.y * 5.1 + 2.0)));
    pane *= 0.80 + 0.40 * noise(ray * 8.0);
    // Calmer behind the lists, where the rows stand on the shelves.
    pane = mix(pane, 0.5, 0.7 * max(f.views.y, max(f.views.z, f.views.w)));
    vec3 lit = light.rgb * sky_light() * 0.90 + light.w * sun_light() * (0.45 + 1.25 * pane) + more.x * lamp_light();
    vec3 c = albedo * lit;

    // Gloss: steel and the glazed white things catch the window.
    float gloss = material == 3 || material == 13 ? 1.0 : material == 8 || material == 10 || material == 5
        || material == 4 ? 0.45 : material == 6 ? 0.7 : material == 7 ? 0.35 : 0.0;
    if (gloss > 0.0) {
        vec3 r = reflect(-v, n);
        float window = pow(max(dot(r, normalize(vec3(-0.45, 0.65, 0.62))), 0.0), material == 3 ? 24.0 : 60.0);
        float rim = pow(1.0 - max(dot(n, v), 0.0), 3.0);
        vec3 room = sky_light() * (0.25 + 0.55 * smoothstep(-0.4, 0.8, r.y));
        if (material == 3) c = mix(c, albedo * room * 1.35, 0.45);
        c += (window * 0.55 + rim * 0.10) * gloss * (sky_light() * 0.8 + sun_light() * 0.4) * clamp(light.rgb.g * 1.4, 0.0, 1.0);
    }
    // Light comes through a leaf.
    if (material == 7) c += albedo * vec3(0.55, 0.75, 0.10) * (sun_light().g * pane + 0.10 * sky_light().g);
    if (material == 6) c += 0.05 * smoothstep(0.02, -0.02, place.x - place.y * 0.3 - floor((place.x - place.y * 0.3) * 6.0) / 6.0 - 0.04) * sky_light();

    // The one red cable and button: when something waits for the owner a soft light runs down to the button.
    if (material == 4 || material == 5) {
        float run = material == 4 ? pow(0.5 + 0.5 * sin(more.z * 14.0 + f.screen.z * 3.2), 6.0)
            : 0.5 + 0.5 * sin(f.screen.z * 3.2);
        c += vec3(0.75, 0.05, 0.06) * f.mood.x * run * (0.35 + 0.5 * night) * (1.0 - f.counts.z);
        c += albedo * 0.10 * night;
    }
    // Lamps, and the machines' small lights, which are out when they are off.
    if (material == 9) {
        float on = more.y < 0.0 ? max(night, 0.55 + 0.45 * f.mood.x) : more.y;
        c = mix(vec3(0.42, 0.38, 0.32) * lit, vec3(1.35, 0.95, 0.58), on);
    }
    c = shown(c);
    // On the other pages the building's back wall becomes the plain one, so that no edge of it shows as it leaves.
    if (material == 0) {
        vec2 p = vec2(gl_FragCoord.x, f.screen.y - gl_FragCoord.y) / f.screen.x;
        c = mix(c, porcelain(p), smoothstep(0.0, 0.7, f.views.y + f.views.z + f.views.w));
    }
    colour = vec4(c, 1.0);
}
