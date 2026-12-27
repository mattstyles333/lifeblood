// Shared by Filings' three pipelines. Places are art px of a 1080 x 2340 window, y down.
// own[0]: where art (0, 0) stands on screen (px), art px per screen px, calm. own[1]: lean x, y, seconds, whether anything may shiver.
// own[2]: each figure's digit now (15: none). own[3]: before. own[4]: how far each is through its change, 1 done.
// own[5]: agents, how red the tufts are, the trails' reach (battery), what shows behind a page.
// own[6]: x the art row the words begin at.
#include "stage.glsl"
#include "filings_art.glsl"

float hash(vec2 p) {
    vec3 q = fract(p.xyx * vec3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}

float noise2(vec2 p) {
    vec2 i = floor(p), k = fract(p);
    k = k * k * (3.0 - 2.0 * k);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), k.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + 1.0), k.x), k.y);
}

float day_share() { return 1.0 - clamp(f.who.w, 0.0, 1.0); }

// The grains' light under the lamp as it stands: tilting turns from one bake to the other, and the glints move.
float lamp(vec2 rg) {
    float turn = clamp(0.3 + 0.9 * f.own[1].x + 0.5 * f.own[1].y, 0.0, 1.0);
    float l = mix(rg.x * rg.x, rg.y * rg.y, turn);
    l *= LIGHT_MOST;
    // the clean facets flare: hard sparks on a few grains, the rest left dark
    return l * (1.25 + 2.4 * smoothstep(0.16, 0.75, l));
}

// Iron under a warm low lamp: brown in the dim, near white only in a glint.
vec3 iron(float l) {
    return l * mix(vec3(1.22, 0.95, 0.68), vec3(1.05, 0.98, 0.88), smoothstep(0.08, 0.7, l));
}

// The lamp is warm and low at the left: what is near it is amber and bright, and its light dies across the sheet.
// `x` is an art column.
vec3 warmth(float x) {
    float far = smoothstep(60.0, 900.0, x);
    return mix(vec3(1.30, 0.98, 0.66), vec3(0.86, 0.90, 0.96), far) * mix(1.25, 0.55, far);
}

// A figure's cell is drawn this much narrower than it was baked, so that neighbours stand clear.
const float SQUEEZE = 0.90;

// By daylight from the same side: cooler, flatter, and the iron dark against the sheet.
// near black, with only the clean facets catching the window
vec3 iron_day(float l) { return vec3(0.004, 0.0042, 0.0046) + (l * 0.07 + 0.35 * max(l - 0.45, 0.0)) * vec3(0.95, 0.98, 1.04); }

vec4 sRGB(vec3 c, float a, vec2 at) {
    c = clamp(c, 0.0, 1.0);
    vec3 o = mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
    o += (hash(at) - 0.5) / 255.0 * step(0.006, max(o.r, max(o.g, o.b)));
    return vec4(clamp(o, 0.0, 1.0) * a, a);
}
