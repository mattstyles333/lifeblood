// The stage's block, and what Strand makes of it. Places are in window widths from the top left, y down; z is towards the
// eye. `f.own`: the curve's twelve points (x, y, radius, height), then the flow and the finger.
#ifndef STRAND_GLSL
#define STRAND_GLSL
#include "stage.glsl"

#define HIGH (f.screen.y / f.screen.x)
#define PIXEL (1.0 / f.screen.x)
#define TIME (f.own[12].x)
#define MARKS (int(f.counts.x + 0.5))

const float FLAT = 0.82; // the liquid rests a little flat
const int BRANCHES_FROM = 65536;

vec4 clip_at(vec3 p) { return vec4(2.0 * p.x - 1.0, 1.0 - 2.0 * p.y / HIGH, 0.5 - 1.2 * p.z, 1.0); }
#endif
