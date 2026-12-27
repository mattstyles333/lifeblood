// Where the figures are cut in the crust, and what the baked atlas holds. Window places are in pixels of a 1080 wide picture ("art pixels").
// own[0]: digits now, digits before (0xHHMM as numbers), how far the minute's change is (1.5 s), flow clock in seconds.
// own[1]: heat 0..1 (charge), working agents, calm, spare.
#include "stage.glsl"
#include "volcano_glyphs.glsl"

const float ART_H = 1600.0;
const vec2 TEX = vec2(1080.0, 2656.0);

float art_scale() { return 1080.0 / f.screen.x; }

// ---- the baked atlas (proto/volcano/pack.py)
// (night, blue hour, height) at an art pixel.
vec3 rock_at(vec2 p) {
    return textureLod(baked, clamp(p, vec2(0.5), vec2(1079.5, ART_H - 0.5)) / TEX, 0.0).rgb;
}

// ---- the figures
// The time on one line: a figure's cell is `wide` art pixels and 1.25 of that tall, figures stand 0.75 of it apart.
struct Line { float wide, tall, left, top; };
// The gap the colon stands in, the colon's middle, the ink of the whole time and half a stroke, in figure cells.
const float ADVANCE = 0.78, GAP = 0.40, DOTS = 1.855, SPAN = 3.50, HALF = 0.129;
const int LAMPS = 5;
Line time_box() {
    vec4 c = f.clock * f.screen.xyxy * art_scale();
    Line l;
    l.wide = min(c.z / SPAN, c.w * 0.94);
    l.tall = l.wide * 1.25;
    l.left = c.x + 0.5 * c.z - DOTS * l.wide;
    l.top = c.y + 0.5 * (c.w - l.tall);
    return l;
}
float cell_left(Line l, int i) { return l.left + l.wide * (ADVANCE * float(i) + (i > 1 ? GAP : 0.0)); }

// A place in a figure: how far inside its opening (art pixels, negative outside), how far along its stroke and across.
// `s2`, `t2` are the same along the next nearest stroke and `w` how much of them to take, so that the flow has no seam
// where two strokes meet.
struct Cut { float d, s, t, s2, t2, w; };
const Cut NOWHERE = Cut(-60.0, 0.0, 0.0, 0.0, 0.0, 0.0);

// How far inside figure `digit` in cell `i` an art pixel is, from the packed distances: what `figure` finds, cheaply.
float inside(Line l, int i, int digit, vec2 p) {
    vec2 at = (p - vec2(cell_left(l, i), l.top)) / l.wide;
    if (digit > 9 || at.x < -0.09 || at.x > 1.09 || at.y < -0.14 || at.y > 1.39) return -60.0;
    vec2 cell = (at + vec2(0.1, 0.15)) / vec2(1.2, 1.55) * vec2(135.0, 200.0);
    vec2 texel = vec2(540.0, ART_H) + vec2(135.0, 200.0) * vec2(digit % 4, digit / 4) + cell;
    return (textureLod(baked, texel / TEX, 0.0).g - 0.75) * 0.6 * l.wide;
}
Cut figure(Line l, int i, int digit, vec2 p) {
    vec2 at = (p - vec2(cell_left(l, i), l.top)) / l.wide;
    float best = 1e9, along = 0.0, across = 0.0, next = 1e9, along2 = 0.0, across2 = 0.0;
    for (int k = FIRST[digit]; k < FIRST[digit + 1]; k++) {
        vec4 g = SEGMENT[k];
        vec2 ab = g.zw - g.xy, q = at - g.xy;
        float u = clamp(dot(q, ab) / dot(ab, ab), 0.0, 1.0);
        vec2 off = q - ab * u;
        // A little square at the ends, as rock breaks.
        float d = mix(length(off), max(abs(off.x), abs(off.y)), 0.55);
        float a_s = ALONG[k] + u * length(ab), a_t = (ab.x * q.y - ab.y * q.x) / length(ab);
        if (d < best) {
            next = best, along2 = along, across2 = across;
            best = d, along = a_s, across = a_t;
        } else if (d < next) next = d, along2 = a_s, across2 = a_t;
    }
    // Each figure's own stretch of the flow.
    float w = 0.5 * smoothstep(0.025, 0.0, next - best);
    float from = 631.0 * float(i);
    return Cut((HALF - best) * l.wide, along * l.wide + from, across * l.wide, along2 * l.wide + from, across2 * l.wide, w);
}
Cut colon(Line l, vec2 p) {
    float x = l.left + l.wide * DOTS;
    vec2 a = p - vec2(x - 0.008 * l.wide, l.top + 0.37 * l.tall), b = p - vec2(x + 0.008 * l.wide, l.top + 0.66 * l.tall);
    vec2 q = dot(a, a) < dot(b, b) ? a : b;
    return Cut(l.wide * 0.125 - mix(length(q), max(abs(q.x), abs(q.y)), 0.4), q.y + 2600.0, q.x, 0.0, 0.0, 0.0);
}
