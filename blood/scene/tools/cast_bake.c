// The glass of Cast time, rendered once. Each shape (the ten digits and one capsule) is a hollow glass solid with a round
// section, inflated from its outline; a ray per sample is split at every surface (air, glass, air) and followed out.
// Made and run by cast_bake.py, which says what comes out. Lengths are atlas texels: x right, y up, z to the eye.
#include <math.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define CW 128
#define CH 160
#define G 4                  // grid points a texel, for the outline and the height
#define GW (CW * G)
#define GH (CH * G)
#define SHAPES 11
#define FAT 3.5              // as the shader grows the font's outline
#define WALL 4.4             // the glass
#define ROUND 0.92           // depth of the section against its width
#define FLAT 19.0            // strokes wider than twice this stop growing thicker
#define TILT_DOWN 0.12       // the eye looks a little down, radians
#define IOR 1.5

typedef struct { double x, y, z; } V;
static V add(V a, V b) { return (V){ a.x + b.x, a.y + b.y, a.z + b.z }; }
static V mul(V a, double s) { return (V){ a.x * s, a.y * s, a.z * s }; }
static double dot(V a, V b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
static V norm(V a) { return mul(a, 1.0 / sqrt(dot(a, a) + 1e-30)); }
static double smooth(double a, double b, double x) {
    double t = (x - a) / (b - a);
    t = t < 0 ? 0 : t > 1 ? 1 : t;
    return t * t * (3 - 2 * t);
}

static float outline[SHAPES][GH][GW]; // signed distance to the grown outline, texels, positive inside
static float outer[GH][GW], inner[GH][GW];

// ---------------------------------------------------------------- the outlines

#define OW (GW * 2)
#define OH (GH * 2)
#define CLOSE 8.0 // texels: inner corners are rounded by this, where an inflated tube would pinch

// Squared distance along one line to the zeros of `f` (Felzenszwalb and Huttenlocher).
static void line(const double *f, double *d, int n) {
    static int v[4096];
    static double z[4097];
    int k = 0;
    v[0] = 0;
    z[0] = -1e30;
    z[1] = 1e30;
    for (int q = 1; q < n; q++) {
        double s;
        for (;;) {
            s = ((f[q] + (double)q * q) - (f[v[k]] + (double)v[k] * v[k])) / (2.0 * (q - v[k]));
            if (s > z[k]) break;
            k--;
        }
        v[++k] = q;
        z[k] = s;
        z[k + 1] = 1e30;
    }
    k = 0;
    for (int q = 0; q < n; q++) {
        while (z[k + 1] < q) k++;
        d[q] = (double)(q - v[k]) * (q - v[k]) + f[v[k]];
    }
}

// Distance in texels from every pixel to the nearest where `mask` is `is`.
static void distance(const uint8_t *mask, int is, float *out) {
    static double f[4096], d[4096], column[OH][OW];
    for (int x = 0; x < OW; x++) {
        for (int y = 0; y < OH; y++) f[y] = mask[y * OW + x] == is ? 0 : 1e12;
        line(f, d, OH);
        for (int y = 0; y < OH; y++) column[y][x] = d[y];
    }
    for (int y = 0; y < OH; y++) {
        line(column[y], d, OW);
        for (int x = 0; x < OW; x++) out[y * OW + x] = (float)(sqrt(d[x]) / (2 * G));
    }
}

// The glyph grown, its inner corners rounded, as a signed distance on the grid, smoothed.
static void rounded_outline(uint8_t *mask, float out[GH][GW], double rounding) {
    static float in[OH * OW], away[OH * OW], next[GH][GW];
    distance(mask, 1, away);
    for (int i = 0; i < OW * OH; i++) mask[i] = mask[i] || away[i] < FAT;
    distance(mask, 1, away);
    for (int i = 0; i < OW * OH; i++) mask[i] = away[i] <= rounding;
    distance(mask, 0, in);
    for (int i = 0; i < OW * OH; i++) mask[i] = in[i] > rounding;
    distance(mask, 0, in);
    distance(mask, 1, away);
    for (int y = 0; y < GH; y++)
        for (int x = 0; x < GW; x++) {
            float sum = 0;
            for (int j = 0; j < 2; j++)
                for (int i = 0; i < 2; i++) {
                    int at = (2 * y + j) * OW + 2 * x + i;
                    sum += in[at] - away[at];
                }
            out[y][x] = 0.25f * sum;
        }
    for (int pass = 0; pass < 20; pass++) {
        for (int y = 0; y < GH; y++)
            for (int x = 1; x < GW - 1; x++) next[y][x] = 0.25f * out[y][x - 1] + 0.5f * out[y][x] + 0.25f * out[y][x + 1];
        for (int y = 1; y < GH - 1; y++)
            for (int x = 1; x < GW - 1; x++) out[y][x] = 0.25f * next[y - 1][x] + 0.5f * next[y][x] + 0.25f * next[y + 1][x];
    }
}

// ---------------------------------------------------------------- inflating

// The height whose root is a round section: its Laplacian is -2 inside the outline and it is 0 on it.
static void inflate(int shape, double shrink, float h[GH][GW]) {
    static float coarse[GH][GW], next[GH][GW], from[GH][GW];
    memcpy(from, outline[shape], sizeof from);
    // The hollow is blown smoother than the skin: eroding a corner would leave a knot in it.
    for (int pass = 0; shrink > 0 && pass < 90; pass++) {
        for (int y = 0; y < GH; y++)
            for (int x = 1; x < GW - 1; x++) next[y][x] = 0.25f * from[y][x - 1] + 0.5f * from[y][x] + 0.25f * from[y][x + 1];
        for (int y = 1; y < GH - 1; y++)
            for (int x = 1; x < GW - 1; x++) from[y][x] = 0.25f * next[y - 1][x] + 0.5f * next[y][x] + 0.25f * next[y + 1][x];
    }
    memset(coarse, 0, sizeof coarse);
    for (int step = 8; step >= 1; step /= 2) {
        int w = GW / step, hh = GH / step;
        double dx = (double)step / G, omega = step > 1 ? 1.9 : 1.92;
        if (step < 8)
            for (int y = 0; y < hh; y++)
                for (int x = 0; x < w; x++) next[y][x] = coarse[y / 2][x / 2];
        else
            memset(next, 0, sizeof next);
        for (int it = 0; it < 900; it++)
            for (int colour = 0; colour < 2; colour++)
                for (int y = 1; y < hh - 1; y++)
                    for (int x = 1 + ((y + colour) & 1); x < w - 1; x += 2) {
                        double d = from[y * step][x * step] - shrink;
                        if (d <= 0) { next[y][x] = 0; continue; }
                        // Where a neighbour is over the edge, the zero lies part way there.
                        double sum = 0, weight = 0;
                        const int nx[4] = { x - 1, x + 1, x, x }, ny[4] = { y, y, y - 1, y + 1 };
                        for (int n = 0; n < 4; n++) {
                            double e = from[ny[n] * step][nx[n] * step] - shrink;
                            if (e > 0) { sum += next[ny[n]][nx[n]]; weight += 1; }
                            else weight += 1.0 / fmax(d / (d - e), 0.08);
                        }
                        double v = (sum + 2 * dx * dx) / weight;
                        next[y][x] += (float)(omega * (v - next[y][x]));
                    }
        memcpy(coarse, next, sizeof next);
    }
    for (int y = 0; y < GH; y++)
        for (int x = 0; x < GW; x++) {
            double d = from[y][x] - shrink;
            double v = d > 0 ? coarse[y][x] : d * 22.0;
            if (v > 0) v = FLAT * FLAT * tanh(v / (FLAT * FLAT));
            h[y][x] = (float)fmax(v, -60.0);
        }
    for (int pass = 0; pass < 14; pass++) {
        for (int y = 0; y < GH; y++)
            for (int x = 1; x < GW - 1; x++) next[y][x] = 0.25f * h[y][x - 1] + 0.5f * h[y][x] + 0.25f * h[y][x + 1];
        for (int y = 1; y < GH - 1; y++)
            for (int x = 1; x < GW - 1; x++) h[y][x] = 0.25f * next[y - 1][x] + 0.5f * next[y][x] + 0.25f * next[y + 1][x];
    }
}

// Cubic B-spline of the height and its slope, so the normals run smoothly. `x`, `y` in texels, y up from the cell's foot.
static double height(float h[GH][GW], double x, double y, double *gx, double *gy) {
    double px = x * G - 0.5, py = (CH - y) * G - 0.5;
    int ix = (int)floor(px), iy = (int)floor(py);
    if (ix < 1 || iy < 1 || ix > GW - 3 || iy > GH - 3) { if (gx) *gx = *gy = 0; return -60; }
    double fx = px - ix, fy = py - iy;
    double wx[4] = { (1 - fx) * (1 - fx) * (1 - fx) / 6, (3 * fx * fx * fx - 6 * fx * fx + 4) / 6,
        (-3 * fx * fx * fx + 3 * fx * fx + 3 * fx + 1) / 6, fx * fx * fx / 6 };
    double wy[4] = { (1 - fy) * (1 - fy) * (1 - fy) / 6, (3 * fy * fy * fy - 6 * fy * fy + 4) / 6,
        (-3 * fy * fy * fy + 3 * fy * fy + 3 * fy + 1) / 6, fy * fy * fy / 6 };
    double dx[4] = { -(1 - fx) * (1 - fx) / 2, (3 * fx * fx - 4 * fx) / 2, (-3 * fx * fx + 2 * fx + 1) / 2, fx * fx / 2 };
    double dy[4] = { -(1 - fy) * (1 - fy) / 2, (3 * fy * fy - 4 * fy) / 2, (-3 * fy * fy + 2 * fy + 1) / 2, fy * fy / 2 };
    double v = 0, sx = 0, sy = 0;
    for (int j = 0; j < 4; j++) {
        double row = 0, slope = 0;
        for (int i = 0; i < 4; i++) {
            double s = h[iy - 1 + j][ix - 1 + i];
            row += wx[i] * s;
            slope += dx[i] * s;
        }
        v += wy[j] * row;
        sx += wy[j] * slope;
        sy += dy[j] * row;
    }
    if (gx) { *gx = sx * G; *gy = -sy * G; }
    return v;
}

static double solid(float h[GH][GW], V p) { return height(h, p.x, p.y, 0, 0) - (p.z / ROUND) * (p.z / ROUND); }
static V normal(float h[GH][GW], V p) {
    double gx, gy;
    height(h, p.x, p.y, &gx, &gy);
    return norm((V){ -gx, -gy, 2 * p.z / (ROUND * ROUND) });
}

// 0 air outside, 1 glass, 2 the air inside.
static int region(V p) {
    if (solid(outer, p) <= 0) return 0;
    return solid(inner, p) > 0 ? 2 : 1;
}

// ---------------------------------------------------------------- the room's lights

static V dir_of(double azimuth, double elevation) {
    const double k = M_PI / 180;
    return (V){ sin(azimuth * k) * cos(elevation * k), sin(elevation * k), cos(azimuth * k) * cos(elevation * k) };
}

// A rectangle of light seen in direction `d`: centre, half width and height as tangents, soft edge.
static double panel(V d, V at, double hw, double hh, double soft, double *u, double *v) {
    V right = norm((V){ at.z, 0, -at.x }), up = norm((V){ at.y * right.z - at.z * right.y, at.z * right.x - at.x * right.z,
        at.x * right.y - at.y * right.x });
    double f = dot(d, at);
    if (f < 0.3) return 0;
    double a = dot(d, right) / f, b = dot(d, up) / f;
    if (u) { *u = a / hw; *v = b / hh; }
    return smooth(hw + soft, hw - soft, fabs(a)) * smooth(hh + soft, hh - soft, fabs(b));
}

static V turned(V d, double yaw) {
    return (V){ d.x * cos(yaw) + d.z * sin(yaw), d.y, -d.x * sin(yaw) + d.z * cos(yaw) };
}

// The window upper left: two panes by three, sharp.
static double window_light(V d) {
    double u = 0, v = 0, lit = panel(d, dir_of(-48, 38), 0.27, 0.40, 0.008, &u, &v);
    if (lit > 0) {
        double bar = smooth(0.05, 0.09, fabs(u)) * smooth(0.035, 0.065, fabs(fabs(v) - 0.34));
        lit *= bar * (0.75 + 0.25 * v);
    }
    // A second, small one, lower: its short bright marks sit on the lower bends.
    double low = panel(d, dir_of(-64, -8), 0.035, 0.16, 0.008, 0, 0);
    return 15.0 * lit + 5.0 * low;
}

// The thin lights: long lines down both sides and over the tops.
static double rim_light(V d) {
    double c = 0;
    double u = 0, v = 0, s;
    // Tall strips, fading to their ends.
    s = panel(d, dir_of(-78, 8), 0.055, 0.85, 0.012, &u, &v);
    c += 6.0 * s * (1 - 0.6 * v * v);
    s = panel(d, dir_of(62, 6), 0.035, 0.75, 0.010, &u, &v);
    c += 4.2 * s * (1 - 0.7 * v * v);
    s = panel(d, dir_of(-128, 12), 0.20, 1.2, 0.06, 0, 0);
    c += 3.0 * s;
    s = panel(d, dir_of(122, 4), 0.16, 1.0, 0.06, 0, 0);
    c += 3.6 * s;
    // Over the top, behind.
    s = panel(d, dir_of(168, 52), 0.9, 0.07, 0.03, 0, 0);
    c += 2.6 * s;
    s = panel(d, dir_of(-6, 68), 0.45, 0.05, 0.012, &u, &v);
    c += 3.0 * s * (1 - 0.7 * u * u);
    // The floor gives a little back.
    c += 0.55 * smooth(-0.55, -0.92, d.y) * smooth(-0.6, 0.2, d.z);
    return c;
}

// ---------------------------------------------------------------- the rays

typedef struct { double light[4], through, ox, oy, depth; } Sample;
static const double YAW[2] = { -0.13, 0.13 };
static const V VIEW = { 0, -0.11971220728891936, -0.9928086358538663 };

static void leaf(Sample *s, V p, V d, double w, V start) {
    double ahead = dot(d, VIEW);
    double straight = smooth(0.80, 0.90, ahead);
    if (straight > 0) {
        // Where it meets a wall behind, against where an unbent ray would have.
        const double back = -34.0;
        double t = (back - p.z) / d.z, t0 = (back - start.z) / VIEW.z;
        double ox = p.x + d.x * t - (start.x + VIEW.x * t0), oy = p.y + d.y * t - (start.y + VIEW.y * t0);
        s->through += w * straight;
        s->ox += w * straight * ox;
        s->oy += w * straight * oy;
    }
    double rest = w * (1 - straight);
    if (rest <= 0) return;
    for (int a = 0; a < 2; a++) {
        V e = turned(d, YAW[a]);
        s->light[a] += rest * window_light(e);
        s->light[2 + a] += rest * rim_light(e);
    }
}

static void follow(Sample *s, V p, V d, int in, double w, int deep, V start) {
    const double step = 0.55;
    double t = 0;
    V q = p;
    int now = in;
    for (;;) {
        q = add(p, mul(d, t + step));
        now = region(q);
        if (now != in) break;
        t += step;
        if (t > 260 || (in == 0 && ((fabs(q.z) > 30 && q.z * d.z > 0) || (q.x < 0 && d.x <= 0) || (q.x > CW && d.x >= 0) || (q.y < 0 && d.y <= 0) || (q.y > CH && d.y >= 0)))) {
            leaf(s, q, d, w, start);
            return;
        }
    }
    double lo = t, hi = t + step;
    for (int i = 0; i < 14; i++) {
        double mid = 0.5 * (lo + hi);
        if (region(add(p, mul(d, mid))) == in) lo = mid; else hi = mid;
    }
    V before = add(p, mul(d, lo)), after = add(p, mul(d, hi));
    int next = region(after);
    V at = add(p, mul(d, 0.5 * (lo + hi)));
    V n = normal(in == 2 || next == 2 ? inner : outer, at);
    if (dot(n, d) > 0) n = mul(n, -1);
    double n1 = in == 1 ? IOR : 1.0, n2 = next == 1 ? IOR : 1.0;
    double ci = -dot(n, d), eta = n1 / n2, k = 1 - eta * eta * (1 - ci * ci);
    double fresnel = 1;
    if (k > 0) {
        double ct = sqrt(k);
        double rs = (n1 * ci - n2 * ct) / (n1 * ci + n2 * ct), rp = (n1 * ct - n2 * ci) / (n1 * ct + n2 * ci);
        fresnel = 0.5 * (rs * rs + rp * rp);
        double on = w * (1 - fresnel);
        if (on > 0.004 && deep < 9)
            follow(s, after, norm(add(mul(d, eta), mul(n, eta * ci - ct))), next, on, deep + 1, start);
    }
    double off = w * fresnel;
    if (off > 0.004 && deep < 9) follow(s, before, norm(add(d, mul(n, 2 * ci))), in, off, deep + 1, start);
}

// The half depth of the air inside, along the eye's ray.
static double cavity(V from) {
    double first = -1, last = 0;
    for (double t = 0; t < 70; t += 0.25) {
        if (solid(inner, add(from, mul(VIEW, t))) > 0) {
            if (first < 0) first = t;
            last = t;
        } else if (first >= 0) break;
    }
    return first < 0 ? 0 : 0.5 * (last - first + 0.25);
}

// ---------------------------------------------------------------- the pictures

static int out_w, out_h, samples;
static float *picture; // out_w * out_h * 8
static int next_row;
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;

static void *rows(void *unused) {
    (void)unused;
    for (;;) {
        pthread_mutex_lock(&lock);
        int y = next_row++;
        pthread_mutex_unlock(&lock);
        if (y >= out_h) return 0;
        for (int x = 0; x < out_w; x++) {
            Sample sum = { { 0 }, 0, 0, 0, 0 };
            for (int j = 0; j < samples; j++)
                for (int i = 0; i < samples; i++) {
                    double tx = (x + (i + 0.5) / samples) * CW / out_w;
                    double ty = CH - (y + (j + 0.5) / samples) * CH / out_h;
                    // The eye's ray that crosses the middle plane at this place.
                    V from = add((V){ tx, ty, 0 }, mul(VIEW, -34.0 / -VIEW.z));
                    follow(&sum, from, VIEW, 0, 1.0, 0, from);
                }
            double n = samples * samples;
            float *to = picture + 8 * (y * out_w + x);
            for (int c = 0; c < 4; c++) to[c] = (float)(sum.light[c] / n);
            to[4] = (float)(sum.ox / fmax(sum.through, 1e-9));
            to[5] = (float)(sum.oy / fmax(sum.through, 1e-9));
            double tx = (x + 0.5) * CW / out_w, ty = CH - (y + 0.5) * CH / out_h;
            to[6] = (float)cavity(add((V){ tx, ty, 0 }, mul(VIEW, -34.0 / -VIEW.z)));
            to[7] = (float)(sum.through / n);
        }
    }
}

// cast_bake GLYPHS OUT WIDTH SAMPLES: reads the digits' pictures (ten OH x OW bytes, 0 or 1), writes 11 shapes of
// WIDTH x WIDTH*CH/CW pixels, 8 floats each: window at two angles, thin lights at two angles, offset x and y (y up),
// half depth of the air inside, share that goes straight through.
int main(int argc, char **argv) {
    if (argc < 5) return 2;
    FILE *in = fopen(argv[1], "rb");
    static uint8_t mask[OH * OW];
    if (!in) return 1;
    for (int d = 0; d < 10; d++) {
        if (fread(mask, 1, sizeof mask, in) != sizeof mask) return 1;
        rounded_outline(mask, outline[d], d == 5 ? 2.0 : CLOSE); // more would bridge the gap in the 5
    }
    fclose(in);
    // The capsule: a bar 124 long and 64 tall in the middle of the cell, for the vessel, the marks and the shelves.
    for (int y = 0; y < GH; y++)
        for (int x = 0; x < GW; x++) {
            double px = (x + 0.5) / G - CW / 2.0, py = (y + 0.5) / G - CH / 2.0;
            double qx = fabs(px) - (62 - 31), qy = fabs(py) - (32 - 31);
            double d = hypot(fmax(qx, 0), fmax(qy, 0)) + fmin(fmax(qx, qy), 0) - 31;
            outline[10][y][x] = (float)-d;
        }
    out_w = atoi(argv[3]);
    out_h = out_w * CH / CW;
    samples = atoi(argv[4]);
    picture = malloc(sizeof(float) * 8 * out_w * out_h);
    FILE *out = fopen(argv[2], "wb");
    if (!picture || !out) return 1;
    int threads = (int)sysconf(_SC_NPROCESSORS_ONLN);
    if (threads > 64) threads = 64;
    for (int s = 0; s < SHAPES; s++) {
        inflate(s, 0.0, outer);
        inflate(s, WALL, inner);
        next_row = 0;
        pthread_t t[64];
        for (int i = 0; i < threads; i++) pthread_create(&t[i], 0, rows, 0);
        for (int i = 0; i < threads; i++) pthread_join(t[i], 0);
        fwrite(picture, sizeof(float) * 8, (size_t)out_w * out_h, out);
        fprintf(stderr, "shape %d\n", s);
    }
    return fclose(out) != 0;
}
