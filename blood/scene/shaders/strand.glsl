// The stage's block, and what Strand makes of it. Places are in window widths from the top left, y down.
// `f.own`: 0..9 the strand's control points (x, y, radius); 10 the time, the pet's x, how much he swells out of it, and
// who is there (1 Bloody, 2 another, 0 nobody); 11..16 where each mark's arm leaves the strand, two marks a row.
#ifndef STRAND_GLSL
#define STRAND_GLSL
#include "stage.glsl"

#define HIGH (f.screen.y / f.screen.x)
#define PIXEL (1.0 / f.screen.x)
#define TIME (f.own[10].x)
#define MARKS (int(f.counts.x + 0.5))
// His feet and height as fractions of the page, kept while he leaves.
#define HIS_FEET (f.own[4].w)
#define HIS_TALL (f.own[5].w)
#define HIS_ROOM (f.own[6].w)

const int ASK = 1, WORKING = 2, COMING = 3, DONE = 4;
// Pieces of the strand; then twelve arms, one a mark; then the swell round the pet.
const int PIECES = 8, SWELL = 20, BULB = 21, BEADS = 6;
// The field keeps distances from `-INSIDE` to `OUTSIDE` widths; its thickness up to `THICK`.
const float OUTSIDE = 0.14, INSIDE = 0.46, THICK = 0.30;
const ivec2 TILES = ivec2(12, 26);

vec4 ndc_at(vec2 p) { return vec4(2.0 * p.x - 1.0, 1.0 - 2.0 * p.y / HIGH, 0.5, 1.0); }

// Piece `k` of the strand as a quadratic curve: its start, its bend and its end, each with the radius there in z.
void strand_piece(int k, out vec3 a, out vec3 b, out vec3 c) {
    b = f.own[k + 1].xyz;
    a = 0.5 * (f.own[k].xyz + b);
    c = 0.5 * (b + f.own[k + 2].xyz);
}
#endif
