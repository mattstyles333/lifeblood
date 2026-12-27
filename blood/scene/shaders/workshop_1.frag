#version 450
#extension GL_GOOGLE_include_directive : require
#include "workshop.glsl"
layout(location = 0) in vec3 normal;
layout(location = 1) in vec3 place;
layout(location = 2) in vec4 light;
layout(location = 3) in vec4 more;
layout(location = 4) flat in int material;
layout(location = 5) in vec2 tex;
layout(location = 6) flat in int kind_of;
layout(location = 0) out vec4 colour;

// Mirrors ALBEDO in tools/workshop_bake_geo.py.
const mediump vec3 ALBEDO[16] = vec3[](
    vec3(0.585, 0.515, 0.468), vec3(0.735, 0.662, 0.610), vec3(0.650, 0.575, 0.520), vec3(0.56, 0.54, 0.52),
    vec3(0.52, 0.006, 0.020), vec3(0.58, 0.006, 0.024), vec3(0.022, 0.022, 0.024), vec3(0.036, 0.092, 0.030),
    vec3(0.79, 0.745, 0.705), vec3(1.0, 0.78, 0.48), vec3(0.69, 0.622, 0.575), vec3(0.80, 0.765, 0.72),
    vec3(0.36, 0.325, 0.305), vec3(0.52, 0.51, 0.50), vec3(0.62, 0.55, 0.47), vec3(0.07, 0.065, 0.062));

// What polished things see: the room's floor, wall and ceiling, the window up and to the left, and two narrow strips of
// light that draw the long streaks on steel.
mediump vec3 room_seen(vec3 r, float rough) {
    mediump vec3 c = mix(vec3(0.20, 0.165, 0.140), vec3(0.66, 0.62, 0.59), smoothstep(-0.45 - rough, 0.02 + rough, r.y));
    c = mix(c, vec3(0.34, 0.32, 0.32), smoothstep(0.30, 0.90, r.y));
    float window = (1.0 - smoothstep(0.20, 0.30 + rough, abs(r.x + 0.52))) * (1.0 - smoothstep(0.20, 0.34 + rough, abs(r.y - 0.42)));
    window *= mix(smoothstep(0.012, 0.035, abs(r.x + 0.50)), 1.0, min(rough * 4.0, 1.0));
    float strip = 1.0 - smoothstep(0.02, 0.09 + rough, abs(r.x - 0.46));
    float dusk = 1.0 - smoothstep(0.04, 0.16 + rough, abs(r.x + 0.16));
    c *= 1.0 - 0.45 * dusk * (1.0 - smoothstep(0.1, 0.5, abs(r.y)));
    return c * sky_light() + (window * 1.5 + strip * 0.65 * smoothstep(-0.5, 0.3, r.y)) * (sky_light() + 0.25 * sun_light());
}

void main() {
    // On the other pages the building's back wall becomes the plain one, so that no edge of it shows as it leaves.
    float left = material == 0 && kind_of == 0 ? smoothstep(0.0, 0.4, f.views.y + f.views.z + f.views.w) : 0.0;
    if (left >= 1.0) { // gone over to it: nothing of the building's light is seen
        vec2 p = vec2(gl_FragCoord.x, f.screen.y - gl_FragCoord.y) / f.screen.x;
        colour = vec4(porcelain(p) + (hash(gl_FragCoord.xy) - 0.5) / 255.0, 1.0);
        return;
    }
    vec3 n = normalize(normal);
    mediump vec3 albedo = ALBEDO[material];
    vec3 v = normalize(eye() - place);
    float night = night_amount();

    // The baked light: how much sky, sun and lamp reach here.
    vec3 sky = light.rgb;
    float sun = light.w, lamp = more.x;
    if (kind_of != 1 && material != 7 && tex.x >= 0.0) {
        vec3 t = textureLod(baked, tex, 0.0).rgb;
        t *= t;
        sky = vec3(t.r * 1.6);
        sun = t.g * 2.0;
        lamp = t.b * 2.0;
    }
    float open = clamp(dot(sky, vec3(0.333)) * 1.5, 0.0, 1.0);

    // Terrazzo: small chips in the decks, the finest grain where words stand.
    if (material <= 2) {
        vec2 q = vec2(place.x + place.y * 0.13, place.z + place.y);
        float amount = material == 2 ? 0.30 : material == 1 ? 0.075 : 0.022;
        for (int k = 0; k < (material == 2 ? 2 : 1); k++) {
            vec2 g = (k == 0 ? mat2(0.8, 0.6, -0.6, 0.8) * q * 190.0 : mat2(0.5, -0.87, 0.87, 0.5) * q * 340.0);
            g += 0.7 * vec2(noise(g * 0.43), noise(g * 0.43 + 17.0));
            vec2 id = floor(g);
            float kind = hash(id + float(k) * 31.0);
            if (kind <= 0.66) continue; // a cell without a chip
            vec2 from = fract(g) - 0.5 - (vec2(hash(id + 2.0), hash(id + 5.0)) - 0.5) * 0.5;
            float chip = 1.0 - smoothstep(0.20, 0.32, length(from * vec2(1.0, 0.7 + hash(id + 9.0))));
            albedo *= 1.0 + chip * amount * (kind > 0.84 ? -1.3 : 0.6);
        }
        albedo *= 1.0 + 0.026 * (noise(place.xy * 9.0 + place.z * 7.0) - 0.5);
    }
    // Lines printed on the paper.
    if (material == 11 && kind_of == 1) {
        float row = fract(more.z * 95.0);
        float ink = smoothstep(0.55, 0.68, row) * (1.0 - smoothstep(0.82, 0.95, row)) * step(noise(vec2(place.x * 160.0, floor(more.z * 95.0))), 0.66);
        albedo *= 1.0 - 0.30 * ink;
    }
    // A leaf: the midrib and its veins pale, the blade mottled.
    if (material == 7 && tex.x >= 0.0) {
        float across = abs(tex.y - 0.5);
        // Near the tip the far edge comes inside the near one; smoothstep needs them in order.
        float ribbed = 0.022 * (1.15 - tex.x);
        float rib = ribbed > 0.006 ? 1.0 - smoothstep(0.006, ribbed, across) : smoothstep(min(ribbed, 0.00599), 0.006, across);
        float vein = 1.0 - smoothstep(0.0, 0.16, abs(fract((tex.x - across * 0.85) * 6.0) - 0.5) - 0.02);
        vein *= smoothstep(0.02, 0.08, across) * (1.0 - smoothstep(0.30, 0.48, across));
        albedo *= 1.0 + 0.30 * (noise(place.xy * 60.0) - 0.5);
        albedo = mix(albedo, vec3(0.13, 0.23, 0.065), max(rib * 0.85, vein * 0.30));
    }

    // Machines shade the shelf they stand on.
    if (kind_of == 0 && material == 2 && abs(place.y - home_off().y - (1.0 - f.own[1].x) * tall()) < 0.004) {
        for (int i = 0; i < 4; i++) {
            vec2 at = machine_at(i);
            if (at.y < 0.05) continue;
            vec2 d = vec2((place.x - home_off().x - at.x) / (0.100 * at.y), (place.z + 0.14) / (0.075 * at.y));
            float near = 1.0 - 0.55 * exp(-pow(dot(d, d), 2.0));
            sky *= near;
            sun *= near;
        }
    }

    // Lamps and sky, the one sun; corners and undersides fall into real shade.
    float softly = mix(0.40, 1.08, smoothstep(0.08, 0.92, open));
    // Calmer behind the lists, where the rows stand on the shelves.
    float quiet = max(f.views.y, max(f.views.z, f.views.w));
    sun = mix(sun, 0.25, 0.6 * quiet);
    // No hard edge of sun where words stand.
    if (material == 1 && n.z > 0.6) sun = mix(sun, min(sun, 0.45), 0.75);
    // The low sun lies softly across the lower wall from the left, and the wall falls away to the right and the floor.
    if (material <= 1) {
        vec2 w = vec2(place.x - 0.12, place.y - home_off().y - (1.0 - f.own[1].w) * tall() + 0.06);
        float spill = exp(-w.x * w.x * 3.0 - w.y * w.y * 7.0);
        sun += 0.22 * spill * open;
        if (material == 1 && n.z > 0.6) sky *= 1.05 - 0.16 * smoothstep(0.1, 0.95, place.x);
    }
    // The window's patches of sun on fronts and floors: they only ever add, so the words lose no contrast.
    if (material <= 2 && kind_of == 0) {
        vec2 at = vec2(gl_FragCoord.x, f.screen.y - gl_FragCoord.y) / f.screen.x - home_off();
        sun += 0.34 * sun_patch(at) * open * smoothstep(-0.1, 0.4, dot(n, vec3(-0.55, 0.65, 0.52)));
    }
    mediump vec3 lit = sky * sky_light() * softly + sun * sun_light() + lamp * lamp_light();
    mediump vec3 c = albedo * lit;

    vec3 r = reflect(-v, n);
    float facing = max(dot(n, v), 0.0);
    float fresnel = pow(max(1.0 - facing, 0.0), 5.0);
    float held = 0.35 + 0.65 * open;
    mediump vec3 warm = lamp * lamp_light();
    if (material == 3 || material == 13) {
        // Brushed: the finish runs round the piece, so each highlight is drawn out along it.
        float rough = material == 3 ? 0.05 : 0.16;
        vec3 bn = n + 0.05 * (noise(vec2(place.x * 90.0 + place.z * 70.0, place.y * 1400.0)) - 0.5) * vec3(0.3, 1.0, 0.3);
        mediump vec3 seen = room_seen(reflect(-v, normalize(bn)), rough);
        mediump vec3 tint = material == 3 ? vec3(0.66, 0.635, 0.61) : vec3(0.62, 0.61, 0.60);
        if (kind_of == 2) tint = vec3(0.30, 0.255, 0.215);
        float metal = material == 3 ? 1.0 : 0.55;
        c = mix(c, tint * (seen * held + warm * 0.55) + fresnel * seen * 0.3, metal);
    } else if (material == 4 || material == 5 || material == 8 || material == 10 || material == 6 || material == 7) {
        // Glaze and lacquer: a sharp little window and a thin shine at the edge.
        float shine = material == 7 ? 0.45 : material == 6 ? 0.9 : 1.0;
        mediump vec3 seen = room_seen(r, material == 7 ? 0.25 : 0.02);
        float key = pow(max(dot(r, normalize(vec3(-0.50, 0.55, 0.66))), 0.0), material == 7 ? 14.0 : 48.0);
        c += seen * (0.030 + 0.55 * fresnel) * shine * held;
        c += key * (material == 7 ? 0.05 : 0.30) * (sky_light() * 0.6 + sun_light() * sun) * held;
    }
    // Light comes through a leaf.
    if (material == 7) c += albedo * vec3(1.3, 1.6, 0.35) * (sun_light() * sun * 0.35 + warm * 0.25 + sky * sky_light() * 0.10) * (0.5 + 0.5 * fresnel);

    // Behind a machine's glass: its little lamp, and the window lying across the pane.
    if (kind_of == 1) {
        vec2 q = (tex - vec2(0.010, 0.0783)) / vec2(0.052, 0.034);
        if (max(abs(q.x), abs(q.y)) < 1.0 && material != 8 && n.z > 0.2) {
            vec2 d = tex - vec2(0.040, 0.102);
            float glow = exp(-dot(d, d) * 850.0) * (0.35 + 0.65 * max(more.y, 0.0));
            c += vec3(1.0, 0.56, 0.20) * glow * (albedo * 1.4 + 0.03) * (0.55 + 0.9 * night);
            float slant = q.x * 0.8 + q.y * 0.55;
            float pane = (1.0 - smoothstep(0.05, 0.30, abs(slant + 0.50))) * 0.085 + (1.0 - smoothstep(0.02, 0.08, abs(slant + 0.02))) * 0.060;
            c += pane * (sky_light() + 0.2 * sun_light());
            c *= 1.0 - 0.45 * smoothstep(0.55, 1.0, max(q.y, abs(q.x)));
        }
    }

    // The one red cable and button: when something waits for the owner a soft light runs down to the button.
    if (material == 4 || material == 5) {
        float run = material == 4 ? pow(max(0.5 + 0.5 * sin(more.z * 14.0 + f.screen.z * 3.2), 0.0), 6.0)
            : 0.5 + 0.5 * sin(f.screen.z * 3.2);
        c += vec3(0.75, 0.05, 0.06) * f.mood.x * run * (0.35 + 0.5 * night) * (1.0 - f.counts.z);
        c += albedo * 0.10 * night;
    }
    // Lamps, and the machines' small lights, which are out when they are off.
    if (material == 9) {
        float on = more.y < 0.0 ? max(night, 0.62 + 0.38 * f.mood.x) : more.y;
        c = mix(vec3(0.40, 0.37, 0.33) * lit, mix(vec3(0.95, 0.66, 0.36), vec3(1.6, 1.18, 0.70), facing), on);
    }
    c = shown(c);
    if (left > 0.0) { // at Home the wall is the building's own: no plain one is worked out
        vec2 p = vec2(gl_FragCoord.x, f.screen.y - gl_FragCoord.y) / f.screen.x;
        c = mix(c, porcelain(p), left);
    }
    colour = vec4(c + (hash(gl_FragCoord.xy) - 0.5) / 255.0, 1.0);
}
