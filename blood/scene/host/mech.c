// The pets' cast-metal suit: one mesh made here, its poses, and its two pipelines. It is drawn into the pet's own
// picture with the pet himself inside the porthole (`pet.c`). Nothing of it is on the GPU until it is first worn.
#include "mech.h"

#include <math.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>

#include "mech_spv.h"

// Materials and bones: ../shaders/mech.glsl has the materials.
enum { BODY, IRON, BRASS, CAVITY, GLASS, LAMP, SHADOW, CREAM, RED, PAPER, ALLOY, WOOD, SCREEN, SKIN };
enum { B_BODY, B_DOOR, B_ARM_L, B_ARM_R, B_LEG_L, B_LEG_R, B_STILL, B_HANDS, BONES = 10 };

typedef struct Vertex { float at[3], normal[3]; uint32_t what; float worn; } Vertex;
typedef struct Mesh { Vertex *v; uint32_t *i; uint32_t vertices, indices, room_v, room_i; bool full; } Mesh;
typedef struct V3 { float x, y, z; } V3;
typedef struct Point { float r, h, worn; } Point; // of a turned profile: out from the axis, along it

static V3 v3(float x, float y, float z) { return (V3){ x, y, z }; }
static V3 add(V3 a, V3 b) { return v3(a.x + b.x, a.y + b.y, a.z + b.z); }
static V3 sub(V3 a, V3 b) { return v3(a.x - b.x, a.y - b.y, a.z - b.z); }
static V3 mul(V3 a, float s) { return v3(a.x * s, a.y * s, a.z * s); }
static V3 cross(V3 a, V3 b) { return v3(a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x); }
static float length(V3 a) { return sqrtf(a.x * a.x + a.y * a.y + a.z * a.z); }
static V3 unit(V3 a) { const float l = length(a); return l > 1e-6f ? mul(a, 1.0f / l) : v3(0, 1, 0); }

static uint32_t put(Mesh *m, V3 at, V3 normal, uint32_t what, float worn) {
    if (m->vertices >= m->room_v) { m->full = true; return 0; }
    m->v[m->vertices] = (Vertex){ { at.x, at.y, at.z }, { normal.x, normal.y, normal.z }, what, worn };
    return m->vertices++;
}

static void tri(Mesh *m, uint32_t a, uint32_t b, uint32_t c) {
    if (m->indices + 3 > m->room_i) { m->full = true; return; }
    m->i[m->indices++] = a;
    m->i[m->indices++] = b;
    m->i[m->indices++] = c;
}

// A profile turned about the axis from `origin` along `axis`. `squash` widens the two ways across. `smooth` shares a
// normal across each point of the profile; without it every band is its own, so corners stay crisp.
static void turned(Mesh *m, V3 origin, V3 axis, const Point *p, uint32_t n, uint32_t round, uint32_t mat,
    uint32_t bone, bool smooth, float sx, float sz) {
    const V3 w = unit(axis);
    const V3 u = unit(cross(fabsf(w.z) < 0.9f ? v3(0, 0, 1) : v3(0, 1, 0), w));
    const V3 v = cross(u, w);
    const uint32_t what = mat | bone << 8;
    // Half the sides asked for, ten at the least: the frame's cost goes with the triangles.
    round = round > 20 ? (round + 1) / 2 : 10;
    uint32_t before = 0;
    for (uint32_t band = 0; band + 1 < n; band++) {
        uint32_t rows[2];
        if (smooth && band > 0) rows[0] = before;
        for (uint32_t end = smooth && band > 0 ? 1 : 0; end < 2; end++) {
            const uint32_t at = band + end;
            const uint32_t from = smooth ? (at > 0 ? at - 1 : 0) : band, to = smooth ? (at + 1 < n ? at + 1 : n - 1) : band + 1;
            const float dr = p[to].r - p[from].r, dh = p[to].h - p[from].h;
            const float l = sqrtf(dr * dr + dh * dh);
            const float nr = l > 1e-6f ? dh / l : 1.0f, nh = l > 1e-6f ? -dr / l : 0.0f;
            rows[end] = m->vertices;
            for (uint32_t k = 0; k <= round; k++) {
                const float a = 6.2831853f * (float)k / (float)round, c = cosf(a), s = sinf(a);
                const V3 out = add(mul(u, c * sx), mul(v, s * sz));
                const V3 point = add(origin, add(mul(out, p[at].r), mul(w, p[at].h)));
                const V3 normal = unit(add(mul(add(mul(u, c / sx), mul(v, s / sz)), nr), mul(w, nh)));
                put(m, point, normal, what, p[at].worn);
            }
        }
        for (uint32_t k = 0; k < round; k++) {
            tri(m, rows[0] + k, rows[0] + k + 1, rows[1] + k);
            tri(m, rows[1] + k, rows[0] + k + 1, rows[1] + k + 1);
        }
        before = rows[1];
    }
}

// A rounded limb from `a` to `b`.
static void limb(Mesh *m, V3 a, V3 b, float ra, float rb, uint32_t round, uint32_t mat, uint32_t bone) {
    const float l = length(sub(b, a));
    Point p[16];
    uint32_t n = 0;
    for (uint32_t i = 0; i <= 6; i++) {
        const float t = -1.5707963f + 1.5707963f * (float)i / 6.0f;
        p[n++] = (Point){ ra * cosf(t), ra * sinf(t), 0.0f };
    }
    for (uint32_t i = 0; i <= 6; i++) {
        const float t = 1.5707963f * (float)i / 6.0f;
        p[n++] = (Point){ rb * cosf(t), l + rb * sinf(t), i > 2 ? 0.35f : 0.0f };
    }
    turned(m, a, sub(b, a), p, n, round, mat, bone, true, 1.0f, 1.0f);
}

// A collar or a disc along `axis`, centred on `at`, its two edges rounded off and worn bright.
static void band(Mesh *m, V3 at, V3 axis, float r, float half, float round_off, uint32_t round, uint32_t mat, uint32_t bone) {
    const float e = fminf(round_off, fminf(half, r) * 0.9f), k = 0.29f * e;
    const Point p[] = { { 0.0f, -half, 0.0f }, { r - e, -half, 0.25f }, { r - k, -half + k, 1.0f }, { r, -half + e, 0.45f },
        { r, 0.0f, 0.1f }, { r, half - e, 0.45f }, { r - k, half - k, 1.0f }, { r - e, half, 0.25f }, { 0.0f, half, 0.0f } };
    turned(m, at, axis, p, 9, round, mat, bone, false, 1.0f, 1.0f);
}

// A ring of rounded section, lying across `axis`.
static void ring(Mesh *m, V3 at, V3 axis, float inner, float outer, float half, uint32_t round, uint32_t mat, uint32_t bone) {
    const float e = fminf(half, (outer - inner) * 0.5f) * 0.7f, k = 0.29f * e;
    const Point p[] = { { inner, -half, 0.0f }, { outer - e, -half, 0.2f }, { outer - k, -half + k, 0.6f },
        { outer, -half + e, 0.4f }, { outer, half - e, 0.5f }, { outer - k, half - k, 1.0f }, { outer - e, half, 0.55f },
        { inner + e, half, 0.3f }, { inner + k, half - k, 0.9f }, { inner, half - e, 0.3f }, { inner, -half, 0.0f } };
    turned(m, at, axis, p, 11, round, mat, bone, false, 1.0f, 1.0f);
}

static void bolt(Mesh *m, V3 at, V3 out, float r, uint32_t bone) {
    const Point p[] = { { r * 1.35f, -0.02f, 0.0f }, { r * 1.35f, 0.012f, 0.3f }, { r, 0.016f, 0.2f }, { r * 0.93f, r * 0.55f, 0.7f },
        { r * 0.6f, r * 0.9f, 1.0f }, { 0.0f, r * 1.02f, 0.8f } };
    turned(m, at, out, p, 6, 14, BRASS, bone, false, 1.0f, 1.0f);
}

static void block_of(Mesh *m, V3 at, V3 half, float yaw, uint32_t mat, uint32_t bone) {
    const float c = cosf(yaw), s = sinf(yaw);
    const V3 axis[3] = { { c, 0, -s }, { 0, 1, 0 }, { s, 0, c } };
    const float size[3] = { half.x, half.y, half.z };
    for (uint32_t face = 0; face < 6; face++) {
        const uint32_t a = face / 2, b = (a + 1) % 3, d = (a + 2) % 3;
        const float side = face % 2 ? 1.0f : -1.0f;
        const V3 n = mul(axis[a], side);
        const V3 middle = add(at, mul(n, size[a]));
        uint32_t corner[4];
        for (uint32_t i = 0; i < 4; i++) {
            const float x = i == 1 || i == 2 ? 1.0f : -1.0f, y = i >= 2 ? 1.0f : -1.0f;
            corner[i] = put(m, add(middle, add(mul(axis[b], x * size[b]), mul(axis[d], y * size[d]))), n, mat | bone << 8, 0.2f);
        }
        tri(m, corner[0], corner[1], corner[2]);
        tri(m, corner[0], corner[2], corner[3]);
    }
}

// The body: the middle and half sizes of its ball.
#define MID_Y 2.04f
#define RX 1.58f
#define RY 1.60f
#define RZ 1.42f

static V3 shell(float x, float y) { // the front of the ball at x, y
    const float a = x / RX, b = (y - MID_Y) / RY, c = 1.0f - a * a - b * b;
    return v3(x, y, RZ * sqrtf(c > 0.0f ? c : 0.0f));
}
static V3 shell_out(V3 p) { return unit(v3(p.x / (RX * RX), (p.y - MID_Y) / (RY * RY), p.z / (RZ * RZ))); }

// The porthole's plane, leaning back: `u` across, `v` up it, `w` out of it (../shaders/mech.glsl).
#define PORT_Y 2.42f
#define PORT_Z 1.33f
#define PORT_TILT 0.19f
static V3 port(float u, float v, float w) {
    const float c = cosf(PORT_TILT), s = sinf(PORT_TILT);
    return v3(u, PORT_Y + v * c + w * s, PORT_Z - v * s + w * c);
}

static void build_shadow(Mesh *m) {
    const uint32_t round = 48;
    const uint32_t middle = put(m, v3(0, 0, 0), v3(0, 1, 0), SHADOW | B_STILL << 8, 0.0f);
    const uint32_t first = m->vertices;
    for (uint32_t k = 0; k <= round; k++) {
        const float a = 6.2831853f * (float)k / (float)round;
        put(m, v3(2.05f * cosf(a), 0.0f, 0.95f * sinf(a)), v3(0, 1, 0), SHADOW | B_STILL << 8, 1.0f);
    }
    for (uint32_t k = 0; k < round; k++) tri(m, middle, first + k, first + k + 1);
}

static void build_cavity(Mesh *m) {
    const V3 axis = sub(port(0, 0, 1), port(0, 0, 0));
    const Point p[] = { { 0.92f, 0.0f, 1.0f }, { 0.0f, 0.001f, 0.0f } };
    turned(m, port(0, 0, -0.62f), axis, p, 2, 48, CAVITY, B_BODY, false, 1.0f, 1.0f);
}

static void build_body(Mesh *m) {
    // The ball.
    Point ball[29];
    for (uint32_t i = 0; i <= 28; i++) {
        const float t = -1.5707963f + 3.1415927f * (float)i / 28.0f;
        ball[i] = (Point){ RX * cosf(t), RY * sinf(t), 0.0f };
    }
    turned(m, v3(0, MID_Y, 0), v3(0, 1, 0), ball, 29, 96, BODY, B_BODY, true, 1.0f, RZ / RX);

    // Two chimneys, each on a bolted collar.
    for (int side = -1; side <= 1; side += 2) {
        const float x = (float)side * 0.90f;
        const V3 foot = v3(x * 0.92f, 3.13f, -0.05f), lean = unit(v3((float)side * 0.04f, 1.0f, 0.0f));
        band(m, add(foot, mul(lean, 0.19f)), lean, 0.285f, 0.085f, 0.035f, 40, IRON, B_BODY);
        band(m, add(foot, mul(lean, 0.42f)), lean, 0.175f, 0.20f, 0.02f, 32, IRON, B_BODY);
        ring(m, add(foot, mul(lean, 0.66f)), lean, 0.14f, 0.235f, 0.075f, 40, IRON, B_BODY);
        band(m, add(foot, mul(lean, 0.55f)), lean, 0.11f, 0.02f, 0.01f, 24, IRON, B_BODY);
        for (int k = -1; k <= 1; k++) {
            const float a = 0.75f * (float)k + 0.35f * (float)side;
            const V3 out = v3(sinf(a), 0.0f, cosf(a));
            bolt(m, add(add(foot, mul(lean, 0.19f)), mul(out, 0.28f)), out, 0.035f, B_BODY);
        }
    }

    // The porthole: a deep collar into the ball, the broad bolted ring, and a brass lip round the glass.
    const V3 axis = sub(port(0, 0, 1), port(0, 0, 0));
    const Point collar[] = { { 0.90f, -0.62f, 0.0f }, { 0.90f, -0.06f, 0.2f }, { 0.87f, 0.0f, 0.2f } };
    turned(m, port(0, 0, 0), axis, collar, 3, 80, IRON, B_BODY, true, 1.0f, 1.0f);
    const Point inside[] = { { 0.70f, 0.0f, 0.2f }, { 0.73f, -0.55f, 0.0f } };
    turned(m, port(0, 0, 0), axis, inside, 2, 80, IRON, B_BODY, false, 1.0f, 1.0f);
    ring(m, port(0, 0, 0.02f), axis, 0.70f, 0.95f, 0.075f, 96, IRON, B_BODY);
    ring(m, port(0, 0, 0.085f), axis, 0.915f, 0.955f, 0.022f, 96, BRASS, B_BODY);
    ring(m, port(0, 0, 0.088f), axis, 0.690f, 0.735f, 0.028f, 96, BRASS, B_BODY);
    for (uint32_t i = 0; i < 8; i++) {
        const float a = 6.2831853f * (float)i / 8.0f + 1.5707963f;
        bolt(m, port(0.83f * cosf(a), 0.83f * sinf(a), 0.095f), axis, 0.052f, B_BODY);
    }

    // What the pet works at: a sill across the bottom of the porthole and two levers on it.
    block_of(m, v3(0.0f, 1.80f, 1.02f), v3(0.60f, 0.085f, 0.26f), 0.0f, IRON, B_BODY);
    block_of(m, v3(0.0f, 1.62f, 1.00f), v3(0.58f, 0.10f, 0.22f), 0.0f, IRON, B_BODY);
    for (int side = -1; side <= 1; side += 2) {
        const float x = (float)side * 0.33f;
        band(m, v3(x, 1.91f, 1.27f), v3(0, 1, 0), 0.115f, 0.040f, 0.02f, 24, IRON, B_BODY);
        limb(m, v3(x, 1.93f, 1.27f), v3(x - (float)side * 0.015f, 2.17f, 1.29f), 0.027f, 0.022f, 12, ALLOY, B_BODY);
        limb(m, v3(x - (float)side * 0.016f, 2.18f, 1.29f), v3(x - (float)side * 0.017f, 2.195f, 1.29f), 0.062f, 0.062f, 20, BRASS, B_BODY);
    }

    // His arms out to the knobs, in his own colour: inside, the levers are his to hold.
    for (int side = -1; side <= 1; side += 2) {
        const float x = (float)side;
        limb(m, v3(x * 0.55f, 2.18f, 0.98f), v3(x * 0.44f, 2.07f, 1.22f), 0.125f, 0.105f, 20, SKIN, B_HANDS);
        limb(m, v3(x * 0.44f, 2.07f, 1.22f), v3(x * 0.355f, 2.135f, 1.30f), 0.105f, 0.095f, 20, SKIN, B_HANDS);
    }

    // The core lamp in its bolted bezel.
    const V3 lamp = shell(0.0f, 1.11f);
    const V3 out = unit(v3(0.0f, -0.28f, 1.0f));
    ring(m, add(lamp, mul(out, 0.04f)), out, 0.185f, 0.295f, 0.05f, 48, IRON, B_BODY);
    ring(m, add(lamp, mul(out, 0.085f)), out, 0.176f, 0.208f, 0.022f, 48, BRASS, B_BODY);
    Point lens[9];
    for (uint32_t i = 0; i <= 8; i++) {
        const float t = 1.5707963f * (float)i / 8.0f;
        lens[i] = (Point){ 0.180f * cosf(t), 0.100f * sinf(t), 1.0f - (float)i / 8.0f };
    }
    turned(m, add(lamp, mul(out, 0.05f)), out, lens, 9, 40, LAMP, B_BODY, true, 1.0f, 1.0f);
    for (uint32_t i = 0; i < 4; i++) {
        const float a = 1.5707963f * (float)i;
        bolt(m, add(add(lamp, mul(out, 0.092f)), v3(0.252f * cosf(a), 0.252f * sinf(a), 0.0f)), out, 0.028f, B_BODY);
    }

    // A few bolts along the seams, and the round hatch on his left side.
    for (int side = -1; side <= 1; side += 2) {
        const V3 p = shell((float)side * 1.22f, 2.72f);
        bolt(m, p, shell_out(p), 0.042f, B_BODY);
    }
    const V3 hatch = v3(1.50f, 2.45f, -0.05f), way = unit(v3(1.0f, 0.2f, -0.1f));
    ring(m, hatch, way, 0.12f, 0.31f, 0.10f, 40, IRON, B_BODY);
}

// An arm hanging from its shoulder, and a hand of three thick jointed fingers.
static void build_arm(Mesh *m, float side, uint32_t bone) {
#define X(v) (side * (v))
    const V3 shoulder = v3(X(1.34f), 1.80f, 0.42f), elbow = v3(X(1.66f), 1.46f, 0.50f), wrist = v3(X(1.64f), 1.13f, 0.62f);
    const V3 root = unit(v3(X(1.0f), -0.22f, 0.55f));
    band(m, shoulder, root, 0.33f, 0.14f, 0.06f, 48, IRON, B_BODY); // the collar stays on the body
    ring(m, add(shoulder, mul(root, 0.12f)), root, 0.22f, 0.335f, 0.045f, 48, BRASS, B_BODY);
    for (uint32_t i = 0; i < 5; i++) {
        const float a = 6.2831853f * (float)i / 5.0f + 1.9f;
        const V3 u = unit(cross(v3(0, 1, 0), root)), w = cross(root, u);
        bolt(m, add(add(shoulder, mul(root, 0.165f)), add(mul(u, 0.275f * cosf(a)), mul(w, 0.275f * sinf(a)))), root, 0.033f, B_BODY);
    }
    limb(m, shoulder, elbow, 0.265f, 0.245f, 28, IRON, bone);
    limb(m, elbow, wrist, 0.245f, 0.23f, 24, IRON, bone);
    const V3 fore = unit(sub(wrist, elbow));
    band(m, add(wrist, mul(fore, -0.05f)), fore, 0.302f, 0.100f, 0.035f, 40, IRON, bone);
    ring(m, add(wrist, mul(fore, -0.140f)), fore, 0.23f, 0.308f, 0.018f, 40, BRASS, bone);
    bolt(m, add(add(wrist, mul(fore, -0.05f)), v3(X(0.05f), 0, 0.295f)), v3(0, 0, 1), 0.030f, bone);
    const V3 palm = v3(X(1.62f), 0.90f, 0.70f);
    limb(m, v3(X(1.64f), 1.02f, 0.66f), palm, 0.20f, 0.235f, 24, IRON, bone);
    // Two fingers to the front and a thumb inside, each of two joints curling in.
    const V3 knuckle[3] = { { X(1.75f), 0.86f, 0.80f }, { X(1.48f), 0.86f, 0.80f }, { X(1.44f), 0.96f, 0.56f } };
    const V3 bend[3] = { { X(1.87f), 0.67f, 0.88f }, { X(1.38f), 0.68f, 0.88f }, { X(1.30f), 0.84f, 0.56f } };
    const V3 tip[3] = { { X(1.77f), 0.52f, 0.94f }, { X(1.47f), 0.52f, 0.94f }, { X(1.29f), 0.70f, 0.58f } };
    for (uint32_t i = 0; i < 3; i++) {
        limb(m, knuckle[i], bend[i], 0.138f, 0.128f, 18, IRON, bone);
        limb(m, add(bend[i], mul(sub(tip[i], bend[i]), 0.2f)), tip[i], 0.132f, 0.112f, 18, IRON, bone);
    }
#undef X
}

// A thick leg into a broad round boot.
static void build_leg(Mesh *m, float side, uint32_t bone) {
    const float x = side * 0.74f;
    limb(m, v3(x * 0.84f, 0.92f, 0.05f), v3(x, 0.36f, 0.12f), 0.29f, 0.265f, 32, IRON, bone);
    band(m, v3(x, 0.36f, 0.12f), v3(0, 1, 0), 0.34f, 0.075f, 0.04f, 40, IRON, bone);
    const Point boot[] = { { 0.0f, 0.0f, 0.0f }, { 0.41f, 0.0f, 0.3f }, { 0.455f, 0.035f, 1.0f }, { 0.47f, 0.09f, 0.4f },
        { 0.465f, 0.175f, 0.5f }, { 0.445f, 0.215f, 1.0f }, { 0.40f, 0.245f, 0.3f }, { 0.30f, 0.29f, 0.1f }, { 0.0f, 0.31f, 0.0f } };
    turned(m, v3(x * 1.03f, 0.0f, 0.18f), v3(0, 1, 0), boot, 9, 48, IRON, bone, false, 1.0f, 1.0f);
    ring(m, v3(x * 1.03f, 0.10f, 0.18f), v3(0, 1, 0), 0.40f, 0.478f, 0.012f, 48, BRASS, bone);
    ring(m, v3(x * 1.03f, -0.004f, 0.18f), v3(0, 1, 0), 0.27f, 0.36f, 0.012f, 48, BRASS, bone); // on the sole, seen when he sits
}

// The dome over the porthole, its own bone so that it can swing open. `worn` is 0 in its middle and 1 at its rim.
static void build_glass(Mesh *m) {
    Point dome[17];
    for (uint32_t i = 0; i <= 16; i++) {
        const float t = (float)i / 16.0f, r = 1.0f - t;
        dome[i] = (Point){ 0.705f * r, 0.27f * (1.0f - r * r), r };
    }
    turned(m, port(0, 0, 0.07f), sub(port(0, 0, 1), port(0, 0, 0)), dome, 17, 72, GLASS, B_DOOR, true, 1.0f, 1.0f);
}

#define ROOM_V 80000u
#define ROOM_I 360000u

static bool build(Mesh *m, MechRange ranges[MECH_RANGES]) {
    void (*const make[])(Mesh *) = { build_shadow, build_cavity };
    for (uint32_t i = 0; i < 2; i++) {
        ranges[i].first = m->indices;
        make[i](m);
        ranges[i].count = m->indices - ranges[i].first;
    }
    ranges[MECH_SOLID].first = m->indices;
    build_body(m);
    build_arm(m, -1.0f, B_ARM_L);
    build_arm(m, 1.0f, B_ARM_R);
    build_leg(m, -1.0f, B_LEG_L);
    build_leg(m, 1.0f, B_LEG_R);
    ranges[MECH_SOLID].count = m->indices - ranges[MECH_SOLID].first;
    ranges[MECH_GLASS].first = m->indices;
    build_glass(m);
    ranges[MECH_GLASS].count = m->indices - ranges[MECH_GLASS].first;
    return !m->full;
}

// ---- Poses

typedef struct Bone { float m[3][4]; } Bone;

// Turned by `x`, then `y`, then `z` radians about `pivot`, then moved by `by`, then carried by `parent`.
static Bone bone_of(const Bone *parent, V3 pivot, float x, float y, float z, V3 by) {
    const float cx = cosf(x), sx = sinf(x), cy = cosf(y), sy = sinf(y), cz = cosf(z), sz = sinf(z);
    const float r[3][3] = { { cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx },
        { sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx }, { -sy, cy * sx, cy * cx } };
    const float p[3] = { pivot.x, pivot.y, pivot.z }, t[3] = { by.x, by.y, by.z };
    Bone own, out;
    for (int i = 0; i < 3; i++) {
        for (int j = 0; j < 3; j++) own.m[i][j] = r[i][j];
        own.m[i][3] = p[i] + t[i] - (r[i][0] * p[0] + r[i][1] * p[1] + r[i][2] * p[2]);
    }
    if (!parent) return own;
    for (int i = 0; i < 3; i++)
        for (int j = 0; j < 4; j++)
            out.m[i][j] = parent->m[i][0] * own.m[0][j] + parent->m[i][1] * own.m[1][j] + parent->m[i][2] * own.m[2][j]
                + (j == 3 ? parent->m[i][3] : 0.0f);
    return out;
}

void mech_pose(const MechWish *w, MechPose *out) {
    memset(out, 0, sizeof(*out));
    const bool still = w->calm;
    const float t = still ? 0.0f : w->seconds;
    Bone b[BONES];
    const float breath = still ? 0.0f : 0.014f * sinf(t * (w->asleep ? 1.3f : 2.1f));
    V3 lift = v3(0.0f, breath, 0.0f);
    float lean = 0.0f;
    // Arriving: he drops the last of the way onto his feet, and the porthole swings shut over the pet.
    const float in = w->in < 0.0f ? 0.0f : w->in > 1.0f ? 1.0f : w->in;
    const float land = fminf(in / 0.45f, 1.0f), drop = (1.0f - land) * (1.0f - land) * 0.55f;
    const float shut = fminf(fmaxf((in - 0.55f) / 0.45f, 0.0f), 1.0f);
    const float open = 1.0f - shut * shut * (3.0f - 2.0f * shut);
    lift.y += drop;

    // A walk: one foot lifts and swings forward, then the other. A still picture is caught in mid-stride.
    const float step = still ? 1.5707963f : t * 3.0f;
    const float left = w->pose == MECH_WALK ? fmaxf(sinf(step + 3.1415927f), 0.0f) : 0.0f;
    const float right = w->pose == MECH_WALK ? fmaxf(sinf(step), 0.0f) : 0.0f;
    if (w->pose == MECH_WALK) {
        lean = -0.11f * sinf(step);
        lift.y += 0.07f * fabsf(cosf(step));
    }
    if (w->pose == MECH_SIT) lift.y -= 0.30f;
    b[B_BODY] = bone_of(NULL, v3(0, 0.9f, 0), 0.0f, 0.0f, lean, lift);
    b[B_DOOR] = bone_of(&b[B_BODY], v3(-0.72f, PORT_Y, PORT_Z), 0.0f, -1.9f * open, 0.0f, v3(0, 0, 0));
    float arm_l = 0.0f, arm_r = 0.0f;
    if (w->pose == MECH_WALK) {
        arm_l = -0.55f - 0.18f * sinf(step);
        arm_r = 2.45f + 0.06f * sinf(step * 2.0f); // holding on to the ribbon
    } else if (w->pose == MECH_HOLD) {
        arm_l = -1.45f - (still ? 0.0f : 0.03f * sinf(t * 2.1f)); // toward the time, at his left
    } else if (!still) {
        arm_l = -0.02f * sinf(t * 2.1f);
        arm_r = -arm_l;
    }
    const float ahead = w->pose == MECH_SIT ? -0.50f : 0.0f; // forearms forward, to the table
    b[B_ARM_L] = bone_of(&b[B_BODY], v3(-1.34f, 1.80f, 0.42f), ahead, 0.0f, arm_l, v3(0, 0, 0));
    b[B_ARM_R] = bone_of(&b[B_BODY], v3(1.34f, 1.80f, 0.42f), ahead, 0.0f, arm_r, v3(0, 0, 0));
    if (w->pose == MECH_SIT) {
        // Legs out in front, a little apart, the soles towards us.
        b[B_LEG_L] = bone_of(NULL, v3(-0.64f, 0.90f, 0.05f), -1.35f, -0.25f, 0.0f, v3(-0.02f, -0.42f, 0.95f));
        b[B_LEG_R] = bone_of(NULL, v3(0.64f, 0.90f, 0.05f), -1.35f, 0.25f, 0.0f, v3(0.02f, -0.42f, 0.95f));
    } else {
        b[B_LEG_L] = bone_of(NULL, v3(-0.64f, 0.90f, 0.05f), -0.45f * left, 0.0f, -0.60f * left - (w->pose == MECH_WALK ? 0.12f : 0.0f),
            v3(-0.26f * left, 0.46f * left + drop, 0.0f));
        b[B_LEG_R] = bone_of(NULL, v3(0.64f, 0.90f, 0.05f), -0.45f * right, 0.0f, 0.68f * right + (w->pose == MECH_WALK ? 0.12f : 0.0f),
            v3(0.30f * right, 0.52f * right + drop, 0.0f));
    }
    b[B_STILL] = bone_of(NULL, v3(0, 0, 0), 0.0f, 0.0f, 0.0f, v3(0, 0, 0));
    // His arms in the porthole: with the body, and out of sight while he isn't in there or is a pet with none.
    b[B_HANDS] = w->hands && in > 0.55f ? b[B_BODY] : (Bone){ 0 };
    for (int i = B_HANDS + 1; i < BONES; i++) b[i] = b[B_STILL];
    memcpy(out->bones, b, sizeof(b));
    out->lift = lift.y;
    out->lean = lean;
    out->lamp = w->asleep ? 0.16f : still ? 1.0f : 0.88f + 0.12f * sinf(t * 2.6f);
    out->open = open;
}

// ---- The GPU

static const VkVertexInputBindingDescription BINDING = { 0, sizeof(Vertex), VK_VERTEX_INPUT_RATE_VERTEX };
static const VkVertexInputAttributeDescription ATTRIBUTES[4] = {
    { 0, 0, VK_FORMAT_R32G32B32_SFLOAT, offsetof(Vertex, at) }, { 1, 0, VK_FORMAT_R32G32B32_SFLOAT, offsetof(Vertex, normal) },
    { 2, 0, VK_FORMAT_R32_UINT, offsetof(Vertex, what) }, { 3, 0, VK_FORMAT_R32_SFLOAT, offsetof(Vertex, worn) } };

#define MECH_ROOM 1024u // MechBlock up to a multiple of every GPU's alignment

bool mech_open(Gpu *g) {
    MechGpu *p = &g->pet.mech;
    if (p->ready) return true;
    Mesh m = { .v = malloc(ROOM_V * sizeof(Vertex)), .i = malloc(ROOM_I * sizeof(uint32_t)), .room_v = ROOM_V, .room_i = ROOM_I };
    bool ok = m.v && m.i && build(&m, p->ranges)
        && gpu_buffer(g, m.vertices * sizeof(Vertex), VK_BUFFER_USAGE_VERTEX_BUFFER_BIT, false, &p->vertices)
        && gpu_buffer(g, m.indices * sizeof(uint32_t), VK_BUFFER_USAGE_INDEX_BUFFER_BIT, false, &p->indices);
    if (ok) {
        memcpy(p->vertices.mapped, m.v, m.vertices * sizeof(Vertex));
        memcpy(p->indices.mapped, m.i, m.indices * sizeof(uint32_t));
    }
    free(m.v);
    free(m.i);
    for (uint32_t slot = 0; ok && slot < SLOTS; slot++) {
        ok = gpu_buffer(g, (VkDeviceSize)(MECH_ROOM + PET_ROOM) * SCENE_KINDS, VK_BUFFER_USAGE_UNIFORM_BUFFER_BIT, false,
            &p->blocks[slot]);
    }
    if (!ok) return false;
    const VkDescriptorPoolSize sizes = { VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, 2u * SLOTS * SCENE_KINDS };
    const VkDescriptorPoolCreateInfo pool = { .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
        .maxSets = 2u * SLOTS * SCENE_KINDS, .poolSizeCount = 1, .pPoolSizes = &sizes };
    if (g->CreateDescriptorPool(g->device, &pool, NULL, &p->descriptors) != VK_SUCCESS) return false;
    for (uint32_t slot = 0; slot < SLOTS; slot++) {
        for (uint32_t i = 0; i < 2u * SCENE_KINDS; i++) {
            const bool inner = i >= SCENE_KINDS;
            VkDescriptorSet *set = inner ? &p->inner[slot][i - SCENE_KINDS] : &p->sets[slot][i];
            const VkDescriptorSetAllocateInfo about = { .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
                .descriptorPool = p->descriptors, .descriptorSetCount = 1, .pSetLayouts = &g->pet.block_layout };
            if (g->AllocateDescriptorSets(g->device, &about, set) != VK_SUCCESS) return false;
            const VkDescriptorBufferInfo where = { p->blocks[slot].buffer,
                inner ? (VkDeviceSize)MECH_ROOM * SCENE_KINDS + (VkDeviceSize)PET_ROOM * (i - SCENE_KINDS)
                      : (VkDeviceSize)MECH_ROOM * i,
                inner ? PET_BLOCK : sizeof(MechBlock) };
            const VkWriteDescriptorSet write = { .sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet = *set,
                .descriptorCount = 1, .descriptorType = VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, .pBufferInfo = &where };
            g->UpdateDescriptorSets(g->device, 1, &write, 0, NULL);
        }
    }
    const VkPipelineVertexInputStateCreateInfo input = { .sType = VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO,
        .vertexBindingDescriptionCount = 1, .pVertexBindingDescriptions = &BINDING, .vertexAttributeDescriptionCount = 4,
        .pVertexAttributeDescriptions = ATTRIBUTES };
    // The pet's own layout: its set is one uniform block, which is all the suit reads.
    if (!pet_pipeline(g, SPV_MECH_VERT, sizeof(SPV_MECH_VERT), SPV_MECH_FRAG, sizeof(SPV_MECH_FRAG), &input, true,
            &p->solid)
        || !pet_pipeline(g, SPV_MECH_VERT, sizeof(SPV_MECH_VERT), SPV_MECH_FRAG, sizeof(SPV_MECH_FRAG), &input, false,
            &p->flat)) return false;
    p->ready = true;
    return true;
}

void mech_begin(Gpu *g, uint32_t kind, const MechBlock *block, const uint8_t *inner) {
    MechGpu *p = &g->pet.mech;
    uint8_t *at = p->blocks[g->slot].mapped;
    memcpy(at + MECH_ROOM * kind, block, sizeof(*block));
    memcpy(at + MECH_ROOM * SCENE_KINDS + PET_ROOM * kind, inner, PET_BLOCK);
}

void mech_draw(Gpu *g, VkCommandBuffer c, uint32_t kind, uint32_t range) {
    MechGpu *p = &g->pet.mech;
    const bool solid = range == MECH_SOLID;
    const VkDeviceSize none = 0;
    g->CmdBindPipeline(c, VK_PIPELINE_BIND_POINT_GRAPHICS, solid ? p->solid : p->flat);
    g->CmdBindDescriptorSets(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->pet.layout, 0, 1, &p->sets[g->slot][kind], 0, NULL);
    g->CmdBindVertexBuffers(c, 0, 1, &p->vertices.buffer, &none);
    g->CmdBindIndexBuffer(c, p->indices.buffer, 0, VK_INDEX_TYPE_UINT32);
    g->CmdDrawIndexed(c, p->ranges[range].count, 1, p->ranges[range].first, 0, 0);
    g->pet.triangles += p->ranges[range].count / 3;
}

void mech_close(Gpu *g) {
    MechGpu *p = &g->pet.mech;
    if (p->solid) g->DestroyPipeline(g->device, p->solid, NULL);
    if (p->flat) g->DestroyPipeline(g->device, p->flat, NULL);
    if (p->descriptors) g->DestroyDescriptorPool(g->device, p->descriptors, NULL);
    for (uint32_t slot = 0; slot < SLOTS; slot++) gpu_buffer_close(g, &p->blocks[slot]);
    gpu_buffer_close(g, &p->vertices);
    gpu_buffer_close(g, &p->indices);
    *p = (MechGpu){ 0 };
}
