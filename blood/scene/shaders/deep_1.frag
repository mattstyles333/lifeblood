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
        vec4 g = grain(vec2(u * 9.0, v * 3.0));
        float mark = pig.r, freckle = pig.g, canal = pig.b;
        float wrap = clamp(dot(n, SUN) * 0.55 + 0.45, 0.0, 1.0);
        float lit = 0.34 + 0.95 * wrap * wrap;
        float crown = exp(-v * v * 6.0);
        vec3 tissue = mix(vec3(0.83, 0.82, 0.84), vec3(1.0, 0.84, 0.64), clamp(crown + 0.9 * (1.0 - v), 0.0, 1.0));
        // Each ray is rust at its heart and near purple-black at its edges and the margin.
        vec3 brown = mix(vec3(0.20, 0.045, 0.055), vec3(0.78, 0.22, 0.03), smoothstep(0.55, 1.0, mark) * (1.0 - smoothstep(0.55, 0.9, v)));
        col = mix(tissue, brown, smoothstep(0.05, 0.75, mark));
        col = mix(col, vec3(0.66, 0.30, 0.12), freckle * 0.55);
        col += canal * vec3(0.14, 0.11, 0.10);
        col *= lit * (0.96 + 0.08 * g.b);
        // The lamp of its own insides: warm light held in the dome, clearest where you look straight in.
        col += vec3(0.62, 0.33, 0.10) * exp(-pow((v - 0.42) * 2.6, 2.0)) * face * (1.0 - mark) * (front ? 0.75 : 0.5);
        // Milky where it is thick, clear between.
        col *= 1.0 + 0.25 * (g.r - 0.5);
        alpha = 0.34 + 0.46 * rim + 0.55 * mark + 0.20 * freckle + 0.14 * canal + 0.14 * crown + 0.07 * (g.g - 0.5);
        // Ribs: the thick ridges catch light where the wall is thin between them.
        float rib = 0.5 + 0.5 * cos(u * TAU * 32.0);
        alpha += rib * 0.07 * smoothstep(0.35, 0.8, v);
        col += rib * 0.05 * wrap * smoothstep(0.35, 0.8, v);
        float lip = smoothstep(0.90, 0.99, v);
        alpha += lip * 0.22;
        col += lip * vec3(0.25, 0.22, 0.22) * lit;
        alpha *= 1.0 - smoothstep(0.985, 1.0, v) * 0.6;
        if (!front) { alpha *= 0.55; col *= 0.7; }
        // Light from above and one side, through the dome.
        col += vec3(0.55, 0.28, 0.12) * pow(clamp(dot(-view, -n), 0.0, 1.0), 1.0) * crown * (front ? 0.12 : 0.35);
        vec3 h = normalize(SUN + view);
        float wet = pow(clamp(dot(n, h), 0.0, 1.0), 90.0);
        shine = vec3(0.9, 0.95, 1.0) * (wet * (0.05 + 0.55 * g.a * g.a * g.a) + pow(rim, 3.0) * clamp(n.y, 0.0, 1.0) * 0.35) * (front ? 1.0 : 0.3);
        along = v * 0.28;
    } else if (part < 3.5) {
        vec3 n = normalize(v_normal);
        vec4 g = grain(vec2(u * 3.0 + which, v));
        float lit = 0.45 + 0.6 * abs(dot(n, SUN));
        vec4 h4 = grain(vec2(u * 8.0 + which * 0.37, v * 2.0 + u));
        col = mix(vec3(0.95, 0.42, 0.18), vec3(1.0, 0.80, 0.55), h4.g) * lit;
        float soft = sin(clamp(u + (h4.r - 0.5) * 0.3, 0.0, 1.0) * 3.14159265);
        alpha = (0.05 + 0.62 * h4.b * h4.g) * soft * soft * sin(clamp(v + (h4.g - 0.5) * 0.4, 0.0, 1.0) * 3.14159265);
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
        col = mix(vec3(1.0, 0.76, 0.66), vec3(0.92, 0.80, 0.86), smoothstep(0.08, 0.7, u));
        col = mix(col, vec3(1.0, 0.66, 0.34), (1.0 - smoothstep(0.0, 0.30, u)) * 0.85);
        col *= (0.62 + 0.55 * wrap * wrap) * (0.85 + 0.30 * g.g);
        alpha = (0.10 + 0.34 * pow(1.0 - face, 1.5) + 0.36 * hem * (0.6 + 0.8 * g.b) + 0.18 * exp(-w * w * 18.0))
            * (0.45 + 0.55 * fade);
        alpha += smoothstep(0.62, 0.8, fine.b) * 0.14 * fade;
        col = mix(col, vec3(0.70, 0.30, 0.22) * (0.3 + wrap), exp(-w * w * 30.0) * 0.6);
        alpha *= 1.0 - smoothstep(0.96, 1.0, abs(w)) * 0.5;
        alpha *= smoothstep(1.0, 0.90, u);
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
        float comb = exp(-pow((along - at) / 0.09, 2.0)) + 0.55 * exp(-pow((along - at + 0.2) / 0.05, 2.0));
        float teeth = 0.55 + 0.45 * sin((part < 2.5 ? u * TAU * 16.0 : along * 160.0));
        float red = clamp(comb * need, 0.0, 1.0);
        col = mix(col, vec3(0.80, 0.0, 0.015), red * 0.95);
        shine = mix(shine, vec3(0.75, 0.0, 0.02) * (0.3 + 0.7 * teeth), red * 0.8);
        alpha = max(alpha, red * 0.42 * step(0.01, alpha));
    }
    colour = vec4(col * alpha + shine * smoothstep(0.0, 0.1, alpha), alpha);
}
