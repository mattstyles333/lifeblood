// What goes with the strand: its curve, the loose drop of each mark, and who stands on it.
// `f.own`: 0..11 the control points of a cubic B-spline (x, y, half width of the flat face, how far it is turned);
// 12 the time, the pet's x, his feet and height as fractions of the page; 13 his room, and who he is (1 Bloody,
// 2 another, 0 nobody).
#include "stage.glsl"

#define HIGH (f.screen.y / f.screen.x)
#define PIXEL (1.0 / f.screen.x)
#define TIME (f.own[12].x)
#define MARKS (int(f.counts.x + 0.5))
#define HIS_X (f.own[12].y)
#define HIS_FEET (f.own[12].z)
#define HIS_TALL (f.own[12].w)
#define HIS_ROOM (f.own[13].x)
#define HIS_KIND (f.own[13].y)

const int ASK = 1, WORKING = 2, COMING = 3, DONE = 4;
const int PIECES = 9;

vec4 ndc_at(vec2 p) { return vec4(2.0 * p.x - 1.0, 1.0 - 2.0 * p.y / HIGH, 0.5, 1.0); }

// Piece `k` at `t`: the point and all that goes with it, and in `d` and `dd` how fast they change.
vec4 strand_at(int k, float t, out vec4 d, out vec4 dd) {
    vec4 a = f.own[k], b = f.own[k + 1], c = f.own[k + 2], e = f.own[k + 3];
    float u = 1.0 - t, t2 = t * t;
    d = (-u * u * a + (3.0 * t2 - 4.0 * t) * b + (-3.0 * t2 + 2.0 * t + 1.0) * c + t2 * e) * 0.5;
    dd = u * a + (3.0 * t - 2.0) * b + (1.0 - 3.0 * t) * c + t * e;
    return (u * u * u * a + (3.0 * t2 * t - 6.0 * t2 + 4.0) * b + (-3.0 * t2 * t + 3.0 * t2 + 3.0 * t + 1.0) * c + t2 * t * e) / 6.0;
}

// The loose drop of mark `i`, lying on the page just before its words: centre, half width (it is a little flatter than it
// is wide) and how strong. 28 pt before the words' left edge, at the middle of their first line, 28 pt across; where the
// words start too near the edge for that, after them instead. Sizes are pt of a 360 pt wide window.
vec4 drop_of(int i) {
    int kind = int(f.kinds[i].x + 0.5);
    vec4 box = f.boxes[i];
    if ((kind != ASK && kind != COMING) || box.z <= 0.0) return vec4(0);
    float w = f.kinds[i].y * clamp(1.0 - 1.6 * (f.views.z + f.views.w), 0.0, 1.0);
    // On Home the pet asks: there is no drop beside him.
    if (kind == ASK && HIS_KIND > 0.5) w *= mix(1.0, smoothstep(0.0, 1.0, f.views.y), HIS_ROOM);
    float x = box.x - 28.0 / 360.0;
    float size = 14.0 / 360.0;
    if (x < 18.0 / 360.0) x = box.x + box.z + 28.0 / 360.0;
    if (x > 1.0 - 18.0 / 360.0) { // words as wide as the page: a smaller drop in the margin before them
        x = 12.0 / 360.0;
        size = clamp(box.x - x - 3.0 / 360.0, 7.0 / 360.0, size);
    }
    if (kind == ASK) { // a slow heartbeat: two beats and a rest
        float beat = fract(TIME / 1.9);
        vec2 off = (vec2(beat) - vec2(0.08, 0.30)) * 16.0; // below 0 before each beat: squared by hand, not by pow
        size *= 1.0 + 0.10 * (exp(-off.x * off.x) + 0.6 * exp(-off.y * off.y));
    }
    return vec4(x, box.y * HIGH + min(0.5 * box.w * HIGH, 15.0 / 360.0), size, clamp(w, 0.0, 1.0));
}
