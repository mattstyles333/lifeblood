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

// How dark the floor is at `p` under him: a soft pool, and the hard touch of each foot.
float contact_shadow(vec2 p) {
    float lift = f.size.w;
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

// The glass ball, from the sheet pet.vert laid: `normal` is its centre and radius, `strip.x` how the liquid lies.
// Premultiplied: what is clear lets the look's own ground through.
vec4 glass_ball() {
    float r = normal.z;
    vec2 q = (at.xy - normal.xy) / r;
    float d = length(q), edge = fwidth(d), in_ball = 1.0 - smoothstep(1.0 - edge, 1.0 + edge, d);
    // Its shade on the floor, fainter the higher it is, with a little red thrown down through the blood.
    vec2 on = vec2((at.x - normal.x) / (1.25 * r), at.y / (0.28 * r));
    float shade = exp(-2.2 * dot(on, on)) * 0.55 / (1.0 + 1.2 * max(normal.y / r - 1.0, 0.0));
    vec4 under = vec4(vec3(0.05, 0.0, 0.0) * shade, shade);
    if (in_ball <= 0.0) return under;
    vec3 n = vec3(q, sqrt(max(1.0 - d * d, 0.0)));
    float rim = pow(1.0 - n.z, 2.0);
    // The window high on the left, and a small answer low on the right.
    float high = smoothstep(0.93, 0.985, dot(n, normalize(vec3(-0.45, 0.6, 0.66))));
    float back = smoothstep(0.86, 1.0, dot(n, normalize(vec3(0.5, -0.55, 0.45))));
    vec2 up = vec2(-sin(strip.x), cos(strip.x));
    float above = dot(q, up) + 0.18;
    float wet = 1.0 - smoothstep(-edge, edge, above);
    vec3 blood = mix(vec3(0.16, 0.0, 0.004), vec3(0.58, 0.015, 0.02), n.z * 0.6 + 0.4 * back);
    float surface = (1.0 - smoothstep(0.0, 0.07, abs(above))) * smoothstep(1.0, 0.85, d);
    vec3 c = blood * wet * 0.92;
    float alpha = wet * 0.92;
    c += vec3(0.55, 0.62, 0.72) * rim * 0.55;
    alpha += (1.0 - alpha) * rim * 0.45;
    c += vec3(0.75, 0.12, 0.10) * surface * 0.8;
    c += vec3(high * 0.9) + vec3(0.25, 0.28, 0.32) * back * (1.0 - wet);
    alpha = max(alpha, max(high * 0.9, 0.06));
    return mix(under, vec4(c, alpha), in_ball);
}

void main() {
    float dim = f.pose.z;
    const int BALL = 11;
    if (kind == BALL) {
        vec4 ball = glass_ball() * (mirrored > 0.5 ? 0.3 * smoothstep(-0.7, -0.05, at.y) : 1.0);
        if (ball.a < 0.004) discard;
        colour = ball;
        return;
    }
    int scene = int(f.scene.x);
    const int DEEP = 10; // Deep: black water, where red means "needs you" alone and nothing stands below him
    const int JUNGLE = 13; // Jungle: matt on the moss
    if ((scene == DEEP || scene == JUNGLE) && mirrored > 0.5) discard;
    const int WATCH = 7; // Clockwork: he stands on a screw, which gives back only a dim, short likeness of him
    if (kind == GROUND) {
        vec2 p = at.xz;
        float inside = smoothstep(1.0, 0.55, length(p / vec2(1.9, 1.0)));
        float dark = contact_shadow(p) * inside;
        if (f.toy[0].x > 0.0) dark /= 1.0 + 0.9 * max(f.toy[0].z, 0.0); // fainter the higher he is held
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
            back = vec3(0.07, 0.60, 0.36) * speck * near * (0.15 + 0.85 * a * a) * 0.45 * (1.0 - 0.6 * dim);
            vec2 foot = vec2(abs(p.x) - 0.40, (p.y - 0.14) * 0.8);
            dark = 0.5 * exp(-dot(foot, foot) * 14.0) * clamp(1.0 - 8.0 * f.size.w, 0.0, 1.0);
        } else if (scene == WATCH) {
            // the shadow he casts on the screw, away from the lamp: red here means "needs you"
            dark = min(1.7 * dark + 0.8 * contact_shadow(p - vec2(0.35, 0.0)), 0.9);
        } else if (scene == 8) {
            // Inside (kind 8): red is the board's needs-you colour, so only a plain shadow and a faint warm bounce.
            back = vec3(0.010, 0.006, 0.002) * exp(-dot(p * vec2(1.3, 2.1), p * vec2(1.3, 2.1))) * (1.0 - 0.7 * f.scene.y);
        } else if (scene == JUNGLE) {
            // a soft contact shadow in the moss, and the moss's faint green given back
            dark = min(1.15 * dark, 0.92);
            back = vec3(0.001, 0.006, 0.001) * exp(-dot(p * vec2(1.1, 1.8), p * vec2(1.1, 1.8))) * (1.0 - 0.7 * f.scene.y);
        } else if (scene == 12) {
            // Desert: matt on the sand, no glow of his own; desert_0.frag lays his long shadow.
            back = vec3(0.0);
        } else {
            back = (scene == DEEP || scene == 15 ? 0.0 : 1.0) * vec3(0.045, 0.002, 0.0013) * exp(-dot(p * vec2(1.3, 2.1), p * vec2(1.3, 2.1))) * (1.0 - 0.7 * f.scene.y);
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
        c *= 1.0 - 0.80 * contact_shadow(at.xz * vec2(0.85, 0.8)) * smoothstep(-0.55, -0.15, at.y);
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
    if (ink.w > 1.5) { // gives its own light
        float a = mirrored > 0.5 ? 0.42 * exp(at.y * 1.5) * smoothstep(-0.36, -0.06, at.y) : 1.0; // no brighter in the floor than the rest of him
        colour = vec4(encode(ink.rgb * (0.75 + 0.25 * n.z)) * (1.0 - 0.3 * dim) * a, a);
        return;
    }
    vec3 base = ink.rgb;
    // In Deep his soft skin is matte and finely grained, with a few pale flecks, as anything living down there.
    bool skin = scene == DEEP && ink.w <= 0.55 && ink.r > 4.0 * ink.g;
    if (skin) {
        vec2 q = at.xy * 34.0 + at.z * vec2(19.0, 27.0);
        base *= 0.84 + 0.22 * noise(q * 0.5) + 0.18 * noise(q * 1.3);
    }
    float sky_open = kind == CAP ? 1.0 : open_sky;
    float wrap = clamp((dot(n, f.key.xyz) + 0.30) / 1.30, 0.0, 1.0);
    wrap *= wrap;
    vec3 light = f.key_colour.rgb * wrap
        + mix(f.ground.rgb, f.sky.rgb, 0.5 + 0.5 * n.y) * 0.75
        + f.ground.rgb * max(-n.y, 0.0) * 1.3; // the light from below
    // Close to the floor less of the sky gets in.
    float open = clamp(sky_open, 0.0, 1.4) * (0.55 + 0.45 * smoothstep(0.05, 0.85, at.y));
    vec3 c = base * light * open;
    // Soft things let a little light through where it turns away: warmer and redder there.
    c += base * vec3(0.34, 0.035, 0.012) * (1.0 - wrap) * open * (0.35 + 0.65 * min(f.key_colour.r, 1.0));
    // A low sun lays its own colour on the side it reaches, over the red, and the sky cools the other.
    // As on the hills, the side towards it turns its colour and the side away turns the sky's.
    float low = f.scene.z;
    c *= mix(vec3(1.0), mix(vec3(0.42, 0.55, 1.15), vec3(1.12, 1.0, 0.9), wrap), low);
    c += (f.key_colour.rgb * 0.13 * wrap * wrap * wrap + f.sky.rgb * 0.17 * (1.0 - wrap)) * low * open;
    // The keys' mint light, on the underside of his front and his arms only.
    if (ink.w < 0.55) c += vec3(0.001, 0.024, 0.015) * f.ground.w * max(n.z - n.y, 0.0) * (1.0 - smoothstep(0.45, 1.2, at.y));
    float edge = 1.0 - clamp(n.z, 0.0, 1.0);
    float behind = clamp(dot(n, f.rim.xyz) * 0.9 + 0.35, 0.0, 1.0);
    c += f.rim_colour.rgb * (base * 1.6 + 0.045) * edge * edge * behind * 0.8;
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
    // Never orange or amber on him or a prop. The dusk sun is both, so only his reds (his skin, his cheeks) take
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
    if (scene == WATCH && ink.w <= 0.55) {
        // Matt, with a fine grain, under the plate's one lamp.
        float grain = noise(at.xy * 27.0 + at.z * 17.0) + noise(at.zy * 47.0 + at.x * 25.0) - 1.0;
        c *= 1.0 + 0.55 * grain;
        c *= 0.92;
    }
    const int ICE = 15; // Black ice: matt and deep red in every light, and his own shape faint in the ice
    if (scene == ICE && ink.w <= 0.55 && ink.r > 4.0 * ink.g)
        c = vec3(0.19, 0.006, 0.004) * (0.22 + 1.05 * wrap) * (0.55 + 0.45 * clamp(sky_open, 0.0, 1.0))
            * (0.92 + 0.16 * noise(at.xy * 29.0 + at.z * 13.0));
    // Jungle: his red stays deep and matt, with a little green thrown up from the moss.
    if (scene == JUNGLE && ink.r > 4.0 * ink.g)
        c = vec3(0.30, 0.0035, 0.006) * (0.16 + 0.62 * wrap + 0.2 * (0.5 + 0.5 * n.y)) * (0.5 + 0.5 * open) * (1.0 - 0.4 * f.scene.y)
            + vec3(0.001, 0.006, 0.001) * max(-n.y, 0.0) * (1.0 - 0.6 * f.scene.y);
    // Desert: his red stays deep and matt whatever the hour lays on the sand.
    if (scene == 12 && ink.r > 4.0 * ink.g) c = vec3(0.34, 0.0035, 0.006) * (0.22 + 0.55 * wrap + 0.25 * (0.5 + 0.5 * n.y)) * (0.5 + 0.5 * open);
    vec3 done = encode(c);
    // Offline: the colour goes out of him, quietly.
    done = mix(done, vec3(dot(done, vec3(0.30, 0.55, 0.15))), 0.6 * dim) * (1.0 - 0.3 * dim);
    float alpha = 1.0;
    if (mirrored > 0.5) { // the floor's soft, fading likeness of him, over before the page marks
        alpha = 0.42 * exp(at.y * 1.5) * smoothstep(-0.36, -0.06, at.y);
        // (on the watch: only what the screw under him is wide enough to hold)
        // on the ice: dim, and lost the farther it falls
        if (scene == 15) alpha = 0.85 * exp(at.y * 1.7) * (0.8 + 0.4 * noise(at.xy * vec2(9.0, 60.0)));
        if (scene == WATCH) alpha = 0.20 * smoothstep(-0.55, -0.02, at.y) * smoothstep(1.1, 0.5, abs(at.x));
        if (alpha < 0.004) discard;
    }
    else if (kind == CAP) alpha = smoothstep(0.0, 0.05, open_sky); // snow thins out onto him
    else if (scene == SIGNAL) alpha = smoothstep(-0.02, 0.22, at.y + 0.05 * sin(at.x * 17.0) * sin(at.z * 13.0)); // feet in the dots
    colour = vec4(done * alpha, alpha);
}
