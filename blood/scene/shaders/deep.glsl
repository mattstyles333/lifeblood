// Deep: what its three pipelines share. `deep.blood` says what is in `own`.
//   own[0]  jellyfish: place, size        own[1]  its axis, the beat's phase
//   own[2]  time, agents 0..1, needs you, how near the glass      own[3]  minute 0..1, daylight, touch age, swipe
//   own[4..13] the chain behind the bell  own[14] time shown, time left, fish a figure, fish a dot
//   own[15].x how much of it shows: less behind a page's words
//   own[15].y 1 at large text  own[15].z how far the shoal has swum
#include "stage.glsl"

const float TAU = 6.28318531;
const int SLOT_ROW = 40, PICTURE_ROW = 64, ART_ROW = 576;
const vec3 SUN = normalize(vec3(0.45, 0.80, 0.42));

float hash(float n) { return fract(sin(n * 12.9898 + 4.1414) * 43758.5453); }

// The noise of `deep_bake_skin`: four sizes of grain, tiling.
vec4 grain(vec2 at) {
    vec2 in_tile = fract(at) * 511.0 + 0.5;
    return textureLod(baked, (in_tile + vec2(0.0, float(PICTURE_ROW))) / vec2(textureSize(baked, 0)), 0.0);
}

float aspect() { return f.screen.x / f.screen.y; }
