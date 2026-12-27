// Shared by Honeycomb's three pipelines. Places are art px of a 1080 wide window, y down. `own` is said in hive.blood.
#include "stage.glsl"
#include "hive_art.glsl"

float hash(vec2 p) {
    vec3 q = fract(p.xyx * vec3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}

float day_share() { return 1.0 - clamp(f.who.w, 0.0, 1.0); }

// The atlas at texel place `at`: colour premultiplied, as the picture holds it.
vec4 art(vec2 at) { return textureLod(baked, at / ART_SIZE, 0.0); }

// A dusk lamp through a window: the wax is seen a little, warm above and cool in the shade, and stays deep.
vec3 dusk(vec3 c, float a, vec2 p) {
    float day = day_share();
    if (day <= 0.0) return c;
    float side = clamp(1.0 - length((p - vec2(0.0, 150.0)) / vec2(1500.0, 1300.0)), 0.0, 1.0);
    vec3 lit = c * (1.0 + 0.55 * side) + vec3(0.030, 0.022, 0.030) * a * (0.4 + side);
    return mix(c, lit, day);
}

// Music: the light behind the honey breathes at the app's pace.
vec3 breathe(vec3 c) {
    float warm = smoothstep(0.35, 0.85, c.r);
    return c * (1.0 + warm * f.own[1].w * f.air.z * 0.10 * sin(f.air.w));
}

// Everything goes out before the words begin, and behind a page.
float shows(vec2 p) { return f.own[5].w * (1.0 - smoothstep(f.own[6].x - 90.0, f.own[6].x + 10.0, p.y)); }

vec4 put(vec2 art_px) {
    vec2 pixel = art_px / f.own[0].z + f.own[0].xy;
    return vec4((pixel / f.screen.xy * 2.0 - 1.0) * vec2(1.0, -1.0), 0.0, 1.0);
}
