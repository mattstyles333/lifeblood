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
    vec3 bent = normalize(n + 1.2 * (vec3(fine.g, fine.b, g.b) - 0.5) + 0.6 * (vec3(g.g, g.r, fine.g) - 0.5));
    vec3 albedo = mix(vec3(0.075, 0.070, 0.062), vec3(0.20, 0.17, 0.13), smoothstep(0.35, 0.75, g.r * 0.6 + g.g * 0.4));
    albedo = mix(albedo, vec3(0.42, 0.24, 0.12), smoothstep(0.70, 0.82, g.b) * smoothstep(0.45, 0.7, g.r));
    albedo += smoothstep(0.84, 0.95, fine.b) * smoothstep(0.55, 0.75, g.a) * vec3(0.16, 0.17, 0.15);
    albedo = mix(albedo, vec3(0.075, 0.066, 0.055), 0.45) * (0.60 + 0.8 * fine.r);
    // Sponges and anemones: x, y of the ledge and how large.
    const vec3 GROWTH[5] = vec3[5](vec3(0.05, -0.55, 0.34), vec3(0.62, -0.92, 0.22), vec3(2.05, -0.25, 0.42),
        vec3(1.55, -1.05, 0.26), vec3(-0.55, -1.00, 0.24));
    for (int i = 0; i < 5; i++) {
        vec2 off = p.xy - GROWTH[i].xy;
        float a = atan(off.y, off.x);
        float d = length(off) / (GROWTH[i].z * (1.0 + 0.22 * sin(a * (i < 2 ? 13.0 : 5.0) + float(i)) + 0.3 * (g.a - 0.5)));
        if (d > 1.0 || n.z < 0.0) continue;
        vec3 flesh = i < 2 ? vec3(0.34, 0.09, 0.10) : i == 3 ? vec3(0.13, 0.08, 0.22) : vec3(0.36, 0.19, 0.05);
        float form = i < 2 ? 0.35 + 0.75 * (0.5 + 0.5 * sin(a * 13.0 + float(i))) * smoothstep(0.15, 0.7, d) + 0.5 * step(d, 0.2)
                           : 0.45 + 0.8 * smoothstep(0.45, 0.75, fine.g) * (1.0 - d * 0.5);
        albedo = mix(flesh * form, albedo, smoothstep(0.72, 1.0, d));
    }
    float lit = pow(clamp(dot(bent, normalize(vec3(-0.25, 0.85, 0.5))), 0.0, 1.0), 1.3);

    float top = smoothstep(-1.9, 0.0, p.y);
    vec3 col = albedo * (lit * vec3(4.6, 4.7, 4.8) + 0.16) * (0.08 + 0.92 * top * top);
    // The pet's own soft shadow on the ledge.
    // Wet: small sharp glints on the tops.
    col += vec3(0.35, 0.42, 0.48) * pow(clamp(dot(bent, normalize(vec3(-0.2, 0.55, 0.81))), 0.0, 1.0), 40.0) * top * smoothstep(0.35, 0.65, g.g);
    col *= 1.0 - 0.7 * exp(-dot(p.xz * vec2(1.6, 2.2), p.xz * vec2(1.6, 2.2))) * step(-0.3, p.y);
    return col * smoothstep(-1.9, -0.5, p.y);

}

void main() {
    if (v_part > 0.5) {
        colour = vec4(rock(), 1.0);
        return;
    }
    float u = v_at.x, rnd = v_at.z;
    float s = v_at.y - sin(v_head.z - u * 5.2) * u * u * 0.55;
    float du = fwidth(u), ds = fwidth(s);
    // A slim sardine: pointed snout, shallow shoulder, thin wrist, forked tail.
    float body = pow(max(sin(clamp(u / 0.90, 0.0, 1.0) * 2.90 + 0.12), 0.0), 0.80);
    body = mix(body, 0.14, smoothstep(0.64, 0.82, u));
    float tail = smoothstep(0.80, 1.0, u);
    float outer = u < 0.81 ? body : 0.14 + tail * 1.12;
    float inside = clamp((outer - abs(s)) / max(ds, 1e-4) + 0.5, 0.0, 1.0);
    if (u > 0.84) inside *= clamp((abs(s) - (u - 0.84) / 0.16 * 0.95) / max(ds, 1e-4) + 0.5, 0.0, 1.0);
    inside *= clamp(u / max(du, 1e-4), 0.0, 1.0) * clamp((1.0 - u) / max(du, 1e-4), 0.0, 1.0);
    float cover = inside * v_head.w;
    if (cover < 0.02) discard;

    float nv = clamp(s / max(body, 0.2), -1.0, 1.0);
    float roll = v_at.w;
    float flash = pow(max(roll, 0.0), 3.0);
    // Dark blue-green back, silver flank, pale belly.
    vec3 back = vec3(0.012, 0.085, 0.115) + vec3(0.02, 0.07, 0.08) * flash;
    vec3 flank = vec3(0.34, 0.44, 0.50) * (0.80 + 0.35 * hash(rnd * 17.0)) + vec3(0.60, 0.64, 0.64) * flash;
    vec3 belly = vec3(0.56, 0.60, 0.62) + vec3(0.25) * flash;
    float line = 0.16 + 0.34 * roll;
    vec3 col = mix(flank, belly, smoothstep(-0.25, -0.75, nv));
    col = mix(col, back, smoothstep(line - 0.12, line + 0.14, nv));
    col += vec3(0.10, 0.28, 0.22) * exp(-pow((nv - line + 0.14) * 8.0, 2.0)) * 0.5;
    col *= 0.62 + 0.38 * sqrt(max(1.0 - nv * nv * 0.85, 0.0));
    if (u > 0.80) col = vec3(0.14, 0.20, 0.23) * (1.0 + flash);
    col *= 1.0 - 0.35 * exp(-pow((u - 0.22 - 0.04 * s * s) * 60.0, 2.0));
    float eye = length(vec2((u - 0.10) * 8.0, s - 0.12));
    col = mix(col, vec3(0.80, 0.83, 0.80), clamp((0.52 - eye) * 6.0, 0.0, 1.0));
    col = mix(col, vec3(0.004), clamp((0.32 - eye) * 8.0, 0.0, 1.0));
    colour = vec4(col * cover, cover);
}
