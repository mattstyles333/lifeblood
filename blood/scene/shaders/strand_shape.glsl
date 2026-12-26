// What grows from the strand: the arm of each mark, and the swell the pet grows out of.
#include "strand.glsl"

struct Arm {
    vec2 from, bend, to;
    float root, neck, head, pale, there; // there 0: the mark has no arm
};

vec2 root_of(int i) {
    if (i >= 10) return vec2(f.own[2 * (i - 10)].w, f.own[2 * (i - 10) + 1].w);
    return (i & 1) == 0 ? f.own[11 + i / 2].xy : f.own[11 + i / 2].zw;
}

// The arm of mark `i`. A thing at work has one on Sessions only: on Home it is a bead inside.
Arm arm_of(int i) {
    Arm g = Arm(vec2(0), vec2(0), vec2(0), 0.0, 0.0, 0.0, 0.0, 0.0);
    int kind = int(f.kinds[i].x + 0.5);
    vec4 box = f.boxes[i];
    float w = f.kinds[i].y * clamp(1.0 - 1.6 * (f.views.z + f.views.w), 0.0, 1.0);
    if (kind < ASK || kind > DONE || box.z <= 0.0) return g;
    if (kind == WORKING || kind == DONE) w *= smoothstep(0.0, 1.0, f.views.y);
    // A question and a coming line have no arm: each has a loose drop (`drop_of`).
    if (kind == ASK || kind == COMING) return g;
    if (w <= 0.02) return g;
    float grow = smoothstep(0.0, 1.0, w);
    vec2 from = root_of(i);
    float y = (box.y + 0.5 * box.w) * HIGH;
    float side = box.x + 0.5 * box.z > 0.5 ? 1.0 : -1.0;
    // Rows as wide as the page are reached no further than their names.
    float end = side > 0.0 ? box.x - 0.035 : min(box.x + box.z + 0.035, 0.48);
    vec2 aim = vec2(end, y) - from;
    float far_ = max(length(aim), 1e-4);
    // The arms reach their rows.
    float reach = max(far_, kind == DONE ? 0.19 : 0.15);
    // A strand with no room left beside the words has no arm for them.
    if (aim.x * side <= 0.0) return g;
    g.from = from;
    g.to = from + aim / far_ * reach * grow;
    g.bend = mix(from, g.to, 0.45) + vec2(0.0, 0.060 * grow);
    g.root = (kind == DONE ? 0.045 : 0.095) * grow;
    g.neck = (kind == DONE ? 0.0050 : 0.0200) * grow;
    g.head = (kind == WORKING ? 0.030 : 0.0) * smoothstep(0.55, 1.0, grow);
    g.pale = kind == DONE ? 0.70 : 0.0;
    g.there = 1.0;
    return g;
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
        size *= 1.0 + 0.10 * (exp(-pow((beat - 0.08) * 16.0, 2.0)) + 0.6 * exp(-pow((beat - 0.30) * 16.0, 2.0)));
    }
    return vec4(x, box.y * HIGH + min(0.5 * box.w * HIGH, 15.0 / 360.0), size, clamp(w, 0.0, 1.0));
}

// The hanging drop the strand ends in on Home: centre and radius.
vec3 bulb() { return vec3(f.own[7].w, f.own[8].w, f.own[9].w); }

// The pet's outline and a margin: centre and half sizes, shrunk away when he is not on the strand.
void swell_of(out vec2 centre, out vec2 half_) {
    float tall = HIS_TALL * HIGH, how = f.own[10].z;
    centre = vec2(f.own[10].y, HIS_FEET * HIGH - 0.505 * tall);
    half_ = tall * vec2(0.655, 0.610) * mix(0.55, 1.0, how);
}
