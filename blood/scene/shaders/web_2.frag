#version 450
#extension GL_GOOGLE_include_directive : require
#include "web.glsl"

// A drop of water: a small ball lens. What is behind it stands in it upside down, the sun as one hot spot, a dark rim
// where the light can't get through, a thin bright one where the sun grazes it.

layout(location = 0) in vec2 place;
layout(location = 1) flat in vec4 look;
layout(location = 2) flat in vec4 lay;
layout(location = 3) flat in vec2 world;
layout(location = 0) out vec4 colour;

// What lies in the direction `d` (z ahead, behind the web).
vec3 around(vec3 d) {
    float theta = acos(clamp(d.z, -1.0, 1.0));
    vec2 q = length(d.xy) > 1e-5 ? normalize(d.xy) * theta / 3.14159 : vec2(0.0);
    vec2 at = vec2(0.5 + 0.5 * q.x, 0.5 - 0.5 * q.y) * ENV_SIDE;
    vec3 t = textureLod(baked, (vec2(0.0, float(ENV_AT)) + clamp(at, 0.5, ENV_SIDE - 0.5)) / vec2(1080.0, TEX_TALL), 0.0).rgb;
    return t * t * 8.0;
}

vec3 through(vec2 n, float rr, float index, vec2 turn, float lean) {
    float in_ = asin(min(rr, 0.999)), out_ = asin(min(rr, 0.999) / index);
    float bend_ = 2.0 * (in_ - out_);
    vec3 d = vec3(-n * sin(bend_), cos(bend_));
    d.xy = vec2(d.x * cos(lean) - d.y * sin(lean), d.x * sin(lean) + d.y * cos(lean)) + turn;
    return around(normalize(d));
}

void main() {
    float r = look.x, show = look.z, blur = look.w;
    int kind = int(look.y + 0.5);
    float own = lay.z;
    vec3 sunny = mix(SUN, vec3(0.93, 0.96, 0.92), DAY * 0.6);
    float light = sunlit(world);

    if (kind == 4) { // far off: a soft disc
        float R = r + blur;
        float disc = clamp((R - length(place)) / (0.35 * R) , 0.0, 1.0);
        float ring = 0.75 + 0.25 * smoothstep(0.55, 0.9, length(place) / R);
        float a = disc * ring * show * clamp(4.0 * r * r / (R * R) + 0.06, 0.0, 0.5) * (0.4 + 0.8 * light);
        colour = vec4(sunny * a * 0.85 * SHOWN, a * 0.2 * SHOWN);
        return;
    }
    // pulled a little along its thread, and sagging
    vec2 u = vec2(dot(place, lay.xy), dot(place, vec2(-lay.y, lay.x)));
    u.x /= 1.05;
    vec2 q = lay.xy * u.x + vec2(-lay.y, lay.x) * u.y;
    q.y *= q.y > 0.0 ? 0.95 : 1.03;
    vec2 n = q / r;
    float rr = length(n);
    float cover = clamp((1.0 - rr) * r / EACH + 0.5, 0.0, 1.0);
    vec2 up = vec2(n.x, -n.y); // y up, as the sky is
    vec2 sun2 = normalize(vec2(-0.66, -0.52) + vec2(-LEAN.x, LEAN.y) * 0.5 + (vec2(own, chance(own)) - 0.5) * 0.3);

    vec3 col = vec3(0.0);
    float alpha = 0.0;
    if (cover > 0.0) {
        float z = sqrt(max(1.0 - rr * rr, 0.0));
        // each hangs in its own place, and sees a little differently
        vec2 turn = vec2((world.x - 540.0) / 2600.0, (600.0 - world.y) / 3200.0) + (vec2(own, fract(own * 7.0)) - 0.5) * 0.22 + LEAN * vec2(0.3, -0.3);
        float lean = (chance(own * 3.7) - 0.5) * 1.3;
        vec3 seen;
        if (r > 9.0) {
            seen = vec3(through(up, rr, 1.3305, turn, lean).r, through(up, rr, 1.3335, turn, lean).g, through(up, rr, 1.3375, turn, lean).b);
        } else {
            seen = through(up, rr, 1.333, turn, lean);
        }
        float fresnel = 0.02 + 0.98 * pow(1.0 - z, 5.0);
        seen *= (1.0 - fresnel);
        // where the light can't get through: a dark ring just inside the edge
        seen *= 1.0 - 0.75 * smoothstep(0.74, 0.90, rr) * (1.0 - 0.6 * max(n.y, 0.0));
        vec3 mirror = reflect(vec3(0.0, 0.0, 1.0), normalize(vec3(up, -z)));
        seen += around(mirror) * fresnel * 0.6 * (1.0 - smoothstep(0.84, 0.94, rr));
        col = seen * mix(vec3(1.0), sunny / SUN, 0.5);
        vec2 dir = n / max(rr, 1e-4);
        float side = max(dot(dir, sun2), 0.0);
        // the edge: a fine bright line, pale at the top, warm toward the sun
        float edge = smoothstep(0.86, 0.945, rr) * (1.0 - smoothstep(0.955, 1.0, rr));
        col += mix(vec3(0.30, 0.34, 0.40), vec3(1.0, 0.56, 0.17) * 1.8, pow(side, 2.0)) * edge;
        col += vec3(0.55, 0.60, 0.68) * edge * pow(max(-n.y, 0.0), 4.0) * 0.8;
        // the sky gathered along the foot
        col += vec3(0.82, 0.90, 1.0) * pow(max(dir.y, 0.0), 2.5) * smoothstep(0.52, 0.82, rr) * (1.0 - smoothstep(0.83, 0.93, rr)) * 0.75;
        // the sun itself, focused low on its own side
        vec2 low = n - sun2 * vec2(-0.62, -0.62);
        col += vec3(1.0, 0.68, 0.28) * exp(-dot(low, low) / 0.028) * 2.6 * (1.0 - smoothstep(0.9, 1.0, rr));
        // its glint on the skin, and the small one of the sky behind you
        vec2 g1 = n - sun2 * 0.70;
        col += vec3(1.0, 0.90, 0.70) * 8.0 * exp(-dot(g1, g1) / max(0.005, 1.0 / (r * r)));
        col += vec3(1.0, 0.60, 0.20) * exp(-dot(g1, g1) / 0.04) * 0.45;
        vec2 g2 = n - vec2(-0.30, -0.52);
        col += vec3(0.85, 0.90, 1.0) * 0.8 * exp(-dot(g2 * vec2(1.0, 2.2), g2 * vec2(1.0, 2.2)) / 0.016);
        col *= 0.65 + 0.6 * light;
        if (kind == 2 || kind == 0 || kind == 3 || kind == 6) {
            // tiny ones are mostly their glint
            col += sunny * (0.35 + 0.8 * light) * 0.22 * exp(-dot(g1, g1) * 2.0) * step(r, 4.5);
        }
        if (kind == 5 && lay.w > 0.0) {
            float beat = CALM > 0.5 ? 1.0 : 0.82 + 0.18 * sin(SECONDS * 3.0);
            vec3 red = vec3(1.0, 0.035, 0.02) * (0.35 + 1.5 * exp(-dot(n - vec2(0.0, 0.2), n - vec2(0.0, 0.2)) / 0.22)) * beat;
            red += vec3(1.0, 0.6, 0.5) * exp(-dot(g1, g1) / 0.01) * 3.0;
            col = mix(col, red * (1.0 - 0.6 * smoothstep(0.8, 1.0, rr)), lay.w);
        }
        col = 1.0 - exp(-col * 1.25); // the glints roll off, not clip
        alpha = cover;
    }
    // the hottest ones bloom a hair, as through a lens
    vec2 g = n - sun2 * 0.70;
    if ((kind == 1 || kind == 5) && r > 10.0) {
        float star = step(0.80, fract(own * 13.0));
        vec2 g45 = vec2(g.x + g.y, g.x - g.y) * 0.707;
        float rays = exp(-abs(g.x) * 34.0 - abs(g.y) * 2.4) + exp(-abs(g.y) * 34.0 - abs(g.x) * 2.4)
            + 0.5 * (exp(-abs(g45.x) * 34.0 - abs(g45.y) * 3.6) + exp(-abs(g45.y) * 34.0 - abs(g45.x) * 3.6));
        float bloom = exp(-dot(g, g) * 14.0) * 0.25 + star * rays * 0.75;
        vec3 tint = kind == 5 && lay.w > 0.0 ? vec3(0.8, 0.02, 0.01) : sunny;
        col += tint * bloom * (1.0 - cover * 0.6) * clamp((1.75 - rr) * 2.0, 0.0, 1.0);
    }
    colour = vec4(col * show * SHOWN, alpha * show * SHOWN);
}
