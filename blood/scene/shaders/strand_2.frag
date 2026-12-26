#version 450
#extension GL_GOOGLE_include_directive : require
#include "strand.glsl"
#include "strand_light.glsl"
#include "strand_digits.glsl"
#include "strand_shape.glsl"
// Deep red lacquer: the colour is in the depth of it, dark at the core and glowing where it is thin, under a hard clear
// coat that mirrors long studio lights.
layout(location = 0) in vec3 place;
layout(location = 1) in vec3 normal;
layout(location = 2) in vec4 skin;
layout(location = 0) out vec4 colour;

// A soft rectangle of light far away, seen in the coat.
float lamp(vec3 r, vec3 toward, vec3 up, vec2 half_, float soft, float blur) {
    vec3 c = normalize(toward);
    vec3 u = normalize(up - c * dot(up, c)), v = cross(c, u);
    float facing = dot(r, c);
    if (facing <= 0.1) return 0.0;
    vec2 q = vec2(dot(r, u), dot(r, v)) / facing;
    vec2 d = abs(q) - half_;
    float out_ = max(d.x, d.y);
    return 1.0 - smoothstep(-soft - blur, soft + blur, out_);
}

void main() {
    float t = TIME, s = skin.x, a = skin.y;
    vec3 n = normalize(normal);
    // It is liquid: the surface is never quite still or quite even. Folds run along it and twist as they go, and slow
    // streams move inside.
    float twist = a * 1.0 + 0.9 * sin(s * 3.3 - t * 0.22) + 0.35 * sin(s * 9.0 - t * 0.5 + a * 2.0);
    float fold = sin(twist * 3.0 + 0.8), fine = sin(twist * 7.0 - s * 5.0 + 1.9);
    float swell_ = sin(s * 23.0 - t * 0.9 + 1.6 * sin(a * 1.7 + s * 4.0));
    {
        vec2 acr = normalize(vec2(n.x, n.y) + vec2(1e-4));
        float amount = 0.17 * cos(twist * 3.0 + 0.8) + 0.025 * cos(twist * 7.0 - s * 5.0 + 1.9);
        n = normalize(n + vec3(acr * amount * (0.35 + 0.65 * n.z) + 0.030 * swell_ * vec2(-acr.y, acr.x), 0.0));
    }
    float nz = clamp(n.z, 0.0, 1.0);
    vec3 r = vec3(2.0 * nz * n.xy, 2.0 * nz * nz - 1.0);
    r = normalize(r + vec3(f.mood.zw * 0.28, 0.0));
    float blur = min(length(fwidth(r)) * 0.6, 0.25);

    // Body. Where the eye looks straight in, it sees deep into it; where it is thin, the page's light comes through red.
    vec3 key = normalize(vec3(-0.55, -0.55, 0.62));
    float wrap = clamp((dot(n, key) + 0.55) / 1.55, 0.0, 1.0);
    vec3 body = mix(vec3(0.115, 0.0004, 0.004), vec3(0.60, 0.0045, 0.008), wrap * wrap);
    float stream = 0.5 + 0.5 * sin(twist * 2.0 + s * 4.0 - t * 0.35);
    float core = smoothstep(0.25, 1.0, nz) * smoothstep(0.30, 0.95, stream);
    body = mix(body, vec3(0.150, 0.0006, 0.005), core * 0.65);
    body *= 1.0 + 0.10 * fold * fine;
    float edge = 1.0 - nz;
    float through = smoothstep(0.30, 0.80, edge) * (1.0 - smoothstep(0.86, 1.0, edge));
    float away = clamp(dot(n.xy, -key.xy) * 1.3 + 0.35, 0.0, 1.0);
    body += vec3(0.36, 0.004, 0.006) * through * away;
    body += vec3(0.16, 0.001, 0.002) * pow(1.0 - stream, 3.0) * nz;
    // Round him it takes his own darker red, so there is no line where one ends and the other begins.
    if (f.own[12].w == 1.0 && f.pet.w > 0.5) {
        float tall = f.pet.y * HIGH;
        vec2 him = vec2(0.5, f.pet.x * HIGH - 0.52 * tall);
        float near = (1.0 - smoothstep(0.45, 1.05, distance(place.xy, him) / tall)) * f.views.x;
        body = mix(body, body * vec3(0.72, 0.9, 1.0), near);
    }
    // A bright bead on its way down inside, one an agent: a lit heart and a soft red glow round it.
    for (int i = 0; i < f.kinds.length(); i++) {
        vec4 bead = bead_of(i);
        if (bead.z <= 0.0) continue;
        vec2 from = (place.xy - bead.xy + n.xy * 0.018) / bead.z;
        float d2 = dot(from, from);
        body = mix(body, vec3(1.0, 0.075, 0.040), exp(-d2 * 0.60) * 0.92 * bead.w);
        body += vec3(0.85, 0.40, 0.26) * exp(-d2 * 3.0) * bead.w;
    }

    // What shows through from behind: the figures, bent by the liquid, darkening it.
    float ink = ink_at(place.xy + n.xy * 0.014, PIXEL * 1.5 + 0.0015) * f.views.x;
    body = mix(body, body * 0.10 + vec3(0.006, 0.0, 0.0005), ink * 0.88);

    // The clear coat.
    float fresnel = 0.040 + 0.960 * pow(edge, 5.0);
    float main_ = lamp(r, vec3(-0.62, -0.42, 0.62), vec3(0.45, -0.85, 0.0), vec2(0.70, 0.085), 0.030, blur);
    float halo = lamp(r, vec3(-0.62, -0.42, 0.62), vec3(0.45, -0.85, 0.0), vec2(0.85, 0.20), 0.22, blur);
    float thin = lamp(r, vec3(-0.80, -0.50, 0.30), vec3(0.45, -0.85, 0.0), vec2(0.90, 0.020), 0.030, blur);
    float fill = lamp(r, vec3(0.78, -0.10, 0.55), vec3(0.2, 1.0, 0.0), vec2(0.60, 0.060), 0.070, blur);
    float roof = lamp(r, vec3(-0.15, -0.80, 0.52), vec3(1.0, 0.0, 0.0), vec2(0.55, 0.22), 0.30, blur);
    float page_ = smoothstep(0.05, 0.85, r.y) * (1.0 - smoothstep(0.35, 0.9, r.z));
    vec3 white = f.who.z == 4.0 ? vec3(0.86, 0.93, 1.0) : mix(vec3(1.0, 0.985, 0.97), vec3(1.0, 0.90, 0.74), f.who.w);
    // The long softbox is brightest at one end of its width and breaks up as the folds turn.
    float run = 0.55 + 0.45 * sin(s * 6.5 - t * 0.30 + 1.2 * sin(s * 2.1));
    float shine = main_ * (0.16 + 0.70 * run * run) + thin * 0.12 + fill * 0.11;
    vec3 c = body;
    c += vec3(0.52, 0.022, 0.026) * halo * (0.35 + 0.65 * run);
    c += vec3(0.55, 0.010, 0.014) * roof * (0.4 + 0.6 * edge) * 0.45;
    c += white * roof * fresnel * 0.9;
    c += vec3(0.70, 0.12, 0.10) * page_ * (0.04 + fresnel * 0.9);
    c = mix(c, white, clamp(shine, 0.0, 1.0) * (0.80 + 0.20 * edge));
    // A crisp edge: the white room, seen grazing.
    c += white * vec3(1.0, 0.22, 0.20) * pow(edge, 4.0) * 0.13;
    // The sharp glint of one small lamp.
    float glint = pow(max(dot(r, normalize(vec3(-0.35, -0.60, 0.72))), 0.0), mix(380.0, 110.0, blur * 3.0));
    c += white * glint * 0.95;
    c *= mix(1.0, 0.86, f.who.w);
    vec3 done = encode(c);
    done = mix(done, page_colour(), skin.w * 0.93);
    float grain = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
    colour = vec4(done + (grain - 0.5) / 255.0, 1.0);
}
