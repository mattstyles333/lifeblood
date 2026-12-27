#version 450
#extension GL_GOOGLE_include_directive : require
#include "deep.glsl"

layout(location = 0) in vec4 v_at;
layout(location = 1) in vec4 v_head;
layout(location = 2) in float v_part;
layout(location = 0) out vec4 colour;

// Poly Haven's dark basalt (docs/sources.md): `map` 0 its colour, 1 its normal; 512 square, under the arms.
vec3 scan(int map, vec2 at) {
    vec2 in_tile = abs(fract(at * 0.5) * 2.0 - 1.0) * 511.0 + 0.5; // mirrored, so no seam
    return textureLod(baked, (in_tile + vec2(float(map * 512), float(ART_ROW + 1024))) / vec2(textureSize(baked, 0)), 0.0).rgb;
}

float noise3(vec3 p) {
    vec3 i = floor(p), t = fract(p);
    t = t * t * (3.0 - 2.0 * t);
    float n = dot(i, vec3(1.0, 57.0, 113.0));
    return mix(mix(mix(hash(n), hash(n + 1.0), t.x), mix(hash(n + 57.0), hash(n + 58.0), t.x), t.y),
        mix(mix(hash(n + 113.0), hash(n + 114.0), t.x), mix(hash(n + 170.0), hash(n + 171.0), t.x), t.y), t.z);
}

vec4 rock() {
    vec3 p = v_at.xyz;
    vec3 n = normalize(v_head.xyz);
    vec3 w = pow(abs(n), vec3(3.0));
    w /= w.x + w.y + w.z;
    const float SIZE = 0.46;
    vec2 ax = p.zy * SIZE + 0.31, ay = p.xz * SIZE, az = p.xy * SIZE + 0.67;
    vec3 base = scan(0, ax) * w.x + scan(0, ay) * w.y + scan(0, az) * w.z;
    vec3 bx = scan(1, ax) * 2.0 - 1.0, by = scan(1, ay) * 2.0 - 1.0, bz = scan(1, az) * 2.0 - 1.0;
    vec3 bent = normalize(n + 1.1 * (vec3(0.0, bx.y, bx.x) * w.x + vec3(by.x, 0.0, by.y) * w.y + vec3(bz.x, bz.y, 0.0) * w.z));
    float tone = dot(base, vec3(0.30, 0.55, 0.15));
    // Basalt under water: near black, a little blue, the scan's own pits and veins.
    vec3 albedo = (0.012 + 0.50 * tone * tone) * vec3(0.90, 0.98, 1.06);
    // Small dull ochre growth in patches, grainy, only on what faces up or out. Nothing near him is red.
    float patch_ = noise3(p * 2.1 + 4.0) * 0.7 + noise3(p * 5.3) * 0.3;
    float speck = noise3(p * 17.0);
    float crust = smoothstep(0.60, 0.70, patch_) * smoothstep(0.34, 0.62, speck + 0.6 * tone) * step(0.0, n.y + n.z);
    albedo = mix(albedo, vec3(0.140, 0.092, 0.030) * (0.40 + 1.2 * noise3(p * 31.0)), 0.85 * crust);

    float lit = clamp(dot(bent, normalize(vec3(0.35, 0.80, 0.48))), 0.0, 1.0);
    float top = smoothstep(-1.9, 0.0, p.y);
    vec3 col = albedo * (lit * vec3(4.2, 4.7, 5.1) + 0.22) * (0.10 + 0.90 * top * top);
    // Wet: small sharp glints where the film of water turns to the light.
    vec3 view = normalize(vec3(0.0, 0.16, 1.0));
    float shine = pow(clamp(dot(bent, normalize(normalize(vec3(0.35, 0.80, 0.10)) + view)), 0.0, 1.0), 40.0);
    col += vec3(0.22, 0.30, 0.36) * shine * top * (1.0 - crust) * smoothstep(0.02, 0.30, tone + 0.06);
    col += vec3(0.018, 0.038, 0.052) * pow(clamp(bent.y, 0.0, 1.0), 3.0) * top;
    // His contact shadow.
    col *= 1.0 - 0.75 * exp(-dot(p.xz * vec2(1.6, 2.2), p.xz * vec2(1.6, 2.2))) * step(-0.3, p.y);
    col *= smoothstep(-1.9, -0.5, p.y);
    // In focus where he stands; away from him the edges melt into the water.
    float near_ = exp(-dot(p.xz * vec2(1.1, 1.0), p.xz * vec2(1.1, 1.0)));
    float a = mix(smoothstep(-0.05, 0.55, dot(n, view)), 1.0, near_);
    return vec4(col * a, a);
}

void main() {
    if (v_part > 0.5) {
        colour = rock();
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

    // A round body lit from above: near black back, bright silver flank with a hard line of light along it, and a
    // belly that takes the water's cyan.
    float nv = clamp(s / max(body, 0.25), -1.0, 1.0);
    float own = hash(rnd * 17.0);
    vec3 flank = vec3(0.60, 0.65, 0.66) * (0.34 + 1.05 * own * own);
    vec3 col = mix(flank, vec3(0.24, 0.36, 0.42), smoothstep(-0.45, -0.95, nv));
    col = mix(col, vec3(0.055, 0.095, 0.125), smoothstep(0.02, 0.50, nv));
    col *= 0.55 + 0.45 * sqrt(max(1.0 - nv * nv * 0.85, 0.0));
    float glint = exp(-pow((nv + 0.08) * 4.6, 2.0)) * smoothstep(0.05, 0.3, u) * smoothstep(0.82, 0.5, u);
    col += glint * (0.08 + 0.85 * step(0.82, hash(rnd * 3.0)) + 0.55 * flash);
    col += flash * 0.18 * smoothstep(0.55, 0.0, nv);
    if (u > 0.82) col = vec3(0.20, 0.25, 0.28) + 0.25 * flash;
    // The far ones sink into the water: dim and blue green.
    col *= mix(vec3(0.42, 0.56, 0.62), vec3(1.16), smoothstep(0.0, 0.70, rnd));
    // The near ones have an eye.
    col *= 1.0 - 0.85 * step(0.93, rnd) * smoothstep(0.34, 0.20, length(vec2((u - 0.11) * 8.0, s - 0.10)));
    colour = vec4(min(col, vec3(1.0)) * cover, cover);
}
