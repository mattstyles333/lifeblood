#version 450
#extension GL_GOOGLE_include_directive : require
#include "voyage.glsl"

// The time as blocks of moon rock under the same sun, traced ahead by `../tools/voyage_rock.py`: a frame only lights them.
// A new minute: the old figure breaks into stones that drop, the new one gathers.
layout(location = 0) in vec2 at;
layout(location = 1) flat in int quad;
layout(location = 2) flat in vec4 place;
layout(location = 0) out vec4 colour;

const vec2 CELLS = vec2(384.0, 376.0);

// Figure `d` at `q` of its cell: slopes, tone, and how far outside the block in cell pixels. The sheet keeps the cells
// at three quarters of that size.
vec4 carved(int d, vec2 q) {
    if (d > 9 || any(lessThan(q, vec2(1.0))) || any(greaterThan(q, CELLS - 1.0))) return vec4(0.5, 0.5, 0.0, 24.0);
    vec4 t = textureLod(baked, (vec2(float(d % 5), float(d / 5)) * CELLS * 0.75 + vec2(1536.0, 768.0) + q * 0.75) / VTEX, 0.0);
    return vec4(t.rgb, (0.5 - t.a) * 48.0);
}

void main() {
    vec2 px = gl_FragCoord.xy;
    vec3 l = SUN, sun = sunlight();
    // The key stands on the sun's side, and always far enough round to the front for the faces to be read.
    float side = clamp(l.x * 3.0, -1.0, 1.0);
    vec3 key = normalize(vec3(side * 0.82, 0.50 + 0.25 * max(l.y, 0.0), 0.34));
    // Gone under the drawer: its names have the page.
    float dim = 1.0 - smoothstep(0.05, 0.75, f.views.z);
    if (dim <= 0.0) discard;
    if (quad > 3) {
        vec2 p = at;
        float d = length(p), cover = clamp((1.0 - d) * place.z + 0.5, 0.0, 1.0);
        if (cover <= 0.0) discard;
        vec3 n = vec3(p, sqrt(max(1.0 - d * d, 0.0)));
        vec3 t = chart(MOON_SMALL, p * vec2(0.09, 0.18) + place.w * 0.4 + 0.2).rgb;
        n = normalize(n - vec3((t.gb - 0.5) / 0.34, 0.0) * 0.9);
        vec3 lin = vec3(1.0, 0.95, 0.86) * t.r * t.r * (sun * max(dot(n, key), 0.0) * 4.0 + 0.02);
        colour = vec4(shown(lin), 1.0) * cover * dim;
        return;
    }
    int shift = 12 - 4 * quad;
    int now = (int(f.digits.x) >> shift) & 15, was = (int(f.digits.y) >> shift) & 15;
    float k = f.digits.z;
    if (!MAPS) {
        // Before the rock is carved: the same time, flat, so the first frame tells it.
        float d = digit_distance(now, (at - vec2(196.0, 190.0)) / vec2(330.0, 390.0) + 0.5);
        float ink = clamp(d * place.x * 2.6 + 0.5, 0.0, 1.0);
        if (ink <= 0.003) discard;
        colour = vec4(vec3(0.62, 0.56, 0.48) * ink, ink) * dim;
        return;
    }
    vec4 t;
    if (now != was && k < 1.0) {
        float stone = land((at + float(quad) * 97.0) / 260.0).r * 1.8 - 0.4;
        t = stone < k ? carved(now, at) : carved(was, at - vec2((stone - 0.5) * 46.0 * k, k * k * 90.0 * (0.4 + stone)));
        t.w += stone < k ? (1.0 - k) * 9.0 : k * k * 26.0;
    } else {
        t = carved(now, at);
    }
    float cover = clamp(0.5 - t.w * min(place.x, place.y), 0.0, 1.0);
    float thrown = ship_shadow(px);
    vec4 out_colour = vec4(0.0);
    if (cover < 1.0) {
        // What the block throws on whatever lies behind: towards the side away from the light.
        vec2 up = vec2(key.x, -key.y) * 1.0;
        float near = smoothstep(14.0, -6.0, carved(now, at + up * 30.0).w);
        float far = smoothstep(20.0, -12.0, carved(now, at + up * 68.0).w);
        float shade = max(near * 0.78, far * 0.52) * (1.0 - smoothstep(0.0, 4.0, -t.w));
        out_colour = vec4(0.0, 0.0, 0.0, shade);
    }
    if (cover > 0.0) {
        vec2 nxy = t.xy * 2.0 - 1.0;
        nxy = sign(nxy) * max(abs(nxy) - 0.004, 0.0);
        vec3 n = normalize(vec3(nxy, sqrt(max(1.0 - dot(nxy, nxy), 0.04))));
        float face = smoothstep(0.55, 0.90, n.z);
        float diffuse = max(dot(n, key), 0.0);
        // Stone in hard sunlight: what the sun finds is pale, what it does not is nearly black.
        vec2 whole = (px - f.clock.xy * f.screen.xy) / (f.clock.zw * f.screen.xy);
        float fall = 1.18 - 0.42 * clamp(distance(whole, vec2(side > 0.0 ? 1.0 : 0.0, 0.0)) * 0.80, 0.0, 1.0);
        vec3 albedo = vec3(1.02, 0.95, 0.84) * pow(t.z, 1.5);
        vec3 lin = albedo * (mix(vec3(1.0), sun, 0.6) * pow(diffuse, 2.0) * 10.0 * fall + vec3(0.006, 0.007, 0.010));
        // The faces keep enough to read at every hour.
        lin = max(lin, albedo * 0.46 * face);
        // The chipped edges that look at the sun catch it.
        float rim = smoothstep(7.0, 0.5, -t.w);
        lin += sun * albedo * rim * pow(max(dot(normalize(n.xy + 1e-4), normalize(key.xy)), 0.0), 2.0) * 3.6 * fall;
        lin *= 1.0 - 0.6 * thrown;
        out_colour = vec4(shown(lin * (1.0 + lin * 0.2) / (1.0 + lin * 0.6)), 1.0) * cover + out_colour * (1.0 - cover);
    }
    if (out_colour.a <= 0.003) discard;
    colour = out_colour * dim;
}
