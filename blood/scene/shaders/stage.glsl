// Shared by Strand, Cast and Workshop. `StageBlock` mirrors `Shared` in stage.blood; `own` is the kind's 256 bytes,
// `StageFrame.own`. Window places are fractions from the top left.
layout(set = 0, binding = 0, std140) uniform StageBlock {
    mat4 clip;      // the plane z = 0 is the window: x -aspect/2..aspect/2, y -0.5..0.5, y up
    vec4 eye;
    vec4 screen;    // width, height of the picture in pixels, seconds, time of day
    vec4 touch;     // x, y, age in seconds
    vec4 views;     // home, sessions, sheet, other
    vec4 clock;     // x, y, w, h; w 0: no clock
    vec4 digits;    // now, before (0xHHMM as numbers), blend, text factor
    vec4 mood;      // needs you, page, lean x, lean y
    vec4 pet;       // feet, height, busy, shown
    vec4 who;       // pet kind, pet state, weather, night
    vec4 counts;    // marks, agents, calm, the pet's feet across (0.5 with none; `pet.x` is their height)
    vec4 colours[4];
    vec4 boxes[12]; // the marks: x, y, w, h
    vec4 kinds[12]; // their kind (1 ask, 2 working, 3 coming, 4 done, 5 button, 6 floor) and weight
    vec4 power;     // the battery 0..1 (0 not known), charging 0..1 eased
    // ambience.blood: all nothing with no weather known and no music.
    layout(offset = 976) vec4 sky; // rain, snow, cloud, fog
    vec4 air;       // sun, wind, music playing, its slow phase
    vec4 tune;      // the music's colour (linear), how much of it
    layout(offset = 1024) vec4 own[16];
} f;

layout(set = 1, binding = 0) uniform sampler2D atlas;   // the digits: ten cells in a row, a signed distance field
layout(set = 1, binding = 1) uniform sampler2D baked;   // what `<kind>_bake` filled
layout(set = 1, binding = 2) uniform sampler2D earlier; // the half size pass (not in its own shaders)

// Atlas texels from the edge to the ends of the field's range (tools/digits.py), and one cell's size.
const float SPREAD = 16.0;
const vec2 CELL = vec2(128.0, 160.0);

// A digit's signed distance in atlas texels, positive inside, at `at` of its cell (0..1 from the top left). 15 is empty.
float digit_distance(int d, vec2 at) {
    if (d > 9 || any(lessThan(at, vec2(0.0))) || any(greaterThan(at, vec2(1.0)))) return -SPREAD;
    vec2 in_cell = clamp(at, 0.5 / CELL, 1.0 - 0.5 / CELL);
    return (textureLod(atlas, vec2((float(d) + in_cell.x) * 0.1, in_cell.y), 0.0).r - 0.5) * 2.0 * SPREAD;
}

// Distance, and its slope across the cell in texels per texel.
vec3 digit(int d, vec2 at) {
    vec2 e = 1.0 / CELL;
    return vec3(digit_distance(d, at),
        0.5 * (digit_distance(d, at + vec2(e.x, 0.0)) - digit_distance(d, at - vec2(e.x, 0.0))),
        0.5 * (digit_distance(d, at + vec2(0.0, e.y)) - digit_distance(d, at - vec2(0.0, e.y))));
}

// Digit `i` (0..3 of HH:MM) with the minute's change blended in: distance in atlas texels.
float time_distance(int i, vec2 at) {
    int shift = 12 - 4 * i;
    int now = (int(f.digits.x) >> shift) & 15, before = (int(f.digits.y) >> shift) & 15;
    float d = digit_distance(now, at);
    return now == before ? d : mix(digit_distance(before, at), d, smoothstep(0.0, 1.0, f.digits.z));
}

// The time on one line in the clock's box, as coverage at `pixel`.
float time_line(vec2 pixel) {
    if (f.clock.z <= 0.0) return 0.0;
    vec2 size = f.clock.zw * f.screen.xy, from = f.clock.xy * f.screen.xy;
    float wide = min(size.x / 4.4, size.y * CELL.x / CELL.y), tall = wide * CELL.y / CELL.x;
    vec2 at = pixel - from - vec2(0.0, 0.5 * (size.y - tall));
    float ink = 0.0;
    for (int i = 0; i < 4; i++) {
        vec2 cell = vec2(at.x - wide * (float(i) + (i > 1 ? 0.4 : 0.0)), at.y) / vec2(wide, tall);
        ink = max(ink, clamp(time_distance(i, cell) * wide / CELL.x + 0.5, 0.0, 1.0));
    }
    for (int i = 0; i < 2; i++) {
        vec2 dot_at = vec2(wide * 2.2, tall * (0.38 + 0.28 * float(i)));
        ink = max(ink, clamp(wide * 0.09 - length(at - dot_at) + 0.5, 0.0, 1.0));
    }
    return ink;
}

// A plain sign for each mark, for the placeholders: a small bead at the left of its box. Returns coverage and kind.
vec2 mark_dot(vec2 pixel) {
    vec2 found = vec2(0.0);
    for (int i = 0; i < int(f.counts.x + 0.5); i++) {
        if (f.kinds[i].x == 6.0) continue; // a floor is a line, not a sign
        vec4 box = f.boxes[i] * f.screen.xyxy;
        float r = min(box.w * 0.22, f.screen.x * 0.018);
        float cover = clamp(r - length(pixel - vec2(box.x + r, box.y + 0.5 * box.w)) + 0.5, 0.0, 1.0) * f.kinds[i].y;
        if (cover > found.x) found = vec2(cover, f.kinds[i].x);
    }
    return found;
}
