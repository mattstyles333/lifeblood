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
layout(location = 5) flat in float mirrored;
layout(location = 6) in vec2 strip;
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

float hash(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * 0.1031);
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}
float noise(vec2 p) {
    vec2 i = floor(p), t = fract(p);
    t = t * t * (3.0 - 2.0 * t);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), t.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), t.x), t.y);
}
vec3 srgb(vec3 c) { return mix(12.92 * c, 1.055 * pow(max(c, 0.0), vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c)); }

// How dark the floor is at `p` under him: a soft pool, and the hard touch of each foot. `who` is the pet: Gimbal (1)
// floats, so has the pool alone and fainter; Oxide (2) stands wider on more feet.
float contact_shadow(vec2 p, float who) {
    float lift = f.size.w;
    if (who > 1.5) {
        float wide = exp(-dot(p * vec2(0.58, 1.20), p * vec2(0.58, 1.20)));
        vec2 foot = vec2(abs(p.x) - 1.12, (p.y - 0.2) * 0.8);
        return clamp((0.70 * wide + 0.25 * exp(-dot(foot, foot) * 7.0)) / (1.0 + 2.5 * lift), 0.0, 0.92);
    }
    if (who > 0.5) return 0.50 * exp(-dot(p * vec2(1.05, 1.5), p * vec2(1.05, 1.5))) / (1.0 + 2.0 * lift);
    float soft = exp(-dot(p * vec2(0.80, 1.25), p * vec2(0.80, 1.25))) / (1.0 + 2.5 * lift);
    vec2 foot = vec2(abs(p.x) - 0.40, (p.y - 0.14) * 0.8);
    return clamp(0.62 * soft + 0.60 * exp(-dot(foot, foot) * 22.0) * clamp(1.0 - 8.0 * lift, 0.0, 1.0), 0.0, 0.92);
}

// The land's own curve from light to the screen (`finish` in common.glsl), and its loss of colour by moonlight.
vec3 as_land(vec3 c) {
    c = mix(c, dot(c, vec3(0.25, 0.60, 0.15)) * vec3(0.72, 0.98, 1.25), 0.62 * f.scene.w);
    c *= 0.62;
    c = clamp((c * (2.51 * c + 0.03)) / (c * (2.43 * c + 0.59) + 0.14), 0.0, 1.0);
    return srgb(c);
}

// Light on the near ground, as ground.frag lights the hills: the sun's glow, the air, and the ground's own return.
vec3 ground_light(vec3 n, float lit) {
    float facing = dot(n, f.key.xyz);
    vec3 fill = mix(f.ground.rgb * 0.5, f.sky.rgb, 0.5 + 0.5 * n.y);
    // A little less gold than the sun gives: a bright orange patch under him would read as a warning.
    vec3 sun = mix(f.left.rgb, vec3(dot(f.left.rgb, vec3(0.25, 0.60, 0.15))), 0.35);
    return sun * lit * max((facing + 0.12) / 1.12, 0.0) * 1.5 + fill * max(1.30 + 0.80 * facing, 0.6) * (1.0 - 0.45 * f.scene.z);
}

// How much of the sun reaches the near ground `below` its crest, and the hill's colour there: greyer in the shade, as
// the hills are through the air, with no more colour at noon than they have.
float ground_sun(float below) { return 1.0 - f.scene.z * (0.22 + 0.74 * smoothstep(0.02, 0.20, below)); }

vec3 ground_tone(vec3 c, float lit) {
    float grey = dot(c, vec3(0.25, 0.60, 0.15));
    // Deeper under a high sun and by night, when the hill beside it is darker than its own light makes this.
    float deep = 1.0 - 0.26 * (1.0 - f.scene.z) - 0.20 * f.scene.y;
    return deep * mix(c, grey * mix(vec3(0.82, 1.02, 1.30), vec3(0.93, 1.04, 0.98), lit), mix(0.62, 0.24, lit));
}

// The blue the air lays on the hills: the shoulder stands among them, so it takes the same.
vec3 ground_air(vec3 c) {
    return c * mix(mix(vec3(0.90, 1.06, 1.20), vec3(0.76, 0.89, 1.08), f.scene.z), vec3(0.64, 0.80, 0.98), f.scene.y) + vec3(0.0, 0.006, 0.020) * (1.0 - f.scene.y) * (1.0 - f.scene.z);
}

void main() {
    float dim = f.pose.z;
    int scene = int(f.scene.x);
    const int DEEP = 10; // Deep: black water, where red means "needs you" alone and nothing stands below him
    if (scene == DEEP && mirrored > 0.5) discard;
    if (kind == GROUND) {
        vec2 p = at.xz;
        float inside = smoothstep(1.0, 0.55, length(p / vec2(1.9, 1.0)));
        float dark = contact_shadow(p, ink.w) * inside;
        vec3 back = vec3(0.0);
        if (scene == SIGNAL) {
            // No disc and no ring: here and there a speck of the field's own light near him, each its own size and
            // strength. Only his feet shade the field.
            // Round on the screen though the floor is seen nearly edge on: measured in pixels, not along the floor.
            vec2 scale = vec2(4.5, 2.0), q = p * scale;
            q.x += 0.5 * floor(q.y);
            vec2 id = floor(q);
            float a = hash(id), b = hash(id + 17.0);
            vec2 off = (fract(q) - 0.5 - 0.4 * vec2(a - 0.5, b - 0.5)) / scale;
            vec2 px = max(vec2(abs(dFdx(p.x)), abs(dFdy(p.y))), vec2(1e-5));
            float far = length(off / px) * px.x;
            float speck = 1.0 - smoothstep(0.008, 0.022 + 0.022 * b, far);
            float near = exp(-dot(p * vec2(0.75, 1.1), p * vec2(0.75, 1.1)));
            back = vec3(0.07, 0.60, 0.36) * speck * near * (0.15 + 0.85 * a * a) * 0.7 * (1.0 - 0.6 * dim);
            vec2 foot = vec2(abs(p.x) - 0.40, (p.y - 0.14) * 0.8);
            dark = 0.5 * exp(-dot(foot, foot) * 14.0) * clamp(1.0 - 8.0 * f.size.w, 0.0, 1.0);
            if (ink.w > 0.5) dark = 0.5 * contact_shadow(p, ink.w);
            if (ink.w > 0.5 && ink.w < 1.5) back += ink.rgb * exp(-dot(p * vec2(1.2, 2.0), p * vec2(1.2, 2.0)));
        } else if (ink.w > 0.5) {
            // Gimbal's pool of light; Oxide gives none.
            back = ink.rgb * exp(-dot(p * vec2(1.2, 2.0), p * vec2(1.2, 2.0)));
            if (ink.w < 1.5) dark *= 0.6;
        } else {
            back = (scene == DEEP ? 0.0 : 1.0) * vec3(0.07, 0.003, 0.002) * exp(-dot(p * vec2(1.3, 2.1), p * vec2(1.3, 2.1))) * (1.0 - 0.7 * f.scene.y);
        }
        vec3 lit = srgb(back) * inside;
        if (dark < 0.006 && lit.g + lit.r < 0.008) discard;
        colour = vec4(lit, dark);
        return;
    }
    if (kind == KNOLL) {
        vec3 n = normalize(normal);
        vec2 q = vec2(at.x + 0.3 * at.z, at.y * 1.3 - 0.6 * at.z);
        mat2 swirl = mat2(0.80, 0.60, -0.60, 0.80);
        float broad = noise(swirl * q * 2.6), fine = noise(swirl * q * 11.0), grit = noise(swirl * q * 31.0);
        // Grass as on the hill beside it: clumps, and blades that stand up as short sharp strokes with dark between.
        vec2 up = vec2(at.x + 0.35 * at.z, at.y - 0.8 * at.z);
        float blade = noise(vec2(up.x * 42.0 + 1.2 * fine + 3.0 * up.y, up.y * 24.0));
        float tuft = noise(swirl * up * vec2(17.0, 11.0) + 4.0);
        float sharp = smoothstep(0.36, 0.66, blade);
        // Grey-brown stone with dark seams breaks through in a few places.
        vec3 high = vec3(f.left.w, f.right.w, f.sky.w);
        float seam = 1.0 - smoothstep(0.0, 0.07, abs(noise(q * vec2(2.2, 3.4) + 3.0) - 0.5));
        vec3 stone = high * (0.25 + 0.55 * broad + 0.45 * fine) * (0.8 + 0.4 * grit) * (1.0 - 0.25 * seam);
        float bare = smoothstep(0.69, 0.75, noise(swirl * q * 2.3 + 11.0) + 0.14 * (grit - 0.5) + 0.08 * (blade - 0.5));
        bare *= smoothstep(-0.9, -0.3, at.y);
        vec3 grass = f.right.rgb * mix(vec3(0.70, 0.78, 0.8), vec3(1.45, 1.22, 0.9), broad * 0.3 + fine * 0.5);
        // Fine clumps and grain, as on the hill beside it, with only a little of any broad patch.
        grass *= (0.22 + 0.30 * tuft + 0.26 * sharp + 0.46 * fine + 0.50 * grit + 0.16 * smoothstep(0.25, 0.75, broad)) * 0.78;
        vec3 base = mix(grass, stone, bare);
        n = normalize(n + 0.50 * vec3(fine - 0.5, tuft - 0.5, grit - 0.5));
        float lit = ground_sun(0.08 - at.y + 0.22 * (broad - 0.5) + 0.35 * max(at.x - 0.35, 0.0) * -1.0);
        vec3 c = ground_tone(base * ground_light(n, lit), lit) * (0.70 + 0.30 * smoothstep(-1.4, -0.15, at.y));
        c *= 1.0 - 0.80 * contact_shadow(at.xz * vec2(0.85, 0.8), ink.w) * smoothstep(-0.55, -0.15, at.y);
        // Opaque to its foot, which is below the window.
        colour = vec4(ground_air(as_land(c)) + (grit - 0.5) / 255.0, 1.0);
        return;
    }
    if (kind == TUFT) {
        if (any(greaterThan(abs(strip - round(strip)), vec2(0.001)))) discard; // between two blades
        float shade = hash(strip + 3.0);
        vec3 base = f.right.rgb * mix(vec3(0.55, 0.70, 0.8), vec3(0.95, 0.94, 0.78), shade) * (0.40 + 0.50 * open_sky);
        float lit = ground_sun(0.08 - at.y);
        vec3 c = ground_tone(base * ground_light(normalize(normal), lit), lit);
        if (strip.y < -0.5) c *= vec3(0.34, 0.40, 0.42); // a tree on the rim, dark as those on the hills
        colour = vec4(ground_air(as_land(c)), 1.0);
        return;
    }
    vec3 n = normalize(normal);
    if (kind == DISC) { // light only: nothing is covered
        if (mirrored > 0.5) discard;
        float fall = 1.0 - strip.x;
        colour = vec4(srgb(ink.rgb * fall * fall * fall) * (1.0 - 0.5 * dim), 0.0);
        return;
    }
    if (ink.w > 1.5) { // gives its own light
        float a = mirrored > 0.5 ? 0.42 * exp(at.y * 1.5) * smoothstep(-0.36, -0.06, at.y) : 1.0; // no brighter in the floor than the rest of him
        colour = vec4(encode(ink.rgb * (0.75 + 0.25 * n.z)) * (1.0 - 0.3 * dim) * a, a);
        return;
    }
    vec3 base = ink.rgb;
    if (kind == SHELL) {
        // Dark freckles of rust on the top of the shell, and a mottle over all of it.
        float spot = smoothstep(0.66, 0.74, noise(strip * 9.0 + 3.0)) * smoothstep(0.15, 0.55, strip.y);
        base *= (0.86 + 0.28 * noise(strip * 17.0)) * (1.0 - 0.55 * spot);
    }
    // In Deep his soft skin is matte and finely grained, with a few pale flecks, as anything living down there.
    bool skin = scene == DEEP && ink.w <= 0.55 && ink.r > 4.0 * ink.g;
    if (skin) {
        vec2 q = at.xy * 34.0 + at.z * vec2(19.0, 27.0);
        base *= 0.84 + 0.22 * noise(q * 0.5) + 0.18 * noise(q * 1.3);
    }
    // Oxide's shell and limbs, known by their gloss: they take no warm light back from below at night.
    bool rust = abs(ink.w - 0.2) < 0.005;
    float warm = rust ? 1.0 - f.scene.y : 1.0;
    float sky_open = kind == CAP ? 1.0 : open_sky;
    float wrap = clamp((dot(n, f.key.xyz) + 0.30) / 1.30, 0.0, 1.0);
    wrap *= wrap;
    vec3 light = f.key_colour.rgb * wrap
        + mix(f.ground.rgb, f.sky.rgb, 0.5 + 0.5 * n.y) * 0.75
        + f.ground.rgb * max(-n.y, 0.0) * 1.3 * warm; // the light from below
    // Close to the floor less of the sky gets in.
    float open = clamp(sky_open, 0.0, 1.4) * (0.55 + 0.45 * smoothstep(0.05, 0.85, at.y));
    vec3 c = base * light * open;
    // Soft things let a little light through where it turns away: warmer and redder there.
    c += base * vec3(0.34, 0.035, 0.012) * (1.0 - wrap) * open * (0.35 + 0.65 * min(f.key_colour.r, 1.0)) * warm;
    // A low sun lays its own colour on the side it reaches, over the red, and the sky cools the other.
    // As on the hills, the side towards it turns its colour and the side away turns the sky's.
    float low = f.scene.z;
    c *= mix(vec3(1.0), mix(vec3(0.42, 0.55, 1.15), vec3(1.12, 1.0, 0.9), wrap), low);
    c += (f.key_colour.rgb * 0.13 * wrap * wrap * wrap + f.sky.rgb * 0.17 * (1.0 - wrap)) * low * open;
    // The keys' mint light, on the underside of his front and his arms only.
    if (ink.w < 0.55) c += vec3(0.001, 0.024, 0.015) * f.ground.w * max(n.z - n.y, 0.0) * (1.0 - smoothstep(0.45, 1.2, at.y));
    float edge = 1.0 - clamp(n.z, 0.0, 1.0);
    float behind = clamp(dot(n, f.rim.xyz) * 0.9 + 0.35, 0.0, 1.0);
    if (rust && scene == SIGNAL) c += vec3(0.012, 0.052, 0.095) * edge * edge * edge * f.scene.y;
    c += f.rim_colour.rgb * (base * 1.6 + 0.045) * edge * edge * behind * 1.15;
    // Coloured streaks on his sides, stronger low on the green side.
    float l = max(-n.x, 0.0), r = max(n.x, 0.0);
    // In the land these two carry the ground's light (see pet_light.blood), so there are no streaks there.
    if (scene != LAND) c += (f.left.rgb * l * l * l + f.right.rgb * r * r * r * clamp(0.6 - n.y, 0.0, 1.0)) * (base * 1.3 + 0.025);
    vec3 half_way = normalize(f.key.xyz + vec3(0.0, 0.0, 1.0));
    float shine = max(dot(n, half_way), 0.0);
    if (ink.w > 0.55) { // glossy: beads and glass, with one small catchlight that never leaves them
        float catches = max(dot(n, vec3(-0.40, 0.52, 0.755)), 0.0);
        c += (f.key_colour.rgb * pow(shine, 90.0) * 0.5 + pow(catches, 160.0) * 1.6 + f.sky.rgb * edge * 0.5) * ink.w;
    } else {
        float s2 = shine * shine, s8 = s2 * s2 * s2 * s2;
        c += f.key_colour.rgb * s8 * s8 * s2 * s2 * (skin ? 0.0 : 0.22) * ink.w; // broad and faint
    }
    // The arcs carry a little light of their own, most along their outer edge.
    if (kind == ARC) c += base * (0.14 + 0.9 * pow(1.0 - clamp(n.z, 0.0, 1.0), 3.0)); // the arcs carry a little light of their own
    // Never orange or amber on him or a prop. The dusk sun is both, so only his reds (his skin, the hat, his cheeks) take
    // it as it is: elsewhere blue keeps up with it, which leaves a rose, and on white so does green, which leaves cream.
    if (ink.r <= 4.0 * ink.g) {
        float white = smoothstep(0.5, 0.7, min(ink.r, min(ink.g, ink.b)));
        c.g = mix(c.g, max(c.g, 0.86 * c.r), white);
        c.b = max(c.b, 0.95 * min(c.r, c.g));
    }
    if (skin) { // the flecks: small round dots, one in a few of the cells of a fine lattice through him
        vec3 cell = floor(at * 15.0), off = fract(at * 15.0) - 0.5;
        float one = hash(cell.xy + cell.z * 37.0);
        c += vec3(0.30, 0.34, 0.38) * step(0.86, one) * smoothstep(0.24, 0.08, length(off)) * (0.15 + wrap);
    }
    vec3 done = encode(c);
    if (rust) {
        // Orange means "needs you". Whatever the light, his green stays near his blue, which holds the hue under 12
        // degrees: red-brown, never orange. At night the colour mostly leaves him, as it does the land.
        done.g = min(done.g, done.b + 0.18 * max(done.r - done.b, 0.0));
        done = mix(done, vec3(dot(done, vec3(0.30, 0.55, 0.15))), 0.30 * f.scene.y);
        done *= 1.0 + 0.65 * f.scene.y; // without the warm light from below he would be lost on a black field
    }
    // Offline: the colour goes out of him, quietly.
    done = mix(done, vec3(dot(done, vec3(0.30, 0.55, 0.15))), 0.6 * dim) * (1.0 - 0.3 * dim);
    float alpha = 1.0;
    if (mirrored > 0.5) { // the floor's soft, fading likeness of him, over before the page marks
        alpha = 0.42 * exp(at.y * 1.5) * smoothstep(-0.36, -0.06, at.y);
        if (alpha < 0.004) discard;
    }
    else if (kind == CAP) alpha = smoothstep(0.0, 0.05, open_sky); // snow thins out onto him
    else if (scene == SIGNAL) alpha = smoothstep(-0.02, 0.22, at.y + 0.05 * sin(at.x * 17.0) * sin(at.z * 13.0)); // feet in the dots
    colour = vec4(done * alpha, alpha);
}
