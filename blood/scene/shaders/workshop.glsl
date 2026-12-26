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

// How far the Home building has moved out of the way, in widths.
vec2 home_off() {
    return vec2(-1.35 * smoothstep(0.0, 1.0, f.views.y + f.views.w), 1.15 * tall() * smoothstep(0.0, 1.0, f.views.z));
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

// The sky is covered: less sun comes through. `PET_*` is pet.blood's (tools/shaders.sh). Clear, sun and cold are not.
bool overcast() {
    int w = int(f.who.z);
    return w == PET_RAIN || w == PET_SNOW || w == PET_CLOUD || w == PET_FOG;
}

// Cool from the sky, one soft low sun, warm lamps; at night the moon is where the sun was.
vec3 sky_light() {
    vec3 c = mix(vec3(0.815, 0.795, 0.825), vec3(0.74, 0.67, 0.73), low_sun());
    c = mix(c, vec3(0.110, 0.135, 0.225), night_amount());
    return c + c * f.own[14].rgb; // the season's light
}

vec3 sun_light() {
    vec3 c = mix(vec3(1.0, 0.845, 0.715), vec3(1.10, 0.61, 0.43), low_sun()) * 1.08;
    float cloud = overcast() ? 0.42 : 1.0;
    c = mix(c * cloud, vec3(0.085, 0.140, 0.290) * cloud, night_amount());
    return c + c * f.own[14].rgb;
}

vec3 lamp_light() { return vec3(1.0, 0.655, 0.37) * mix(0.42, 2.6, max(night_amount(), 0.45 * f.mood.x)); }

// Linear light to the screen: a gentle shoulder, so that nothing clips and nothing turns cream.
vec3 shown(vec3 c) {
    vec3 over = max(c - 0.56, 0.0);
    c = min(c, vec3(0.56)) + 0.38 * (1.0 - exp(-over / 0.38));
    return pow(max(c, 0.0), vec3(1.0 / 2.2));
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

// The low sun through the window: two long slanting patches with soft edges, down to the right. `p` in widths, y up,
// from where the Home building stands.
float sun_patch(vec2 p) {
    float u = p.x * 0.85 + p.y / tall() * 1.45;
    float lower = 1.0 - smoothstep(0.09, 0.19, abs(u - 0.67));
    float upper = 1.0 - smoothstep(0.07, 0.17, abs(u - 1.22));
    // The window's glazing bar across the lower one.
    lower *= 1.0 - 0.45 * (1.0 - smoothstep(0.008, 0.040, abs(u - 0.645)));
    float calm = 1.0 - 0.65 * max(f.views.y, max(f.views.z, f.views.w));
    return max(lower, upper) * calm * (1.0 - night_amount());
}

// The plain porcelain wall behind everything, with the window's light falling softly across it; `p` in widths, y up.
vec3 porcelain(vec2 p) {
    float H = tall();
    vec3 wall = vec3(0.600, 0.530, 0.485) * sky_light() * mix(0.76, 1.06, p.y / H) * (1.05 - 0.14 * p.x);
    vec2 q = p - vec2(0.50, H * 0.62) + f.mood.zw * 0.02;
    q.x += q.y * 0.55;
    float sunlit = (1.0 - smoothstep(0.16, 0.46, abs(q.x))) * (1.0 - smoothstep(0.40, 0.95, abs(q.y)));
    wall += wall * sun_light() * (sunlit * 0.18 + sun_patch(p - home_off()) * 0.42);
    wall *= 1.0 + 0.014 * (noise(p * 380.0) - 0.5);
    return shown(wall);
}

// The window: its middle, y up in widths, and its half width and height. Mirrors WINDOW in the bake.
const vec2 WINDOW_HALF = vec2(0.43, 0.37);
const float WINDOW_SQUARE = 2.7;
vec2 window_at() { return vec2(0.50, tall() * (1.0 - f.own[0].z) + WINDOW_HALF.y + 0.004); }

// Where machine `slot` of Home stands (0..3, left to right) and how big it is.
vec2 machine_at(int slot) {
    float n = f.own[3].x + f.own[3].y + f.own[3].z + f.own[3].w;
    float gap = n > 2.5 ? 0.19 : 0.39;
    float first = n > 2.5 ? 0.115 : 0.215 + 0.19 * clamp(2.0 - n, 0.0, 1.0);
    return vec2(first + gap * float(slot), (n > 2.5 ? 0.86 : 1.18) * smoothstep(0.0, 1.0, f.own[3][slot]));
}

// How near a finger's last touch was to a place, fading in a second or two.
float nudge(vec2 p, float reach) {
    vec2 finger = vec2(f.touch.x, 1.0 - f.touch.y) * vec2(1.0, tall());
    return exp(-dot(p - finger, p - finger) * reach) * exp(-f.touch.z * 1.8) * (1.0 - f.counts.z);
}
