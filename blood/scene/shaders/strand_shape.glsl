// Where the strand and what grows from it are. Catmull-Rom through the twelve points; a mark's branch is a bent path from
// the point level with it, and a bead is a ball that rides on the strand.
#include "strand.glsl"

const int ASK = 1, WORKING = 2, COMING = 3, DONE = 4;
// Rows of the grid each thing is made of.
const int RINGS = 220, ROUND = 24, TWIG_RINGS = 28, TWIG_ROUND = 20;

vec4 point(int i) {
    if (i < 0) return 2.0 * f.own[0] - f.own[1];
    if (i > 11) return 2.0 * f.own[11] - f.own[10];
    return f.own[i];
}

// The curve at u in 0..11, and how it changes with u: a cubic B-spline, so the liquid never has a corner.
vec4 curve(float u, out vec4 along) {
    int k = clamp(int(floor(u)), 0, 10);
    float t = u - float(k), v = 1.0 - t;
    vec4 p0 = point(k - 1), p1 = point(k), p2 = point(k + 1), p3 = point(k + 2);
    along = 0.5 * (-v * v * p0 + (3.0 * t * t - 4.0 * t) * p1 + (-3.0 * t * t + 2.0 * t + 1.0) * p2 + t * t * p3);
    return (v * v * v * p0 + (3.0 * t * t * t - 6.0 * t * t + 4.0) * p1
        + (-3.0 * t * t * t + 3.0 * t * t + 3.0 * t + 1.0) * p2 + t * t * t * p3) / 6.0;
}

// Slow thick swells that travel down it.
float swollen(float u) {
    float t = TIME;
    return 1.0 + 0.060 * sin(u * 3.9 - t * 0.75) * sin(u * 1.9 - t * 0.31 + 1.3);
}

// The point level with `y`. The curve runs downward wherever marks are shown.
float level(float y) {
    float lo = 0.0, hi = 11.0;
    vec4 d;
    for (int i = 0; i < 9; i++) {
        float m = 0.5 * (lo + hi);
        if (curve(m, d).y < y) lo = m; else hi = m;
    }
    return 0.5 * (lo + hi);
}

struct Grown {
    vec3 from, bend, to;
    float root, neck, head, len, kind, weight, face;
};

float g_head(int kind) { return kind == ASK ? 0.066 : kind == DONE ? 0.018 : kind == WORKING ? 0.042 : 0.066; }

// Branch of mark `i`: weight 0 if it has none.
Grown branch_of(int i) {
    Grown g = Grown(vec3(0), vec3(0), vec3(0), 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.1);
    int kind = int(f.kinds[i].x + 0.5);
    vec4 b = f.boxes[i];
    float high = HIGH, w = f.kinds[i].y * clamp(1.0 - 1.6 * (f.views.z + f.views.w), 0.0, 1.0);
    if (kind < ASK || kind > DONE || b.z <= 0.0 || w <= 0.02) return g;
    if (kind == WORKING) w *= smoothstep(0.0, 1.0, f.views.y); // on Home it is a bead instead
    float mid = (b.y + 0.5 * b.w) * high;
    vec4 d;
    float u = level(mid - 0.035);
    vec4 at = curve(u, d);
    float side = b.x + 0.5 * b.z > at.x ? 1.0 : -1.0;
    float tip_x = side > 0.0 ? b.x - 0.035 : b.x + b.z + 0.035;
    float reach = clamp((tip_x - at.x) * side, 0.02, 0.46);
    // Already past the box: only a short bud, turned to it.
    tip_x = at.x + side * max(reach, at.z + g_head(kind) * (kind == COMING ? 0.40 : 0.90));
    // Where it leaves the strand it is well inside it, so it never cuts through the strand's face.
    g.root = min(kind == ASK ? 0.085 : kind == DONE ? 0.012 : 0.100, at.z * 0.85);
    g.neck = kind == ASK ? 0.050 : kind == DONE ? 0.0085 : kind == WORKING ? 0.024 : 0.050;
    g.head = g_head(kind);
    if (kind == ASK) { // a slow heartbeat: two beats and a rest
        float beat = fract(TIME / 1.9);
        float thump = exp(-pow((beat - 0.08) * 16.0, 2.0)) + 0.6 * exp(-pow((beat - 0.30) * 16.0, 2.0));
        g.head *= 1.0 + 0.16 * thump;
        g.neck *= 1.0 + 0.22 * thump;
    }
    float grow = smoothstep(0.0, 1.0, w);
    g.from = vec3(at.x, at.y, at.w);
    vec3 tip = vec3(tip_x, mid, at.w - 0.012);
    g.to = mix(g.from, tip, grow);
    g.bend = vec3(mix(g.from.x, g.to.x, 0.30), g.to.y + 0.008, mix(g.from.z, g.to.z, 0.5));
    g.len = distance(g.from, g.bend) + distance(g.bend, g.to);
    g.head *= sqrt(grow);
    g.neck *= sqrt(grow);
    g.root *= sqrt(grow);
    g.kind = float(kind);
    g.weight = grow;
    g.face = at.z;
    return g;
}

// Its radius `s` along from the root.
float thick(Grown g, float s) {
    float d = max(g.len - s, 0.0);
    // Widest where it leaves the strand's face, so it rises out of it like a drop being drawn.
    float neck = g.neck + (g.root - g.neck) * exp(-s / max(0.085, 0.45 * g.len))
        + 0.026 * g.weight * (g.kind == float(DONE) ? 0.0 : 1.0) * exp(-max(s - g.face, 0.0) / 0.045) * smoothstep(0.0, g.face, s);
    if (g.head <= 0.0) return neck * smoothstep(0.0, 0.03, d);
    float ball = d < 2.0 * g.head ? sqrt(max(g.head * g.head - (d - g.head) * (d - g.head), 0.0)) : 0.0;
    float stem = neck * smoothstep(g.head * 0.6, g.head * 1.8, d);
    float k = 0.030, h = clamp(0.5 + 0.5 * (ball - stem) / k, 0.0, 1.0);
    return mix(stem, ball, h) + k * h * (1.0 - h) * smoothstep(0.0, 0.01, d);
}

// The bead travelling inside for mark `i` while it is worked on and Home is up: x, y, radius, how strong.
vec4 bead_of(int i) {
    int kind = int(f.kinds[i].x + 0.5);
    float w = f.kinds[i].y * f.views.x;
    if (kind != WORKING || w <= 0.0) return vec4(0);
    int which = 0;
    for (int k = 0; k < i; k++) if (int(f.kinds[k].x + 0.5) == WORKING) which++;
    float t = fract(TIME * 0.11 + float(which) * 0.155);
    // Down the upper run, from the top of the window to where it pours into him.
    float u = 0.75 + 1.75 * t;
    vec4 d;
    vec4 at = curve(u, d);
    vec2 side = normalize(vec2(d.y, -d.x));
    float r = at.z * swollen(u);
    float size = 0.034 * smoothstep(0.0, 0.12, t) * smoothstep(1.0, 0.86, t);
    return vec4(at.xy + side * r * (which % 2 == 0 ? -0.15 : 0.18), size, clamp(w, 0.0, 1.0));
}
