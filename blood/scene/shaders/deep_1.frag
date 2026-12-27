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
    vec3 col, shine = vec3(0.0);
    float alpha, red = 0.0;
    if (part < 2.5) {
        vec3 n = normalize(v_normal);
        bool front = dot(n, view) > 0.0;
        // The bell is laid twice: its far wall first, then the near one over everything inside.
        if (front != (which > 0.5)) discard;
        if (!front) n = -n;
        float face = clamp(dot(n, view), 0.0, 1.0);
        float rim = pow(1.0 - face, 3.0);
        vec4 pig = skin(u, v);
        float mark = pig.r, freckle = pig.g, canal = pig.b;
        float lit = 0.60 + 0.50 * clamp(dot(n, SUN), 0.0, 1.0);
        float crown = exp(-v * v * 4.0);
        float stripe = smoothstep(0.10, 0.75, mark);
        float thin = front ? 1.0 : 0.62;
        // Milky jelly, clear in the middle of each pane, with rust pigment laid in it.
        vec3 tissue = mix(vec3(0.74, 0.69, 0.74), vec3(1.0, 0.84, 0.68), clamp(crown + 0.5 * (1.0 - v), 0.0, 1.0));
        vec3 rust = mix(vec3(0.24, 0.028, 0.018), vec3(0.60, 0.115, 0.022), smoothstep(0.4, 1.0, mark));
        col = mix(tissue, rust, max(stripe, freckle * 0.75)) * lit;
        alpha = 0.11 + 0.24 * rim + 0.12 * crown + 0.04 * canal + 0.20 * freckle;
        alpha = mix(alpha, 0.86, stripe);
        float rib = pow(0.5 + 0.5 * cos(u * TAU * 32.0), 3.0) * smoothstep(0.35, 0.8, v);
        alpha += rib * 0.07;
        if (!front) alpha *= 0.62;
        // Lit warm from inside: it shows through the panes, and least through the pigment.
        float lamp = exp(-v * v * 5.5);
        float pane = 1.0 - 0.72 * stripe - 0.30 * freckle;
        shine = vec3(0.50, 0.27, 0.11) * lamp * pane * (0.35 + 0.65 * face) * thin;
        shine += vec3(0.16, 0.085, 0.045) * exp(-pow((v - 0.55) * 2.6, 2.0)) * pane * thin;
        // The margin is gathered into ribs, one to a lappet, each catching the light on one side.
        float gather = sin(u * TAU * 32.0 + 0.9 * sin(u * TAU * 5.0));
        float margin = smoothstep(0.58, 0.90, v);
        col *= 1.0 + 0.24 * gather * margin;
        shine += vec3(0.13, 0.11, 0.12) * pow(0.5 + 0.5 * gather, 3.0) * margin * thin;
        shine += vec3(0.30, 0.055, 0.005) * stripe * lamp * thin;
        // Where the wall turns away it gathers light into a soft pale edge.
        shine += vec3(0.62, 0.62, 0.66) * pow(1.0 - face, 4.0) * (0.45 + 0.55 * clamp(n.y + 0.4, 0.0, 1.0)) * 0.70 * thin;
        shine += vec3(0.06, 0.06, 0.07) * canal * thin + vec3(0.11, 0.10, 0.10) * rib * thin;
        vec3 wetn = normalize(n + 0.10 * vec3(sin(u * TAU * 11.0 + v * 7.0 + t * 0.6), sin(v * 31.0 - u * TAU * 5.0), 0.0));
        float wet = pow(clamp(dot(wetn, normalize(SUN + view)), 0.0, 1.0), 160.0);
        shine += vec3(0.95, 0.97, 1.0) * wet * (front ? 0.45 : 0.08);
        // The lappets are thinner than the bell and melt into the water.
        float lip = smoothstep(0.90, 0.985, v);
        float melt = 1.0 - 0.75 * smoothstep(0.955, 1.0, v);
        shine = (shine + lip * vec3(0.16, 0.12, 0.11) * thin) * melt;
        alpha *= melt;
        // Needs you: a thin line of red light runs round the rim.
        if (need > 0.01) {
            float wide = max(fwidth(v) * 1.2, 0.008);
            float line = 1.0 - smoothstep(wide * 0.5, wide * 1.5, abs(v - 0.955));
            float run = 0.45 + 0.55 * exp(-fract(u * 2.0 - t * 0.55) * 3.5);
            red = line * run * need * thin;
        }
    } else if (part < 3.5) {
        vec3 n = normalize(v_normal);
        vec4 g = grain(vec2(u * 3.0 + which, v));
        float lit = 0.45 + 0.6 * abs(dot(n, SUN));
        vec4 h4 = grain(vec2(u * 8.0 + which * 0.37, v * 2.0 + u));
        col = mix(vec3(0.95, 0.42, 0.18), vec3(1.0, 0.80, 0.55), h4.g) * lit * 0.82;
        float soft = sin(clamp(u + (h4.r - 0.5) * 0.3, 0.0, 1.0) * 3.14159265);
        alpha = (0.14 + 0.72 * h4.b * h4.g) * soft * sin(clamp(v + (h4.g - 0.5) * 0.4, 0.0, 1.0) * 3.14159265);
        col += vec3(0.11, 0.035, 0.005) * soft;
    } else if (part < 5.5) {
        vec3 n = normalize(v_normal);
        if (dot(n, view) < 0.0) n = -n;
        float face = clamp(dot(n, view), 0.0, 1.0);
        float w = v * 2.0 - 1.0, aw = abs(w);
        vec4 fine = grain(vec2(u * 4.0 + which * 0.3, w * 0.22 + part * 0.37));
        // Small wrinkles, finer than the mesh can fold, fanning out to the hems.
        float ph = u * 175.0 + 4.0 * sin(u * 37.0 + w * 5.0 + which) + w * 9.0 + which * 2.0 + part * 3.0 + 3.0 * (fine.g - 0.5);
        float crinkle = sin(ph) * (0.20 + 0.80 * w * w);
        float fade = 1.0 - smoothstep(0.55, 1.0, u);
        float dense = 1.0 - smoothstep(0.10, 0.62, u);
        float hem = smoothstep(0.62, 0.92, aw);
        col = mix(vec3(0.80, 0.68, 0.76), vec3(1.0, 0.85, 0.70), dense);
        col = mix(col, vec3(1.0, 0.66, 0.36), (1.0 - smoothstep(0.0, 0.26, u)) * 0.75);
        // Light soaks through: both sides are lit, and no face is ever dark.
        float soak = abs(dot(n, normalize(vec3(-0.25, 0.75, 0.62))));
        col *= (0.50 + 0.36 * soak + 0.17 * crinkle + 0.12 * (fine.r - 0.5)) * (1.0 - 0.16 * exp(-u * 4.0));
        alpha = mix(0.085 + 0.26 * (1.0 - face) * (1.0 - face), 0.42, dense) + 0.20 * hem + 0.07 * crinkle;
        alpha *= (0.45 + 0.55 * fade) * smoothstep(1.0, 0.82, u);
        // A ragged, frilled hem.
        alpha *= 1.0 - smoothstep(0.90, 1.0, aw + 0.07 * sin(ph * 0.55) + 0.05 * (fine.b - 0.5));
        col = mix(col, vec3(0.70, 0.27, 0.17), exp(-w * w * 45.0) * 0.45);
        float line = exp(-pow((aw - 0.84 - 0.07 * sin(ph * 0.55)) * 14.0, 2.0))
            + 0.45 * exp(-pow((aw - 0.52 - 0.12 * sin(ph * 0.31 + u * 23.0)) * 12.0, 2.0));
        alpha += 0.16 * line * fade;
        shine = mix(vec3(0.34, 0.28, 0.34), vec3(0.50, 0.34, 0.22), dense) * line * (0.7 + 0.3 * sin(ph)) * 1.45 * fade;
        shine += vec3(0.16, 0.065, 0.015) * exp(-u * 5.5) * (0.6 + 0.4 * crinkle);
    } else {
        float w = abs(v * 2.0 - 1.0);
        float thin = v_normal.x;
        col = mix(vec3(0.66, 0.27, 0.17), vec3(0.56, 0.38, 0.40), u) * (0.75 + 0.5 * grain(vec2(u * 11.0, which * 0.07)).b);
        col += vec3(0.25, 0.2, 0.18) * (1.0 - smoothstep(0.0, 0.5, abs(v - 0.3))) * (1.0 - u);
        // Stinging cells sit in beads along it.
        col *= 0.9 + 0.2 * grain(vec2(u * 40.0, which * 0.11)).g;

        alpha = (1.0 - smoothstep(0.35, 1.0, w)) * (0.92 - 0.55 * u)

 * (0.35 + 0.65 * thin) * smoothstep(1.0, 0.8, u);
    }
    // Close to the glass it is out of the eye's focus: thin and faint.
    alpha *= 1.0 - 0.45 * v_near;
    shine *= 1.0 - 0.8 * v_near;
    // Water takes the light with distance.
    float far = clamp(exp(v_world.z * 0.55), 0.45, 1.0);
    col *= far;
    shine *= far;
    alpha = clamp(alpha, 0.0, 0.96);
    col = col * alpha + shine * smoothstep(0.0, 0.1, alpha);
    col = mix(col, vec3(0.86, 0.015, 0.008), red);
    colour = vec4(col, max(alpha, red * 0.9));
}
