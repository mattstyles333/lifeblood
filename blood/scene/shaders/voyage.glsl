// Voyage: what its three passes share. `f.own`, filled by `Voyage.frame` in ../voyage.blood, pixels from the top left:
//   0..11  six bodies, far first: (centre, radius, kind) then (seed, tilt, ringed, presence)
//   12     the peeling escort 0..1 (1: gone), escorts in formation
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

// The sun's colour: gold when it stands low, pale when it is behind us, cold behind the worlds.
vec3 sunlight() {
    vec3 l = SUN;
    float low = 1.0 - smoothstep(0.1, 0.6, abs(l.y));
    vec3 c = mix(vec3(1.0, 0.95, 0.88), vec3(1.0, 0.66, 0.36), low * step(-0.2, l.z));
    return mix(c, vec3(0.80, 0.86, 1.0), smoothstep(-0.1, -0.6, l.z));
}

vec3 shown(vec3 linear) { return pow(max(linear, 0.0), vec3(1.0 / 2.2)); }
