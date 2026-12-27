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
    // Gentle bumps from the grain: the large forms are the mesh's own.
    vec3 bent = normalize(n + 0.45 * (vec3(g.g, g.r, g.b) - 0.5) + 0.32 * (vec3(fine.g, fine.b, fine.r) - 0.5));
    // Lumps the size of his feet, from how the grain changes across the stone.
    vec2 at = p.xy * 0.27 + p.z * 0.13;
    float here = grain(at).g;
    bent = normalize(bent + vec3(here - grain(at + vec2(0.022, 0.0)).g, here - grain(at + vec2(0.0, 0.022)).g, 0.0) * 0.8);
    vec3 albedo = mix(vec3(0.028, 0.030, 0.033), vec3(0.135, 0.105, 0.070), smoothstep(0.38, 0.70, g.r * 0.5 + g.g * 0.5));
    // Pitted and crusted: dark holes, and pale lime on the tops.
    albedo *= (0.70 + 0.6 * fine.g) * (1.0 - 0.55 * smoothstep(0.62, 0.80, fine.b));
    albedo += vec3(0.075, 0.080, 0.070) * smoothstep(0.70, 0.86, fine.r) * smoothstep(0.45, 0.75, g.b);
    // Grains of shell and weed that catch the light.
    albedo += vec3(0.16, 0.14, 0.10) * smoothstep(0.80, 0.90, fine.a) * smoothstep(0.40, 0.70, g.r);
    // A few dull ochre crusts: nothing near him is red.
    const vec3 GROWTH[3] = vec3[3](vec3(0.62, -0.92, 0.22), vec3(2.05, -0.25, 0.36), vec3(-0.55, -1.00, 0.20));
    for (int i = 0; i < 3; i++) {
        vec2 off = p.xy - GROWTH[i].xy;
        float a = atan(off.y, off.x);
        float d = length(off) / (GROWTH[i].z * (1.0 + 0.18 * sin(a * 5.0 + float(i)) + 0.5 * (g.a - 0.5)));
        if (d > 1.0 || n.z < 0.0) continue;
        vec3 flesh = vec3(0.150, 0.098, 0.032) * (0.6 + 0.7 * fine.g);
        albedo = mix(flesh, albedo, smoothstep(0.45, 1.0, d));
    }
    float lit = pow(clamp(dot(bent, normalize(vec3(-0.25, 0.85, 0.5))), 0.0, 1.0), 1.3);

    float top = smoothstep(-1.9, 0.0, p.y);
    vec3 col = albedo * (lit * vec3(4.6, 4.7, 4.8) + 0.16) * (0.08 + 0.92 * top * top);
    // The pet's own soft shadow on the ledge.
    // Wet: small sharp glints on the tops.
    col += vec3(0.20, 0.25, 0.30) * pow(clamp(dot(bent, normalize(vec3(-0.2, 0.55, 0.81))), 0.0, 1.0), 24.0) * top * (0.4 + 0.6 * smoothstep(0.35, 0.65, g.g));
    // The water above lights every edge that turns up and away.
    col += vec3(0.020, 0.040, 0.055) * pow(clamp(bent.y, 0.0, 1.0), 2.0) * top * (1.0 - clamp(bent.z, 0.0, 1.0));
    col *= 1.0 - 0.7 * exp(-dot(p.xz * vec2(1.6, 2.2), p.xz * vec2(1.6, 2.2))) * step(-0.3, p.y);
    return col * smoothstep(-1.9, -0.5, p.y);

}

void main() {
    if (v_part > 0.5) {
        colour = vec4(rock(), 1.0);
        return;
    }
    float u = v_at.x, rnd = v_at.z, flash = v_at.w;
    float s = v_at.y - sin(v_head.z - u * 5.2) * u * u * 0.40;
    float ds = fwidth(s);
    // A slim sardine: pointed snout, shallow shoulder, thin wrist, forked tail.
    float body = max(sin(clamp(u / 0.90, 0.0, 1.0) * 2.90 + 0.12), 0.0);
    body = mix(body, 0.16, smoothstep(0.64, 0.82, u));
    float outer = u < 0.81 ? body : 0.16 + smoothstep(0.80, 1.0, u) * 0.90;
    float cover = clamp((outer - abs(s)) / max(ds, 1e-4) + 0.5, 0.0, 1.0);
    if (u > 0.86) cover *= clamp((abs(s) - (u - 0.86) / 0.14 * 0.80) / max(ds, 1e-4) + 0.5, 0.0, 1.0);
    cover *= v_head.w;
    if (cover < 0.04) discard;

    // A round body lit from above: dark back, silver flank with a hard line of light along it, pale belly.
    float nv = clamp(s / max(body, 0.25), -1.0, 1.0);
    float own = hash(rnd * 17.0);
    float silver = 0.33 + 0.33 * own;
    float col = mix(silver, 0.62, smoothstep(-0.2, -0.8, nv));
    col = mix(col, 0.075, smoothstep(0.16, 0.55, nv));
    col *= 0.60 + 0.40 * sqrt(max(1.0 - nv * nv * 0.8, 0.0));
    float glint = exp(-pow((nv + 0.04) * 4.2, 2.0)) * smoothstep(0.05, 0.3, u) * smoothstep(0.82, 0.5, u);
    col += glint * (0.20 + 0.90 * step(0.82, hash(rnd * 3.0)) + 0.60 * flash);
    col += flash * 0.20 * smoothstep(0.55, 0.0, nv);
    if (u > 0.82) col = 0.20 + 0.25 * flash;
    // The near ones have an eye.
    col *= 1.0 - 0.85 * step(0.93, rnd) * smoothstep(0.34, 0.20, length(vec2((u - 0.11) * 8.0, s - 0.10)));
    colour = vec4(vec3(0.97, 1.0, 1.015) * col * cover, cover);
}
