#version 450
#extension GL_GOOGLE_include_directive : require
#include "mech.glsl"
// Gun-dark cast iron and worn brass under the scene's own light, with a studio's soft reflections. Premultiplied.
layout(location = 0) in vec3 normal;
layout(location = 1) in vec3 object;
layout(location = 2) in vec3 posed;
layout(location = 3) in float edge;
layout(location = 4) flat in int mat;
layout(location = 0) out vec4 colour;

float hash(vec3 p) {
    p = fract(p * 0.1031);
    p += dot(p, p.zyx + 31.32);
    return fract((p.x + p.y) * p.z);
}
float noise(vec3 p) {
    vec3 i = floor(p), t = fract(p);
    t = t * t * (3.0 - 2.0 * t);
    return mix(mix(mix(hash(i), hash(i + vec3(1, 0, 0)), t.x), mix(hash(i + vec3(0, 1, 0)), hash(i + vec3(1, 1, 0)), t.x), t.y),
        mix(mix(hash(i + vec3(0, 0, 1)), hash(i + vec3(1, 0, 1)), t.x), mix(hash(i + vec3(0, 1, 1)), hash(i + 1.0), t.x), t.y), t.z);
}

// Thin bright scratches: short dashes along a few directions, each in its own cell.
float scratches(vec3 p) {
    float most = 0.0;
    for (int i = 0; i < 3; i++) {
        float a = 0.6 + 2.1 * float(i);
        vec3 q = vec3(cos(a) * p.x - sin(a) * p.y, sin(a) * p.x + cos(a) * p.y, p.z + float(i) * 3.7);
        q *= vec3(5.0, 55.0, 7.0);
        vec3 cell = floor(q);
        float line = 1.0 - smoothstep(0.05, 0.22, abs(fract(q.y) - 0.5));
        most = max(most, line * step(0.965, hash(cell)) * smoothstep(0.0, 0.3, fract(q.x)) * (1.0 - smoothstep(0.5, 1.0, fract(q.x))));
    }
    return most;
}

// What a mirror would see: the room above, the floor below, and a soft box where the key is.
// The floor's light, mostly greyed: the pet's red floor would paint the whole lower ball.
vec3 below() { return mix(f.ground.rgb, vec3(dot(f.ground.rgb, vec3(0.30, 0.55, 0.15))), 0.8); }
vec3 room(vec3 r, float rough) {
    float up = smoothstep(-0.35 - rough, 0.45 + rough, r.y);
    vec3 c = mix(below() * 0.9, f.sky.rgb * 1.5, up);
    float box = pow(max(dot(r, f.key.xyz), 0.0), mix(60.0, 6.0, rough));
    c += f.key_colour.rgb * box * mix(1.6, 0.45, rough);
    c += f.rim_colour.rgb * pow(max(dot(r, f.rim.xyz), 0.0), mix(20.0, 3.0, rough)) * 0.8;
    c += f.left.rgb * pow(max(-r.x, 0.0), 4.0) * 0.4 + f.right.rgb * pow(max(r.x, 0.0), 4.0) * 0.4;
    return c;
}

vec3 encode(vec3 c) {
    float most = max(c.r, max(c.g, c.b));
    c *= 1.0 / (1.0 + 0.22 * most);
    c = clamp(c * 1.06, 0.0, 1.0);
    c = mix(12.92 * c, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
    float grain = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
    return c + (grain - 0.5) / 255.0;
}

void main() {
    float dim = 1.0 - 0.45 * f.pose.z;
    if (mat == SHADOW) {
        // `edge` is 0 in its middle, 1 at its rim.
        float a = (1.0 - smoothstep(0.0, 1.0, edge)) * (0.45 + 0.35 * (1.0 - smoothstep(0.1, 0.6, edge)));
        colour = vec4(vec3(0.02, 0.012, 0.008) * a, a);
        return;
    }
    vec3 n = normalize(normal);
    vec3 view = vec3(0.0, 0.1197, 0.9928);
    float facing = dot(n, view);
    // The hole in the body, where the porthole sits; and no far side of the body is seen through it.
    if (mat == BODY) {
        vec2 off = vec2(object.x, object.y - PORT.y - 0.02);
        if (object.z > 0.0 && length(off) < HOLE) discard;
        if (facing < -0.15) discard;
    }
    float nv = max(facing, 0.0);
    vec3 r = reflect(-view, n);
    if (mat == GLASS) {
        // A dome: nearly clear in the middle, brown and darker at the rim, with the softbox caught high on the left.
        float rimward = clamp(edge, 0.0, 1.0);
        float shade = 0.06 + 0.62 * pow(rimward, 3.0);
        float fres = 0.04 + 0.96 * pow(1.0 - nv, 5.0);
        vec2 at = vec2(object.x, object.y - PORT.y);
        vec2 q = at - vec2(-0.31, 0.37);
        q = vec2(0.80 * q.x + 0.60 * q.y, -0.60 * q.x + 0.80 * q.y);
        float shine = (1.0 - smoothstep(0.75, 1.25, length(q / vec2(0.21, 0.085)))) * 0.62;
        shine += (1.0 - smoothstep(0.0, 1.0, length((at - vec2(-0.47, 0.17)) / vec2(0.035, 0.05)))) * 0.45;
        shine += pow(rimward, 8.0) * (1.0 - smoothstep(-0.6, 0.1, at.y)) * 0.10;
        vec3 tint = vec3(0.055, 0.022, 0.012) * dim;
        vec3 glint = vec3(shine) * (0.45 + 0.55 * dim) + room(r, 0.1) * fres * 0.25;
        float a = clamp(shade + shine, 0.0, 1.0);
        colour = vec4(encode(tint) * shade + glint, a);
        return;
    }
    if (mat == CAVITY) {
        float d = length(vec2(object.x, object.y - PORT.y)) / 0.85;
        vec3 c = mix(vec3(0.075, 0.028, 0.016), vec3(0.018, 0.010, 0.008), smoothstep(0.1, 1.0, d));
        c *= 0.8 + 0.4 * noise(object * 9.0);
        colour = vec4(encode(c * dim), 1.0);
        return;
    }

    float blotch = noise(object * 2.3) * 0.65 + noise(object * 7.0) * 0.35;
    float pits = noise(object * 38.0);
    float scratch = scratches(object);
    vec3 albedo, f0;
    float rough, metal;
    if (mat == BODY || mat == IRON || mat == BRASS) {
        vec3 iron = vec3(0.024, 0.0232, 0.023) * (0.75 + 0.55 * blotch) * (0.9 + 0.2 * pits);
        vec3 brass = vec3(0.38, 0.30, 0.18) * (0.8 + 0.4 * blotch);
        // Wear shows the brass at edges, broken by the blotches.
        float wear = mat == BRASS ? 0.72 + 0.28 * smoothstep(0.2, 0.9, edge + (noise(object * 11.0) - 0.5) * 0.6) : smoothstep(0.54, 0.92, edge + (noise(object * 19.0) - 0.5) * 0.55);
        float tarnish = mat == BRASS ? smoothstep(0.32, 0.75, noise(object * 5.0) * 0.6 + noise(object * 23.0) * 0.4) * (1.0 - 0.8 * edge) : 0.0;
        brass = mix(brass, vec3(0.07, 0.055, 0.038), tarnish * 0.35);
        // Seams in the cast body: a dark groove with a worn lip under it.
        if (mat == BODY) {
            float lift = 0.10 * object.x * object.x;
            float lines[3] = float[](3.16 - 2.0 * lift, 2.16 + 0.5 * lift, 1.00 + lift);
            for (int i = 0; i < 3; i++) {
                if (i == 0 && abs(object.x) > 1.0) continue;
                float d = object.y - lines[i];
                iron *= 1.0 - 0.75 * (1.0 - smoothstep(0.008, 0.020, abs(d)));
                wear = max(wear, (1.0 - smoothstep(0.004, 0.014, abs(d + 0.028))) * smoothstep(0.25, 0.7, blotch) * 0.8);
            }
        }
        float line = scratch * (mat == BRASS ? 0.25 : 0.8);
        albedo = mix(iron, brass * 0.22, wear);
        f0 = mix(vec3(0.058, 0.056, 0.055), brass, wear) + line * vec3(0.10, 0.085, 0.065);
        rough = mix(0.50, 0.30, wear) + 0.18 * (blotch - 0.5) + 0.08 * (pits - 0.5);
        metal = mix(0.5, 0.95, wear);
    } else {
        metal = 0.0; rough = 0.45; f0 = vec3(0.04);
        if (mat == CREAM) albedo = vec3(0.62, 0.55, 0.42);
        else if (mat == RED) albedo = vec3(0.34, 0.025, 0.02);
        else if (mat == PAPER) albedo = vec3(0.55, 0.50, 0.40);
        else if (mat == ALLOY) { albedo = vec3(0.16); f0 = vec3(0.35); metal = 0.7; rough = 0.35; }
        else if (mat == WOOD) albedo = vec3(0.26, 0.12, 0.045) * (0.8 + 0.4 * noise(object * vec3(2.0, 30.0, 14.0)));
        else if (mat == SKIN) { albedo = f.misc.yzw; rough = 0.55; }
        else albedo = vec3(0.012, 0.016, 0.02);
        albedo *= 0.92 + 0.16 * blotch;
    }
    // Corners between the parts and the ground are darker.
    float open = 0.55 + 0.45 * smoothstep(0.0, 0.9, posed.y);
    float wrap = clamp((dot(n, f.key.xyz) + 0.25) / 1.25, 0.0, 1.0);
    vec3 diffuse = albedo * (f.key_colour.rgb * wrap + mix(below(), f.sky.rgb, n.y * 0.5 + 0.5) * open);
    vec3 h = normalize(f.key.xyz + view);
    float a2 = rough * rough * rough * rough;
    float nh = max(dot(n, h), 0.0);
    float lobe = a2 / max(3.14159 * pow(nh * nh * (a2 - 1.0) + 1.0, 2.0), 1e-4);
    vec3 fres = f0 + (max(vec3(1.0 - rough), f0) - f0) * pow(1.0 - nv, 5.0) * 0.6;
    vec3 c = diffuse * (1.0 - 0.6 * metal) + fres * (room(r, rough) * open + f.key_colour.rgb * min(lobe, 8.0) * wrap * 0.3);
    // The light behind him draws his edge.
    c += f.rim_colour.rgb * pow(1.0 - nv, 3.0) * max(dot(n, f.rim.xyz), 0.0) * 0.5 * (f0 + 0.1);
    c *= dim;
    // The red core lamp, and what it throws on the metal round it.
    float lamp = f.misc.x;
    vec3 red = vec3(1.0, 0.035, 0.008);
    if (mat == LAMP) {
        float core = 1.0 - clamp(edge, 0.0, 1.0);
        c = red * (0.06 + lamp * (0.55 + 1.9 * core * core)) + vec3(1.0, 0.40, 0.08) * lamp * pow(core, 6.0) * 1.1
            + room(r, 0.05) * 0.06;
    } else {
        vec3 to = vec3(0.0, 1.11, 1.58) - object;
        float d2 = dot(to, to);
        c += red * lamp * 0.012 / (0.04 + d2 * d2 * 6.0) * step(d2, 0.5);
    }
    colour = vec4(encode(c), 1.0);
}
