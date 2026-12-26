#version 450
#extension GL_GOOGLE_include_directive : require
#include "deep.glsl"

layout(location = 0) in vec4 v_at;
layout(location = 1) in vec4 v_head;
layout(location = 2) in float v_part;
layout(location = 0) out vec4 colour;

vec3 rock() {
    vec3 p = v_at.xyz;
    vec3 n = normalize(v_head.xyz);
    vec3 w = abs(n) / (abs(n.x) + abs(n.y) + abs(n.z));
    vec4 g = grain(p.zy * 0.23) * w.x + grain(p.xz * 0.23) * w.y + grain(p.xy * 0.23) * w.z;
    vec4 fine = grain(p.zy * 0.9 + 0.3) * w.x + grain(p.xz * 0.9) * w.y + grain(p.xy * 0.9 + 0.7) * w.z;
    // Bumps from the grain.
    vec3 bent = normalize(n + 1.5 * (vec3(fine.g, fine.b, g.b) - 0.5) + 1.1 * (vec3(g.g, fine.a, fine.g) - 0.5));
    vec3 albedo = mix(vec3(0.075, 0.070, 0.062), vec3(0.20, 0.17, 0.13), smoothstep(0.35, 0.75, g.r * 0.6 + g.g * 0.4));
    albedo = mix(albedo, vec3(0.42, 0.24, 0.12), smoothstep(0.70, 0.82, g.b) * smoothstep(0.45, 0.7, g.r));
    albedo += smoothstep(0.84, 0.95, fine.b) * smoothstep(0.55, 0.75, g.a) * vec3(0.16, 0.17, 0.15);
    albedo *= 0.45 + 1.1 * fine.r * (0.5 + fine.a);
    float lit = pow(clamp(dot(bent, normalize(vec3(-0.25, 0.85, 0.5))), 0.0, 1.0), 1.3);

    float top = smoothstep(-1.9, 0.0, p.y);
    vec3 col = albedo * (lit * vec3(4.6, 4.7, 4.8) + 0.16) * (0.08 + 0.92 * top * top);
    // The pet's own soft shadow on the ledge.
    col *= 1.0 - 0.7 * exp(-dot(p.xz * vec2(1.6, 2.2), p.xz * vec2(1.6, 2.2))) * step(-0.3, p.y);
    return col * smoothstep(-1.9, -0.5, p.y);

}

void main() {
    if (v_part > 0.5) {
        colour = vec4(rock(), 1.0);
        return;
    }
    float u = v_at.x, s = v_at.y, rnd = v_at.z;
    float du = fwidth(u), ds = fwidth(s);
    // The shape: a blunt snout, a deep shoulder, a thin wrist and a deeply forked tail.
    float body = pow(max(sin(clamp(u / 0.93, 0.0, 1.0) * 2.95 + 0.10), 0.0), 0.72) * (1.0 - 0.22 * smoothstep(0.35, 0.8, u));
    body = mix(body, 0.16, smoothstep(0.66, 0.82, u));
    float tail = smoothstep(0.80, 1.0, u);
    float outer = u < 0.81 ? body : 0.16 + tail * 0.92;
    float inside = clamp((outer - abs(s)) / max(ds, 1e-4) + 0.5, 0.0, 1.0);
    float notch = (u - 0.855) / 0.145 * 0.80;
    if (u > 0.855) inside *= clamp((abs(s) - notch) / max(ds, 1e-4) + 0.5, 0.0, 1.0);
    inside *= clamp(u / max(du, 1e-4), 0.0, 1.0) * clamp((1.0 - u) / max(du, 1e-4), 0.0, 1.0);
    // Small fins on the back and belly.
    float fin = max(0.0, 1.0 - abs(u - 0.45) / 0.08) * 0.28;
    float fins = s > 0.0 ? clamp((body + fin - s) / max(ds, 1e-4) + 0.5, 0.0, 1.0) * 0.55 : 0.0;
    float cover = max(inside, fins * step(body, abs(s))) * v_head.w;
    if (cover < 0.02) discard;

    float nv = clamp(s / max(body, 0.2), -1.0, 1.0);
    vec2 heading = v_head.xy * vec2(1.0, -1.0), up = vec2(-heading.y, heading.x);
    if (up.y < 0.0) up = -up;
    // A round body, rolling a little and bent by its own wave.
    float roll = v_at.w * 0.55;
    float across = clamp(nv * 0.92 + roll * sqrt(max(1.0 - nv * nv, 0.0)), -1.0, 1.0);
    vec3 n = normalize(vec3(up * across - heading * v_head.z * 0.55, sqrt(max(1.0 - across * across, 0.0)) + 0.05));
    vec3 view = vec3(0.0, 0.0, 1.0);
    vec3 r = reflect(-view, n);
    // What a mirror sees down here: dim water below, the pale surface above.
    float sky = smoothstep(-0.55, 0.95, r.y);
    vec3 env = mix(vec3(0.03, 0.055, 0.07), vec3(0.78, 0.90, 0.95), sky * sky) + vec3(0.22, 0.26, 0.29);
    float glint = pow(max(dot(r, normalize(vec3(0.25, 0.60, 0.75))), 0.0), 18.0);
    float scales = 0.82 + 0.36 * grain(vec2(u * 0.55, s * 0.16) + rnd).a;
    vec3 col = env * scales * (0.70 + 0.65 * hash(rnd * 17.0)) + vec3(1.0, 1.05, 1.08) * glint * scales * 0.95;
    // The back is dark steel blue, with a sharp edge along the flank.
    float back = smoothstep(0.34, 0.62, nv);
    col = mix(col, vec3(0.015, 0.055, 0.072) + vec3(0.10, 0.19, 0.22) * pow(max(dot(n, SUN), 0.0), 6.0), back * 0.92);
    col += vec3(0.10, 0.22, 0.20) * exp(-pow((nv - 0.22) * 9.0, 2.0)) * 0.5;
    if (u > 0.80 || abs(s) > body) col = col * 0.45 + vec3(0.03, 0.05, 0.055);
    // Gill and eye.
    col *= 1.0 - 0.45 * exp(-pow((u - 0.215 - 0.04 * s * s) * 70.0, 2.0));
    float eye = length(vec2((u - 0.095) * 7.4, s - 0.18));
    col = mix(col, vec3(0.75, 0.78, 0.76), clamp((0.34 - eye) * 9.0, 0.0, 1.0));
    col = mix(col, vec3(0.005), clamp((0.21 - eye) * 11.0, 0.0, 1.0));
    colour = vec4(col * cover, cover);
}
