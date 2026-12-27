// Dew web's common part: the numbers in the texture, the sway, and where art lands on the screen.
#include "stage.glsl"
#include "web_data.glsl"

#define SHIFT f.own[0].x
// The art's shift across, art px: a window too low for it holds it in the middle.
#define ACROSS f.own[5].x
#define EACH f.own[0].y
#define LEAN f.own[0].zw
#define SECONDS f.own[1].x
#define ASKED f.own[1].y
#define TURNED f.own[1].z
#define CALM f.own[1].w
#define DAY f.own[2].z
#define AGENTS f.own[2].w
#define SHOWN f.own[3].x
#define BATTERY f.own[3].y
#define RAIN f.own[3].z

const vec3 SUN = vec3(1.0, 0.70, 0.36);

// Record `i` of the list that starts at row `at`: eight numbers.
void record(int at, int i, out vec4 a, out vec4 b) {
    ivec2 p = ivec2((i % 270) * 4, at + i / 270);
    vec4 t0 = texelFetch(baked, p, 0), t1 = texelFetch(baked, p + ivec2(1, 0), 0);
    vec4 t2 = texelFetch(baked, p + ivec2(2, 0), 0), t3 = texelFetch(baked, p + ivec2(3, 0), 0);
    // two bytes a number, sixteenths, from -1024
    const vec2 W = vec2(256.0, 1.0) * 255.0 / 16.0;
    a = vec4(dot(t0.rg, W), dot(t0.ba, W), dot(t1.rg, W), dot(t1.ba, W)) - 1024.0;
    b = vec4(dot(t2.rg, W), dot(t2.ba, W), dot(t3.rg, W), dot(t3.ba, W)) - 1024.0;
}

// The status bar's strip stays quiet.
float quiet(float y) {
    float at = (y + SHIFT) / EACH / f.screen.y;
    // In a window too low for the grass the web stops under the figures, above the words.
    return (0.12 + 0.88 * smoothstep(0.035, 0.085, at)) * (1.0 - smoothstep(f.own[5].y, f.own[5].y + 0.05, at));
}

// A window too low for the grass, wider than it is tall.
#define LOW (f.own[5].y < 1.5)
// The words start at this part of the window.
#define WORDS f.own[5].z
// The drop an ask lights (web_pack.py's ASK) stands low on the words' side; a low window has no room there, so it and
// its thread go up beside the figures.
const vec2 ASK = vec2(168.0, 1052.0);
const vec2 ASK_LOW = vec2(40.0, 560.0);

// The figures' light comes from the left and falls softly away to the right.
float fall(float x) { return mix(1.14, 0.72, smoothstep(100.0, 1000.0, x)); }

float chance(float n) { return fract(sin(n * 91.3458) * 47453.5453); }

// The web as one membrane, held at its frame.
vec2 sway(vec2 p) {
    float held = sin(3.14159 * clamp((p.x + 120.0) / 1320.0, 0.0, 1.0)) * sin(3.14159 * clamp((p.y + 100.0) / 1420.0, 0.0, 1.0));
    vec2 d = f.own[4].xy * held;
    d.x += f.own[4].z * held * sin(p.y * 0.0085) * 0.6;
    d.y += f.own[4].z * held * sin(p.x * 0.011);
    // music: slow waves running out from the hub
    float far = length(p - HUB);
    d += f.own[4].w * 2.4 * held * sin(far * 0.045 - SECONDS * 7.0) * (p - HUB) / max(far, 1.0);
    return d + LEAN * vec2(-7.0, 4.0);
}

// The grass in the web's plane bends more the higher it stands.
float bend(float y) {
    float high = clamp((1360.0 - y) / 1360.0, 0.0, 1.0);
    return (f.own[4].x * 1.3 + f.own[4].z) * high * high - LEAN.x * 16.0;
}

vec4 lands(vec2 art) {
    vec2 screen = (art + vec2(ACROSS, SHIFT)) / EACH / f.screen.xy;
    // the stages are drawn y up
    return vec4(screen.x * 2.0 - 1.0, 1.0 - screen.y * 2.0, 0.0, 1.0);
}

#define here() (gl_FragCoord.xy * EACH - vec2(ACROSS, SHIFT))
// The baked grass ends at the art's sides; where those are inside the window it sinks into the dark there.
float sides(float x) { return ACROSS > 0.0 ? smoothstep(0.0, 90.0, x) * (1.0 - smoothstep(990.0, 1080.0, x)) : 1.0; }

// How much of the low sun a place in the web gets: most from the upper right, none under the grass.
float sunlit(vec2 p) {
    float pool = exp(-dot(p - vec2(900.0, 120.0), p - vec2(900.0, 120.0)) / 520000.0);
    float second = exp(-dot(p - vec2(230.0, 620.0), p - vec2(230.0, 620.0)) / 190000.0);
    return clamp(0.16 + pool + 0.55 * second, 0.0, 1.0) * (1.0 - smoothstep(1050.0, 1280.0, p.y));
}

// Which radius carries agent `k`: how bright its run of light is `s` art px from the hub (x), and the bright bead at
// the run's head, `off` art px from the thread (y).
vec2 carried(float group, float s, float off) {
    vec2 lit = vec2(0.0);
    int radii[5] = int[5](9, 2, 12, 5, 0);
    for (int k = 0; k < 5; k++) {
        if (int(group + 0.5) != radii[k]) continue;
        float on = clamp(AGENTS - float(k), 0.0, 1.0);
        float head = CALM > 0.5 ? 330.0 : fract(SECONDS * 0.13 + float(k) * 0.37) * 900.0;
        float d = (s - head) / (s > head ? 14.0 : 190.0);
        lit.x += on * (0.22 + exp(-d * d));
        vec2 g = vec2(off, s - head);
        float rays = exp(-abs(g.x) * 0.9 - abs(g.y) * 0.09) + exp(-abs(g.y) * 0.9 - abs(g.x) * 0.09);
        lit.y += on * (exp(-dot(g, g) / 60.0) * 1.6 + exp(-dot(g, g) / 420.0) * 0.45 + rays * 0.5);
    }
    return lit;
}
