// What the workshop's shaders share. `own`: anchors (0..2), machines there (3), running (4), turned (5).
#include "stage.glsl"

const float EYE_D = 3.2;

// The window's height in its own widths.
float tall() { return f.screen.y / f.screen.x; }

// The eye stands near the top of the window, so the floors are seen from above, and leans a little with the hand.
vec3 eye() { return vec3(0.5 + f.mood.z * 0.09, tall() * 0.98 + f.mood.w * 0.09, EYE_D); }

// A place in the workshop (x in widths from the left, y up from the foot, z towards the eye) on the screen. The plane
// z = 0 is the window itself, where the words are, and stays put.
vec4 project(vec3 p) {
    vec3 e = eye();
    float w = (EYE_D - p.z) / EYE_D;
    vec2 seen = e.xy + (p.xy - e.xy) / w;
    vec2 ndc = vec2(seen.x, seen.y / tall()) * 2.0 - 1.0;
    float depth = clamp((1.2 - p.z) / 2.4, 0.0, 1.0);
    return vec4(ndc * w, depth * w, w);
}

// The hour's light: how dark it is, and how low the sun.
float night_amount() {
    float h = f.screen.w * 24.0;
    float dark = max(1.0 - smoothstep(5.0, 7.5, h), smoothstep(18.0, 20.5, h));
    return max(dark, f.who.w > 0.5 ? 1.0 : 0.0);
}

float low_sun() {
    float h = f.screen.w * 24.0;
    return (1.0 - smoothstep(6.5, 10.0, h)) + smoothstep(15.0, 18.5, h);
}

vec3 sky_light() {
    vec3 c = mix(vec3(1.02, 1.00, 0.985), vec3(0.96, 0.86, 0.80), low_sun());
    return mix(c, vec3(0.100, 0.102, 0.140), night_amount());
}

vec3 sun_light() {
    vec3 c = mix(vec3(1.0, 0.91, 0.74), vec3(1.15, 0.62, 0.32), low_sun());
    float cloud = f.who.z >= 1.0 && f.who.z <= 4.0 ? 0.35 : 1.0;
    return c * 0.62 * cloud * (1.0 - night_amount());
}

vec3 lamp_light() { return vec3(1.0, 0.66, 0.34) * mix(0.10, 2.1, night_amount()); }

// Linear light to the screen: the top is rolled off so nothing clips.
vec3 shown(vec3 c) {
    vec3 over = max(c - 0.72, 0.0);
    c = min(c, vec3(0.72)) + 0.27 * (1.0 - exp(-over / 0.27));
    return pow(c, vec3(1.0 / 2.2));
}

float hash(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

float noise(vec2 p) {
    vec2 i = floor(p), t = fract(p);
    t = t * t * (3.0 - 2.0 * t);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), t.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), t.x), t.y);
}

// How far the Home building has moved out of the way, in widths.
vec2 home_off() {
    return vec2(-1.35 * smoothstep(0.0, 1.0, f.views.y + f.views.w), 1.15 * tall() * smoothstep(0.0, 1.0, f.views.z));
}
