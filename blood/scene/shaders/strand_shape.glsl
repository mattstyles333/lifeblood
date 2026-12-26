// What goes with the strand: the loose drop of each mark, and the swell the pet grows out of.
#include "strand.glsl"

// The loose drop of mark `i`, lying on the page just before its words: centre, half width (it is a little flatter than it
// is wide) and how strong. 28 pt before the words' left edge, at the middle of their first line, 28 pt across; where the
// words start too near the edge for that, after them instead. Sizes are pt of a 360 pt wide window.
vec4 drop_of(int i) {
    int kind = int(f.kinds[i].x + 0.5);
    vec4 box = f.boxes[i];
    if ((kind != ASK && kind != COMING) || box.z <= 0.0) return vec4(0);
    float w = f.kinds[i].y * clamp(1.0 - 1.6 * (f.views.z + f.views.w), 0.0, 1.0);
    // On Home the pet asks: there is no drop beside him.
    if (kind == ASK && f.own[10].w > 0.5) w *= mix(1.0, smoothstep(0.0, 1.0, f.views.y), HIS_ROOM);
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

// The pet's outline and a margin: centre and half sizes, shrunk away when he is not on the strand.
void swell_of(out vec2 centre, out vec2 half_) {
    float tall = HIS_TALL * HIGH, how = f.own[10].z;
    centre = vec2(f.own[10].y, HIS_FEET * HIGH - 0.505 * tall);
    half_ = tall * vec2(0.655, 0.610) * mix(0.55, 1.0, how);
}
