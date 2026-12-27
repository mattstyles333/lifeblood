#version 450
#extension GL_GOOGLE_include_directive : require
#include "deep.glsl"

layout(location = 0) in vec3 v_world;
layout(location = 1) in vec3 v_normal;
layout(location = 2) in vec4 v_uv;
layout(location = 3) in float v_near;
layout(location = 0) out vec4 colour;

vec4 skin(float u, float v) {
    vec2 at = vec2(fract(u) * 511.0 + 0.5, clamp(v, 0.0, 1.0) * 255.0 + 0.5);
    return textureLod(baked, (at + vec2(512.0, float(PICTURE_ROW))) / vec2(textureSize(baked, 0)), 0.0);
}

void main() {
    float u = v_uv.x, v = v_uv.y, part = v_uv.z, which = v_uv.w;
    vec3 view = normalize(f.eye.xyz - v_world);
    float t = f.own[2].x, need = f.own[2].z;
    float along; // how far from the crown, for the comb of light
    vec3 col, shine = vec3(0.0);
    float alpha;
    if (part < 2.5) {
        vec3 n = normalize(v_normal);
        bool front = dot(n, view) > 0.0;
        // The bell is laid twice: its far wall first, then the near one over everything inside.
        if (front != (which > 0.5)) discard;
        if (!front) n = -n;
        float face = clamp(dot(n, view), 0.0, 1.0);
        float rim = pow(1.0 - face, 2.2);
        vec4 pig = skin(u, v);
        float mark = pig.r, canal = pig.b;
        float lit = 0.55 + 0.55 * clamp(dot(n, SUN), 0.0, 1.0);
        float crown = exp(-v * v * 5.0);
        // Clear jelly: almost nothing of its own face on, a thin bright rim, darker where the wall is thick.
        rim = pow(1.0 - face, 3.0);
        vec3 tissue = mix(vec3(0.42, 0.52, 0.62), vec3(0.86, 0.62, 0.42), clamp(crown + 0.6 * (1.0 - v), 0.0, 1.0));
        vec3 brown = mix(vec3(0.18, 0.035, 0.040), vec3(0.62, 0.17, 0.03), smoothstep(0.55, 1.0, mark));
        float stripe = smoothstep(0.08, 0.8, mark);
        col = mix(tissue, brown, stripe) * lit;
        alpha = 0.085 + 0.20 * rim + 0.60 * stripe + 0.16 * crown + 0.04 * canal;
        float rib = pow(0.5 + 0.5 * cos(u * TAU * 32.0), 3.0) * smoothstep(0.35, 0.8, v);
        alpha += rib * 0.06;
        if (!front) { alpha *= 0.60; }
        // Light passing through: it adds and hides nothing.
        float thin = front ? 1.0 : 0.55;
        shine = vec3(0.55, 0.72, 0.85) * pow(1.0 - face, 5.0) * (0.45 + 0.55 * clamp(n.y + 0.4, 0.0, 1.0)) * 0.85 * thin;
        shine += vec3(0.20, 0.10, 0.035) * exp(-pow((v - 0.45) * 2.4, 2.0)) * (1.0 - stripe) * face * thin;
        shine += vec3(0.05, 0.07, 0.09) * canal * thin + vec3(0.10, 0.13, 0.16) * rib * thin;
        // Wet: the skin ripples a little, and each swell holds a small hard light.
        vec3 wetn = normalize(n + 0.10 * vec3(sin(u * TAU * 11.0 + v * 7.0 + t * 0.6), sin(v * 31.0 - u * TAU * 5.0), 0.0));
        float wet = pow(clamp(dot(wetn, normalize(SUN + view)), 0.0, 1.0), 260.0);
        float wet2 = pow(clamp(dot(wetn, normalize(vec3(-0.55, 0.35, 0.75) + view)), 0.0, 1.0), 400.0);
        shine += vec3(0.95, 0.98, 1.0) * (wet + 0.6 * wet2) * (front ? 0.9 : 0.15);
        float lip = smoothstep(0.93, 0.995, v);
        shine += lip * vec3(0.10, 0.12, 0.15) * thin;
        along = v * 0.28;
    } else if (part < 3.5) {
        vec3 n = normalize(v_normal);
        vec4 g = grain(vec2(u * 3.0 + which, v));
        float lit = 0.45 + 0.6 * abs(dot(n, SUN));
        vec4 h4 = grain(vec2(u * 8.0 + which * 0.37, v * 2.0 + u));
        col = mix(vec3(0.95, 0.42, 0.18), vec3(1.0, 0.80, 0.55), h4.g) * lit;
        float soft = sin(clamp(u + (h4.r - 0.5) * 0.3, 0.0, 1.0) * 3.14159265);
        alpha = (0.14 + 0.72 * h4.b * h4.g) * soft * sin(clamp(v + (h4.g - 0.5) * 0.4, 0.0, 1.0) * 3.14159265);
        col += vec3(0.20, 0.07, 0.01) * soft;
        along = 0.1;
    } else if (part < 5.5) {
        vec3 n = normalize(v_normal);
        if (dot(n, view) < 0.0) n = -n;
        float face = clamp(dot(n, view), 0.0, 1.0);
        float w = v * 2.0 - 1.0;
        vec4 g = grain(vec2(u * 7.0 + which * 0.3, w * 0.55 + part));
        vec4 fine = grain(vec2(u * 3.0, w * 0.2 + which));
        float wrap = clamp(dot(n, SUN) * 0.6 + 0.4, 0.0, 1.0);
        float hem = smoothstep(0.62, 0.98, abs(w));
        float fade = 1.0 - smoothstep(0.55, 1.0, u);
        float dense = 1.0 - smoothstep(0.16, 0.66, u);
        float broad = clamp(dot(n, normalize(vec3(-0.25, 0.75, 0.62))), 0.0, 1.0);
        col = mix(vec3(0.82, 0.74, 0.86), vec3(1.0, 0.84, 0.68), dense);
        col = mix(col, vec3(1.0, 0.64, 0.34), (1.0 - smoothstep(0.0, 0.22, u)) * 0.7);
        // Folds: lit ridges, shaded troughs.
        col *= (0.22 + 0.95 * broad * broad + 0.18 * hem) * (0.90 + 0.20 * g.g);
        alpha = mix(0.07 + 0.30 * pow(1.0 - face, 1.5) + 0.30 * hem, 0.66 + 0.24 * hem, dense) * (0.45 + 0.55 * fade);
        col = mix(col, vec3(0.62, 0.24, 0.16) * (0.3 + wrap), exp(-w * w * 40.0) * 0.55);
        alpha *= smoothstep(1.0, 0.88, u);
        vec3 h = normalize(SUN + view);
        shine = vec3(0.85, 0.9, 1.0) * pow(clamp(dot(n, h), 0.0, 1.0), 40.0) * 0.30 * (0.3 + g.a) * fade;
        along = 0.2 + u * 0.8;
    } else {
        float w = abs(v * 2.0 - 1.0);
        float thin = v_normal.x;
        col = mix(vec3(0.66, 0.27, 0.17), vec3(0.56, 0.38, 0.40), u) * (0.75 + 0.5 * grain(vec2(u * 11.0, which * 0.07)).b);
        col += vec3(0.25, 0.2, 0.18) * (1.0 - smoothstep(0.0, 0.5, abs(v - 0.3))) * (1.0 - u);
        // Stinging cells sit in beads along it.
        col *= 0.9 + 0.2 * grain(vec2(u * 40.0, which * 0.11)).g;

        alpha = (1.0 - smoothstep(0.35, 1.0, w)) * (0.92 - 0.55 * u)

 * (0.35 + 0.65 * thin) * smoothstep(1.0, 0.8, u);
        along = 0.3 + u * 0.7;
    }
    // Close to the glass it is out of the eye's focus: thin and faint.
    alpha *= 1.0 - 0.45 * v_near;
    shine *= 1.0 - 0.8 * v_near;
    // Water takes the light with distance.
    float far = clamp(exp(v_world.z * 0.55), 0.45, 1.0);
    col *= far;
    shine *= far;
    alpha = clamp(alpha, 0.0, 0.96);
    // Needs you: a comb of deep red light runs out along it.
    if (need > 0.01) {
        float at = fract(t * 0.42) * 1.45 - 0.15;
        float comb = exp(-pow((along - at) / 0.022, 2.0));
        float teeth = 0.55 + 0.45 * sin((part < 2.5 ? u * TAU * 16.0 : along * 160.0));
        float red = clamp(comb * need, 0.0, 1.0);
        col = mix(col, vec3(0.45, 0.0, 0.012) * (0.4 + 0.6 * teeth), red * 0.9);
        shine = mix(shine, vec3(0.28, 0.0, 0.008) * teeth, red * 0.7);

    }
    colour = vec4(col * alpha + shine * smoothstep(0.0, 0.1, alpha), alpha);
}
