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
vec3 srgb(vec3 c) { return mix(12.92 * c, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c)); }

// How dark the floor is at `p` under him: a soft pool, and the hard touch of each foot.
float contact_shadow(vec2 p) {
    float lift = f.size.w;
    float soft = exp(-dot(p * vec2(0.80, 1.25), p * vec2(0.80, 1.25))) / (1.0 + 2.5 * lift);
    vec2 foot = vec2(abs(p.x) - 0.40, (p.y - 0.14) * 0.8);
    return clamp(0.62 * soft + 0.60 * exp(-dot(foot, foot) * 22.0) * clamp(1.0 - 8.0 * lift, 0.0, 1.0), 0.0, 0.92);
}

void main() {
    float dim = f.pose.z;
    int scene = int(f.scene.x);
    if (kind == GROUND) {
        vec2 p = at.xz;
        if (scene == LAND) { colour = vec4(0.0); return; } // the knoll takes his shadow
        float inside = smoothstep(1.0, 0.6, length(p / vec2(2.5, 1.2)));
        float dark = contact_shadow(p) * inside;
        vec3 back;
        if (scene == SIGNAL) {
            // The field's own dots, pushed bright in a ring where he presses into it.
            vec2 cell = fract(p * vec2(5.0, 4.2) + vec2(0.0, 0.5 * floor(p.x * 5.0))) - 0.5;
            float ring = length(p * vec2(1.0, 1.35)) - 1.05;
            float dots = (1.0 - smoothstep(0.10, 0.24, length(cell))) * exp(-ring * ring * 7.0);
            back = vec3(0.10, 0.80, 0.44) * (dots * 0.75 + 0.018 * exp(-ring * ring * 3.0)) * (1.0 - 0.5 * dim);
        } else {
            back = vec3(0.09, 0.004, 0.003) * exp(-dot(p * vec2(0.7, 1.2), p * vec2(0.7, 1.2))) * (1.0 - 0.7 * f.scene.y);
        }
        colour = vec4(srgb(back) * inside, dark);
        return;
    }
    if (kind == KNOLL) {
        vec3 n = normalize(normal);
        vec2 q = vec2(at.x, at.z - 0.55 * at.y);
        mat2 swirl = mat2(0.80, 0.60, -0.60, 0.80);
        float broad = noise(swirl * q * 1.3), fine = noise(swirl * q * 6.0), blade = noise(q * vec2(34.0, 7.0));
        // The rock he stands on, its edge broken, with moss in its hollows.
        float edge = length(at.xz * vec2(0.85, 1.15)) + 0.10 * sin(5.0 * atan(at.z, at.x) + 1.0) + 0.16 * (fine - 0.5);
        float rock = 1.0 - smoothstep(1.02, 1.14, edge);
        float moss = smoothstep(0.50, 0.72, broad * 0.6 + fine * 0.4);
        vec3 grass = mix(vec3(0.028, 0.068, 0.012), vec3(0.105, 0.160, 0.028), broad) * (0.55 + 0.9 * blade);
        vec3 stone = vec3(0.140, 0.125, 0.105) * (0.62 + 0.45 * fine + 0.25 * noise(swirl * q * 17.0));
        vec3 base = mix(grass, mix(stone, grass * 0.9, moss * 0.8), rock);
        base *= 1.0 - 0.45 * smoothstep(1.0, 1.15, edge) * (1.0 - smoothstep(1.15, 1.5, edge)); // the dark under its lip
        vec3 light = f.key_colour.rgb * clamp(dot(n, f.key.xyz) * 0.8 + 0.2, 0.0, 1.0) + f.sky.rgb * 0.8;
        vec3 c = base * light;
        c += f.rim_colour.rgb * base * 1.5 * pow(1.0 - clamp(n.z, 0.0, 1.0), 3.0) * step(at.z, 0.3);
        c *= mix(1.0, 0.30, smoothstep(0.4, 4.2, -at.y)); // quiet under the dock
        c *= 1.0 - 0.85 * contact_shadow(at.xz * vec2(0.85, 0.8));
        colour = vec4(clamp(srgb(c), 0.0, 1.0) + (fine - 0.5) / 255.0, 1.0);
        return;
    }
    vec3 n = normalize(normal);
    if (ink.w > 1.5) { // gives its own light
        float a = mirrored > 0.5 ? 0.42 * exp(at.y * 1.5) : 1.0; // no brighter in the floor than the rest of him
        colour = vec4(encode(ink.rgb * (0.75 + 0.25 * n.z)) * (1.0 - 0.3 * dim) * a, a);
        return;
    }
    vec3 base = ink.rgb;
    float wrap = clamp((dot(n, f.key.xyz) + 0.30) / 1.30, 0.0, 1.0);
    wrap *= wrap;
    vec3 light = f.key_colour.rgb * wrap
        + mix(f.ground.rgb, f.sky.rgb, 0.5 + 0.5 * n.y) * 0.75
        + f.ground.rgb * max(-n.y, 0.0) * 1.3; // the light from below
    // Close to the floor less of the sky gets in.
    float open = clamp(open_sky, 0.0, 1.0) * (0.55 + 0.45 * smoothstep(0.05, 0.85, at.y));
    vec3 c = base * light * open;
    // Soft things let a little light through where it turns away: warmer and redder there.
    c += base * vec3(0.34, 0.035, 0.012) * (1.0 - wrap) * open * (0.35 + 0.65 * min(f.key_colour.r, 1.0));
    // A low sun lays its own colour on the side it reaches, over the red, and the sky cools the other.
    c += (f.key_colour.rgb * 0.085 * wrap * wrap + f.sky.rgb * 0.10 * (1.0 - wrap)) * f.scene.z * open;
    float edge = 1.0 - clamp(n.z, 0.0, 1.0);
    float behind = clamp(dot(n, f.rim.xyz) * 0.9 + 0.35, 0.0, 1.0);
    c += f.rim_colour.rgb * (base * 1.6 + 0.045) * edge * edge * behind * 1.15;
    // Coloured streaks on his sides, stronger low on the green side.
    float l = max(-n.x, 0.0), r = max(n.x, 0.0);
    c += (f.left.rgb * l * l * l + f.right.rgb * r * r * r * clamp(0.6 - n.y, 0.0, 1.0)) * (base * 1.3 + 0.025);
    vec3 half_way = normalize(f.key.xyz + vec3(0.0, 0.0, 1.0));
    float shine = max(dot(n, half_way), 0.0);
    if (ink.w > 0.55) { // glossy: beads and glass, with one small catchlight that never leaves them
        float catches = max(dot(n, vec3(-0.40, 0.52, 0.755)), 0.0);
        c += (f.key_colour.rgb * pow(shine, 90.0) * 0.5 + pow(catches, 160.0) * 1.6 + f.sky.rgb * edge * 0.5) * ink.w;
    } else {
        float s2 = shine * shine, s8 = s2 * s2 * s2 * s2;
        c += f.key_colour.rgb * s8 * s8 * s2 * s2 * 0.22 * ink.w; // broad and faint
    }
    vec3 done = encode(c);
    // Offline: the colour goes out of him, quietly.
    done = mix(done, vec3(dot(done, vec3(0.30, 0.55, 0.15))), 0.6 * dim) * (1.0 - 0.3 * dim);
    float alpha = 1.0;
    if (mirrored > 0.5) alpha = 0.42 * exp(at.y * 1.5); // the floor's soft, fading likeness of him
    else if (scene == SIGNAL) alpha = smoothstep(-0.02, 0.22, at.y + 0.05 * sin(at.x * 17.0) * sin(at.z * 13.0)); // feet in the dots
    colour = vec4(done * alpha, alpha);
}
