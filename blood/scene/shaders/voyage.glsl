// Voyage: what its three passes share. `f.own`, filled by `Voyage.frame` in ../voyage.blood, pixels from the top left:
//   0..11  up to six bodies, far first: (centre, radius, kind) then (seed, tilt, ringed, presence)
//   12     the peeling escort 0..1 (1: gone), escorts in formation, where the road of coming worlds ends
//   13     unused three, then how much road there is
//   14     towards the sun (x right, y up, z to the eye), how dim the sky is behind the interface
//   15     the ship: centre, pixels a model unit, roll
#include "stage.glsl"

precision highp float;
precision highp int;

#define SUN normalize(f.own[14].xyz)
#define DIM f.own[14].w
#define SHIP f.own[15]
#define CLOUDY (f.who.z == float(PET_CLOUD) || f.who.z == float(PET_FOG))
#define RAINY (f.who.z == float(PET_RAIN) || f.who.z == float(PET_SNOW))

float hash1(float n) { return fract(sin(n * 12.9898 + 4.1414) * 43758.5453); }

// A corner of the quad `gl_VertexIndex / 6`, each -1 or 1. For vertex shaders.
#define corner() vec2(gl_VertexIndex % 6 == 1 || gl_VertexIndex % 6 == 2 || gl_VertexIndex % 6 == 4 ? 1.0 : -1.0, \
    gl_VertexIndex % 6 == 2 || gl_VertexIndex % 6 == 4 || gl_VertexIndex % 6 == 5 ? 1.0 : -1.0)

vec4 to_clip(vec2 px) { return vec4(px.x / f.screen.x * 2.0 - 1.0, 1.0 - px.y / f.screen.y * 2.0, 0.0, 1.0); }

// The maps of the one texture, as `../voyage_bake.blood` lays them: a place in pixels and a size.
const vec2 VTEX = vec2(3072.0, 2064.0);
// The moon's tone lies in the giant's fourth channel.
const vec4 GIANT = vec4(0.0, 0.0, 1536.0, 768.0), RUSTS = vec4(1536.0, 0.0, 1536.0, 768.0), OCEANS = vec4(0.0, 768.0, 1536.0, 768.0);
const vec4 MOON_SMALL = vec4(512.0, 1536.0, 1024.0, 512.0), NOISES = vec4(0.0, 1536.0, 512.0, 512.0), SUNS = vec4(1536.0, 1536.0, 256.0, 256.0);
const vec4 OCEAN_SMALL = vec4(1792.0, 1536.0, 256.0, 128.0), RUST_SMALL = vec4(1792.0, 1664.0, 256.0, 128.0), RINGS = vec4(0.0, 2048.0, 1024.0, 16.0);
// The host shows the first frames before the maps are made; until then this texel is black.
#define MAPS (texelFetch(baked, ivec2(2600, 2056), 0).a > 0.5)

// Map `m` at `uv`, which goes round.
vec4 chart(vec4 m, vec2 uv) {
    vec2 at = clamp(fract(uv) * m.zw, vec2(0.5), m.zw - 0.5);
    return textureLod(baked, (m.xy + at) / VTEX, 0.0);
}
// R cloud noise, G fine noise, B the noise drawn out by itself, A grain. It tiles.
vec4 land(vec2 uv) { return chart(NOISES, uv); }

// One sun, top right of the picture: this way across the screen (y up) from anything in it. `z` says how far round
// towards our own side it lights a thing.
const vec2 SUNWARD = vec2(0.52, 0.854);
vec3 key(float z) { return vec3(SUNWARD * sqrt(1.0 - z * z), z); }

// The sun's colour: gold when it stands low, pale when it is behind us, cold behind the worlds.
vec3 sunlight() {
    vec3 l = SUN;
    float low = 1.0 - smoothstep(0.1, 0.6, abs(l.y));
    vec3 c = mix(vec3(1.0, 0.92, 0.80), vec3(1.0, 0.68, 0.40), low * step(-0.2, l.z));
    return mix(c, vec3(0.80, 0.86, 1.0), 1.0 - smoothstep(-0.6, -0.1, l.z));
}

// How far `px` lies in the ship's shadow, thrown onto whatever it passes.
float ship_shadow(vec2 px) {
    vec2 c = SHIP.xy + vec2(-SUNWARD.x, SUNWARD.y) * 1.7 * SHIP.z; // away from the sun
    vec2 e = (px - c) / SHIP.z;
    float hull = length(e / vec2(1.10, 0.44)), dome = length((e - vec2(-0.1, -0.46)) / vec2(0.50));
    return (1.0 - smoothstep(0.88, 1.14, min(hull, dome))) * f.views.x;
}

// The pilot's seat: the window's middle in art pixels, and between art and screen pixels. The cockpit hangs a little
// under the top, clear of the status bar, drawn small enough to leave the words the foot of the screen, and leans a
// little with the phone. `voyage.blood` places the worlds and Bloody by the same numbers.
const vec2 SEAT_PANE = vec2(570.0, 900.0);
const float SEAT_SMALL = 0.88, SEAT_DROP = 0.005;
vec2 seat_shift() { return vec2(-f.mood.z, f.mood.w) * 22.0; }
// On a screen shorter than a phone of 9:19.5 it is drawn smaller, so that the lamps stay above the words.
float seat_scale() {
    float small = clamp(SEAT_SMALL - (2.14 - f.screen.y / f.screen.x) * 1.2, 0.5, SEAT_SMALL);
    return min(f.screen.x / 1080.0 * small, f.screen.y * 0.00054);
}
vec2 seat_px(vec2 art) { return (art + seat_shift() - vec2(570.0, 0.0)) * seat_scale() + vec2(0.5 * f.screen.x, SEAT_DROP * f.screen.y); }
vec2 seat_art(vec2 px) { return (px - vec2(0.5 * f.screen.x, SEAT_DROP * f.screen.y)) / seat_scale() + vec2(570.0, 0.0) - seat_shift(); }

vec3 shown(vec3 linear) { return pow(max(linear, 0.0), vec3(1.0 / 2.2)); }
