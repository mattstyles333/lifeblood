// Where the figures are cut in the crust, and what the baked atlas holds. Window places are in pixels of a 1080 wide picture ("art pixels").
// own[0]: digits now, digits before (0xHHMM as numbers), how far the minute's change is (1.5 s), flow clock in seconds.
// own[1]: heat 0..1 (charge), working agents, calm, spare.
#include "stage.glsl"

const float ART_H = 1600.0;
const vec2 TEX = vec2(1080.0, 4080.0);

float art_scale() { return 1080.0 / f.screen.x; }

// ---- the baked atlas (proto/volcano/pack.py)
// (night, blue hour, height) at an art pixel.
vec3 rock_at(vec2 p) {
    return textureLod(baked, clamp(p, vec2(0.5), vec2(1079.5, ART_H - 0.5)) / TEX, 0.0).rgb;
}

// ---- the figures
// The time on one line: a figure's width is `wide` art pixels and it stands 1.25 of that tall, figures 0.78 of it apart.
struct Line { float wide, tall, left, top; };
// The gap the colon stands in, the colon's middle and the ink of the whole time, in figure widths.
const float ADVANCE = 0.78, GAP = 0.40, DOTS = 1.855, SPAN = 3.50;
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

// Each figure (10 the colon) is baked in a cell of its own: proto/volcano/figures.py. 287 of its pixels to a figure's
// width, its corner at -0.125, -0.10 of it.
const vec2 FIG_CELL = vec2(360.0, 420.0);
const float BAKED_WIDE = 287.0;
struct Cut { int digit; vec2 at; float d; };
const Cut NOWHERE = Cut(-1, vec2(0.0), -48.0);
vec4 cell_at(int digit, vec2 at) {
    vec2 texel = vec2(360 * (digit % 3), 2400 + 420 * (digit / 3)) + clamp(at, vec2(0.5), FIG_CELL - 0.5);
    return textureLod(baked, texel / TEX, 0.0);
}
// Which way the melt runs there, slower where it wells up.
vec2 flow_at(int digit, vec2 at) {
    vec2 texel = vec2(540 + 120 * (digit % 4), 1600 + 140 * (digit / 4)) + clamp(at / 3.0, vec2(0.5), vec2(119.5, 139.5));
    return textureLod(baked, texel / TEX, 0.0).gb * 2.0 - 1.0;
}
// Figure `digit` whose width starts at `left`, at art pixel p: how far inside its opening (art pixels of the baking).
Cut figure(Line l, float left, int digit, vec2 p) {
    vec2 at = ((p - vec2(left, l.top)) / l.wide - vec2(-0.125, -0.10)) * BAKED_WIDE;
    if (digit > 10 || at.x < 0.0 || at.y < 0.0 || at.x > FIG_CELL.x || at.y > FIG_CELL.y) return NOWHERE;
    return Cut(digit, at, (cell_at(digit, at).a - 0.5) * 96.0);
}
Cut colon(Line l, vec2 p) { return figure(l, l.left + l.wide * (DOTS - 0.52), 10, p); }
