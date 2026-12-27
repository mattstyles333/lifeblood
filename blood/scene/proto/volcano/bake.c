// The crust of Volcano: a height field of pahoehoe (flow lobes, ropes laid one by one, wrinkles, cooling cracks, broken
// plates), seen by a tilted camera, written out as geometry only. No light is baked: the shader lights it live.
//   cc -O2 -fopenmp -o bake bake.c -lm && ./bake OUT_DIR [seed]
// Writes crust.rgba (TEX_W x TEX_H): the upper ART_H rows are per screen pixel (normal x, normal y, occlusion, gloss);
// under them, at half size, (height, broken-plate number, glassiness, crack).
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { ART_W = 1080, ART_H = 1600, TEX_W = 1080, TEX_H = 2400 };
// The ground in metres. x across, y away from the camera, z up.
#define CELL 0.00125f
#define X0 (-1.2f)
#define Y0 (-1.1f)
enum { GW = 1920, GH = 2560 };

// The camera: looks down at PITCH, AWAY metres from the point of the ground it sees at (540, ANCHOR).
#define PITCH 0.80f
#define AWAY 2.25f
#define FOCAL 2250.0f
#define ANCHOR 760.0f

static float *H, *GLOSS, *AO, *CRACK, *SOFT;

static uint32_t rng_state = 1;
static float rnd(void) {
    rng_state ^= rng_state << 13; rng_state ^= rng_state >> 17; rng_state ^= rng_state << 5;
    return (float)(rng_state >> 8) / 16777216.0f;
}
static float range(float a, float b) { return a + (b - a) * rnd(); }

static float hash2(int x, int y, int s) {
    uint32_t h = (uint32_t)x * 374761393u + (uint32_t)y * 668265263u + (uint32_t)s * 2246822519u;
    h = (h ^ (h >> 13)) * 1274126177u;
    return (float)((h ^ (h >> 16)) >> 8) / 16777216.0f;
}
static float smooth(float t) { return t * t * (3 - 2 * t); }
static float clampf(float v, float a, float b) { return v < a ? a : v > b ? b : v; }
static float step3(float a, float b, float x) { return smooth(clampf((x - a) / (b - a), 0, 1)); }
static float noise(float x, float y, int s) {
    float fx = floorf(x), fy = floorf(y);
    int ix = (int)fx, iy = (int)fy;
    float u = smooth(x - fx), v = smooth(y - fy);
    float a = hash2(ix, iy, s), b = hash2(ix + 1, iy, s), c = hash2(ix, iy + 1, s), d = hash2(ix + 1, iy + 1, s);
    return (a + (b - a) * u) * (1 - v) + (c + (d - c) * u) * v;
}
static float fbm(float x, float y, int s, int octaves) {
    float sum = 0, a = 0.5f;
    for (int i = 0; i < octaves; i++) {
        sum += a * (noise(x, y, s + i * 17) - 0.5f);
        float nx = 1.6f * x - 1.2f * y, ny = 1.2f * x + 1.6f * y;
        x = nx; y = ny; a *= 0.5f;
    }
    return sum * 2;
}
// Voronoi: distance to the nearest point, to the border between the two nearest, and the cell's own number.
static void voronoi(float x, float y, int s, float *edge, float *id, float *cx, float *cy) {
    int ix = (int)floorf(x), iy = (int)floorf(y);
    float best = 1e9f, bx = 0, by = 0; int bi = 0, bj = 0;
    for (int j = -1; j <= 1; j++)
        for (int i = -1; i <= 1; i++) {
            float px = (float)(ix + i) + hash2(ix + i, iy + j, s), py = (float)(iy + j) + hash2(ix + i, iy + j, s + 1);
            float d = (px - x) * (px - x) + (py - y) * (py - y);
            if (d < best) { best = d; bx = px; by = py; bi = ix + i; bj = iy + j; }
        }
    float nearest = 1e9f;
    for (int j = -2; j <= 2; j++)
        for (int i = -2; i <= 2; i++) {
            float px = (float)(ix + i) + hash2(ix + i, iy + j, s), py = (float)(iy + j) + hash2(ix + i, iy + j, s + 1);
            float dx = px - bx, dy = py - by, l = sqrtf(dx * dx + dy * dy);
            if (l < 1e-4f) continue;
            float d = ((0.5f * (bx + px) - x) * dx + (0.5f * (by + py) - y) * dy) / l;
            if (d < nearest) nearest = d;
        }
    *edge = nearest;
    *id = hash2(bi, bj, s + 2);
    if (cx) { *cx = bx; *cy = by; }
}

// ------------------------------------------------------------------------------------------------ flows

typedef struct Lobe {
    float cx, cy;      // middle
    float ang;         // the way it flowed
    float rl, rw;      // half length along the flow, half width
    float high;        // how much it stands over what it covers
    int ropes;         // wrinkled into ropes, or a smooth toe
    float spacing;     // rope spacing
    float bow;         // how far the ropes' middles run ahead of their ends
    float gloss;
    int seed;
} Lobe;

static float sample_h(float x, float y) {
    int i = (int)((x - X0) / CELL), j = (int)((y - Y0) / CELL);
    if (i < 0) i = 0; if (j < 0) j = 0; if (i >= GW) i = GW - 1; if (j >= GH) j = GH - 1;
    return H[(size_t)j * GW + i];
}

// The ground with its small shapes smoothed away, over a box of cells: what a young flow comes to rest on.
static void settle_under(int i0, int j0, int i1, int j1) {
    enum { R = 34 };
    static float *mid;
    if (!mid) mid = malloc(sizeof(float) * GW * GH);
    #pragma omp parallel for
    for (int j = j0; j <= j1; j++) {
        const float *row = H + (size_t)j * GW;
        float sum = 0;
        for (int k = i0 - R; k <= i0 + R; k++) sum += row[k < 0 ? 0 : k >= GW ? GW - 1 : k];
        for (int i = i0; i <= i1; i++) {
            mid[(size_t)j * GW + i] = sum / (2 * R + 1);
            int in = i + R + 1, out = i - R;
            sum += row[in >= GW ? GW - 1 : in] - row[out < 0 ? 0 : out];
        }
    }
    #pragma omp parallel for
    for (int i = i0; i <= i1; i++) {
        float sum = 0;
        for (int k = j0 - R; k <= j0 + R; k++) sum += mid[(size_t)(k < j0 ? j0 : k > j1 ? j1 : k) * GW + i];
        for (int j = j0; j <= j1; j++) {
            SOFT[(size_t)j * GW + i] = sum / (2 * R + 1);
            int in = j + R + 1, out = j - R;
            sum += mid[(size_t)(in > j1 ? j1 : in) * GW + i] - mid[(size_t)(out < j0 ? j0 : out) * GW + i];
        }
    }
}

#define MAX_ROPES 96
static void lay(const Lobe *l) {
    float ca = cosf(l->ang), sa = sinf(l->ang);
    // The ropes: each its own place along the flow, width and height.
    float at[MAX_ROPES], wide[MAX_ROPES], tall[MAX_ROPES];
    int n = 0;
    rng_state = (uint32_t)l->seed * 2654435761u | 1u;
    for (float s = -l->rl - 0.3f; s < l->rl + 0.3f && n < MAX_ROPES; n++) {
        // Ropes come in trains: a few thick ones, then thinner.
        float big = 0.55f + 0.9f * noise(s * 7.0f, 3.1f, l->seed);
        float w = l->spacing * big * range(0.6f, 1.45f);
        at[n] = s + 0.5f * w;
        wide[n] = w * range(0.56f, 0.72f);
        tall[n] = w * range(0.36f, 0.66f);
        s += w * range(0.86f, 1.12f);
    }
    float base = sample_h(l->cx, l->cy);
    float reach = (l->rl > l->rw ? l->rl : l->rw) * 1.45f;
    int i0 = (int)((l->cx - reach - X0) / CELL), i1 = (int)((l->cx + reach - X0) / CELL);
    int j0 = (int)((l->cy - reach - Y0) / CELL), j1 = (int)((l->cy + reach - Y0) / CELL);
    if (i0 < 0) i0 = 0; if (j0 < 0) j0 = 0; if (i1 >= GW) i1 = GW - 1; if (j1 >= GH) j1 = GH - 1;
    settle_under(i0, j0, i1, j1);
    #pragma omp parallel for schedule(dynamic, 8)
    for (int j = j0; j <= j1; j++)
        for (int i = i0; i <= i1; i++) {
            float x = X0 + i * CELL, y = Y0 + j * CELL;
            float dx = x - l->cx, dy = y - l->cy;
            float s = dx * ca + dy * sa, t = -dx * sa + dy * ca;
            float rs = s / l->rl, rt = t / l->rw;
            // A ragged, lobed outline.
            float edge = sqrtf(rs * rs + rt * rt) - 1.0f
                + 0.36f * fbm(x * 7.0f, y * 7.0f, l->seed + 3, 4) + 0.10f * fbm(x * 31.0f, y * 31.0f, l->seed + 4, 3);
            if (edge >= 0) continue;
            float in = -edge * (l->rl < l->rw ? l->rl : l->rw); // metres inside, roughly
            // The margin: steep and round, a toe of chilled rock.
            float round = sqrtf(1.0f - powf(1.0f - clampf(in / (l->high * 3.2f), 0, 1), 2));
            float dome = l->high * round * (0.82f + 0.36f * fbm(x * 4.0f, y * 4.0f, l->seed + 5, 3));
            float z = dome;
            float gloss = l->gloss, crack = 0;
            // Flow coordinate: bent into arcs, then pushed about by the viscous crust itself.
            float u = s + l->bow * t * t / (l->rw + 0.01f) - 0.5f * l->bow * l->rw
                + 0.060f * fbm(x * 4.5f, y * 4.5f, l->seed + 6, 3) + 0.010f * fbm(x * 19.0f, y * 19.0f, l->seed + 7, 3);
            u = -u;
            if (l->ropes) {
                float best = 0, second = 0, along = 0;
                for (int k = 0; k < n; k++) {
                    float d0 = u - at[k];
                    if (d0 < -2.5f * wide[k] || d0 > 2.5f * wide[k]) continue;
                    // Each rope wanders, swells and thins out on its own.
                    float d = d0 + wide[k] * 0.55f * fbm(t * 9.0f, (float)k * 7.3f, l->seed + 8, 3);
                    float fat = 0.45f + 1.1f * noise(t * 6.5f, (float)k * 3.9f, l->seed + 9);
                    float w = wide[k] * (0.75f + 0.25f * fat);
                    float q = d / w;
                    if (q <= -1 || q >= 1) continue;
                    // The downstream face is steeper than the other.
                    float shape = powf(1.0f - q * q, 0.62f) * (1.0f - 0.22f * q);
                    float v = tall[k] * clampf(fat, 0, 1.25f) * shape;
                    if (v > best) { second = best; best = v; along = q; } else if (v > second) second = v;
                }
                float patch = step3(0.0f, l->high * 1.5f, in) * (0.55f + 0.45f * step3(0.25f, 0.55f, noise(x * 5.5f, y * 5.5f, l->seed + 10)));
                z += (best + 0.12f * second) * patch;
                // Wrinkles of the skin, riding the ropes and running the same way.
                float wu = u + 0.012f * fbm(x * 28.0f, y * 28.0f, l->seed + 11, 3) + along * 0.004f;
                float wr = noise(wu * 165.0f, t * 9.0f, l->seed + 12), wr2 = noise(wu * 360.0f, t * 22.0f, l->seed + 13);
                float wp = step3(0.25f, 0.75f, noise(x * 9.0f, y * 9.0f, l->seed + 14));
                z += ((1.0f - fabsf(2 * wr - 1)) * 0.0024f + (1.0f - fabsf(2 * wr2 - 1)) * 0.0009f) * (0.25f + 0.75f * wp) * patch;
                gloss *= 0.8f + 0.4f * wp;
            } else {
                // A smooth toe: stretched skin, fine lines along the flow.
                float tu = t + 0.02f * fbm(x * 12.0f, y * 12.0f, l->seed + 15, 3);
                float wr = noise(tu * 190.0f, s * 11.0f, l->seed + 16);
                z += (1.0f - fabsf(2 * wr - 1)) * 0.0017f * step3(0.2f, 0.7f, noise(x * 8.0f, y * 8.0f, l->seed + 17));
                z += 0.012f * fbm(x * 9.0f, y * 9.0f, l->seed + 18, 4) * round;
                gloss = gloss * 1.15f;
            }
            // Cooling cracks across the skin: few, thin, sharp.
            float ve, id, wx = 0.018f * fbm(x * 23.0f, y * 23.0f, 91, 3), wy = 0.018f * fbm(x * 23.0f, y * 23.0f, 92, 3);
            voronoi((x + wx) * 8.0f, (y + wy) * 8.0f, l->seed + 19, &ve, &id, NULL, NULL);
            float open = step3(0.66f, 0.80f, noise(x * 6.0f, y * 6.0f, l->seed + 20)) * (l->ropes ? 0.5f : 1.0f);
            float cr = (1.0f - step3(0.0f, 0.020f, ve)) * open;
            z -= 0.004f * cr;
            crack = cr;
            size_t c = (size_t)j * GW + i;
            // What is covered shows no more, but the young flow drapes over its shape.
            float under = H[c];
            float want = base * 0.10f + SOFT[c] * 0.90f + z;
            float cover = step3(0.0f, 0.016f, in);
            float nz = under + (want - under) * cover;
            H[c] = nz;
            if (cover > 0.5f) { GLOSS[c] = gloss; CRACK[c] = crack; }
        }
}

// Broken slabs: angular plates of crust with thickness, tipped every way, piled where the flow broke.
static void slabs(float x, float y, float rx, float ry, int count, float size, int seed) {
    rng_state = (uint32_t)seed * 2654435761u | 1u;
    for (int k = 0; k < count; k++) {
        float cx = x + range(-rx, rx), cy = y + range(-ry, ry);
        float r = size * range(0.45f, 1.5f), thick = size * range(0.08f, 0.2f);
        float tx = range(-0.4f, 0.4f), ty = range(-0.4f, 0.4f);
        float px[9], py[9]; int m = 5 + (int)(rnd() * 4);
        for (int e = 0; e < m; e++) {
            float a = 6.28318f * (e + range(-0.3f, 0.3f)) / m, rr = r * range(0.6f, 1.15f);
            px[e] = rr * cosf(a); py[e] = rr * sinf(a);
        }
        float base = sample_h(cx, cy) + thick * range(0.2f, 0.8f);
        float gl = range(0.25f, 0.8f);
        for (int j = (int)((cy - 1.5f * r - Y0) / CELL); j <= (int)((cy + 1.5f * r - Y0) / CELL); j++)
            for (int i = (int)((cx - 1.5f * r - X0) / CELL); i <= (int)((cx + 1.5f * r - X0) / CELL); i++) {
                if (i < 0 || j < 0 || i >= GW || j >= GH) continue;
                float dx = X0 + i * CELL - cx, dy = Y0 + j * CELL - cy;
                float wob = 0.004f * fbm((cx + dx) * 60.0f, (cy + dy) * 60.0f, seed, 3);
                float in = 1e9f;
                for (int e = 0; e < m; e++) {
                    float ax = px[e], ay = py[e], bx = px[(e + 1) % m], by = py[(e + 1) % m];
                    float ex = bx - ax, ey = by - ay, l = sqrtf(ex * ex + ey * ey);
                    float d = (ex * (dy - ay) - ey * (dx - ax)) / l;
                    if (d < in) in = d;
                }
                in += wob;
                if (in <= 0) continue;
                float z = base + tx * dx + ty * dy + 0.004f * fbm((cx + dx) * 30.0f, (cy + dy) * 30.0f, seed + 1, 4)
                    - 0.006f * (1 - step3(0.0f, 0.007f, in));
                // Ropes it carried before it broke.
                float u = dx * cosf(k * 2.4f) + dy * sinf(k * 2.4f) + 0.012f * fbm(dx * 25.0f, dy * 25.0f, seed + 2, 3);
                float wr = noise(u * 70.0f, (float)k, seed + 3);
                z += (1 - fabsf(2 * wr - 1)) * 0.0045f;
                size_t c = (size_t)j * GW + i;
                if (z > H[c]) { H[c] = z; GLOSS[c] = gl; CRACK[c] = 0; }
            }
    }
}

// A rope of folded skin: a round bead along y = y0 + bend (x - mid)^2 + slope (x - mid), `half` wide and as good as that
// tall, swelling and thinning, fading out at its ends.
typedef struct Rope { float x0, x1, y0, mid, bend, slope, half; } Rope;
static void rope(const Rope *r, int seed) {
    int i0 = (int)((r->x0 - X0) / CELL), i1 = (int)((r->x1 - X0) / CELL);
    if (i0 < 0) i0 = 0; if (i1 >= GW) i1 = GW - 1;
    float soft[GW];
    for (int i = i0; i <= i1; i++) {
        float x = X0 + i * CELL, dx = x - r->mid;
        float y = r->y0 + r->bend * dx * dx + r->slope * dx + 0.035f * fbm(x * 4.0f, (float)seed, seed, 3);
        int j = (int)((y - Y0) / CELL);
        soft[i] = j >= 0 && j < GH ? SOFT[(size_t)j * GW + i] : 0;
    }
    // What it rests on, with the small shapes taken out.
    float level[GW];
    for (int i = i0; i <= i1; i++) {
        float sum = 0; int n = 0;
        for (int k = i - 60; k <= i + 60; k += 4) if (k >= i0 && k <= i1) { sum += soft[k]; n++; }
        level[i] = sum / n;
    }
    #pragma omp parallel for
    for (int i = i0; i <= i1; i++) {
        float x = X0 + i * CELL, dx = x - r->mid;
        float yc = r->y0 + r->bend * dx * dx + r->slope * dx + 0.035f * fbm(x * 4.0f, (float)seed, seed, 3);
        float dyc = 2 * r->bend * dx + r->slope, lean = 1.0f / sqrtf(1 + dyc * dyc);
        float end = step3(0, 0.22f, x - r->x0) * step3(0, 0.22f, r->x1 - x);
        float w = r->half * (0.70f + 0.62f * noise(x * 4.3f, (float)seed * 1.7f, seed + 1)) * (0.25f + 0.75f * end);
        int j0 = (int)((yc - 2.5f * w / lean - Y0) / CELL), j1 = (int)((yc + 2.5f * w / lean - Y0) / CELL);
        for (int j = j0 < 0 ? 0 : j0; j <= j1 && j < GH; j++) {
            float y = Y0 + j * CELL;
            float d = (y - yc) * lean + w * 0.12f * fbm(x * 11.0f, y * 11.0f, seed + 2, 3);
            float q = d / w;
            if (q <= -1.25f || q >= 1.25f) continue;
            // Round, the near face steeper, with a soft foot.
            float round = q > -1 && q < 1 ? powf(1.0f - q * q, 0.55f) : 0;
            // Fine folds along it.
            float fold = noise((d + 0.008f * fbm(x * 9.0f, y * 9.0f, seed + 3, 3)) * 150.0f, x * 7.0f, seed + 4);
            float z = level[i] + w * 0.86f * round * end + 0.0016f * (1 - fabsf(2 * fold - 1)) * round
                - 0.004f * (1.0f - step3(0.0f, 0.25f, 1.25f - fabsf(q)));
            size_t c = (size_t)j * GW + i;
            if (round > 0 && z > H[c]) { H[c] = z; GLOSS[c] = 0.78f + 0.3f * noise(x * 7.0f, y * 7.0f, seed + 5); CRACK[c] = 0; }
        }
    }
}

static void build(int seed) {
    #pragma omp parallel for
    for (int j = 0; j < GH; j++)
        for (int i = 0; i < GW; i++) {
            size_t c = (size_t)j * GW + i;
            float x = X0 + i * CELL, y = Y0 + j * CELL;
            H[c] = 0.030f * fbm(x * 2.2f, y * 2.2f, seed, 3);
            GLOSS[c] = 0.55f; CRACK[c] = 0;
        }
    int s = seed * 100 + 1;
    // The ground under the ropes: smooth swollen toes.
    rng_state = (uint32_t)seed * 7919u | 1u;
    Lobe old[46];
    for (int k = 0; k < 46; k++)
        old[k] = (Lobe){ range(-1.1f, 1.1f), range(-1.0f, 1.9f), -1.57f + range(-0.9f, 0.9f), range(0.14f, 0.30f),
            range(0.10f, 0.24f), range(0.014f, 0.030f), 0, 0.04f, 0.5f, range(0.5f, 0.8f), s + k * 31 };
    for (int k = 0; k < 46; k++) lay(&old[k]);
    memcpy(SOFT, H, sizeof(float) * GW * GH);
    rng_state = (uint32_t)seed * 104729u | 1u;
    Rope all[128];
    int n = 0;
    // Before the figures: one great sheet of folds, bellying toward us, thick and few.
    for (float y = -0.235f; y > -0.95f && n < 60; ) {
        float half = range(0.019f, 0.037f);
        all[n++] = (Rope){ range(-1.2f, -0.55f), range(0.55f, 1.2f), y, range(0.0f, 0.16f), range(0.42f, 0.70f), range(-0.10f, 0.02f), half };
        y -= half * range(1.55f, 2.3f);
    }
    // Under the time: the folds run on behind it.
    for (float y = -0.20f; y < 0.27f && n < 96; ) {
        float half = range(0.016f, 0.030f);
        all[n++] = (Rope){ range(-1.2f, -0.6f), range(0.6f, 1.2f), y, range(-0.3f, 0.3f), range(0.02f, 0.30f), range(-0.10f, 0.10f), half };
        y += half * range(1.6f, 2.4f);
    }
    // Behind them: folds sweeping the other way, finer the further off.
    for (float y = 0.27f; y < 1.75f && n < 90; ) {
        float far = clampf((y - 0.27f) / 0.9f, 0, 1);
        float half = range(0.017f, 0.033f) * (1.0f - 0.55f * far);
        float from = range(-1.2f, -0.3f);
        all[n++] = (Rope){ from, from + range(0.9f, 2.0f), y, range(-0.35f, 0.35f), range(-0.34f, -0.08f), range(-0.14f, 0.14f), half };
        y += half * range(1.5f, 2.6f);
    }
    // At the sides of the time, where the folds are pushed up.
    for (int k = 0; k < 5 && n < 96; k++) {
        all[n++] = (Rope){ -1.2f, -0.46f, 0.19f - 0.085f * k, -0.75f, -0.5f, -0.22f, range(0.017f, 0.028f) };
    }
    // The one he stands behind.
    if (n < 120) all[n++] = (Rope){ -0.15f, 0.95f, -0.52f, 0.32f, 0.25f, -0.03f, 0.036f };
    for (int k = 0; k < n; k++) rope(&all[k], 700 + k);
    slabs(0.62f, 1.20f, 0.20f, 0.22f, 40, 0.060f, 71);
    // Small gas holes in the glass, in patches.
    #pragma omp parallel for
    for (int j = 0; j < GH; j++)
        for (int i = 0; i < GW; i++) {
            size_t c = (size_t)j * GW + i;
            float x = X0 + i * CELL, y = Y0 + j * CELL;
            float pit = step3(0.80f, 0.93f, noise(x * 170.0f, y * 170.0f, 202)) * step3(0.55f, 0.75f, noise(x * 11.0f, y * 11.0f, 203));
            H[c] += 0.004f * fbm(x * 13.0f, y * 13.0f, 204, 3) - 0.0018f * pit;
            float m = noise(x * 6.0f, y * 6.0f, 205);
            GLOSS[c] *= (0.80f + 0.35f * step3(0.3f, 0.8f, m)) * (1.0f - 0.6f * pit);
        }
}

// Occlusion: how much of the sky each cell sees, from the steepest rise in ten directions.
static void occlude(void) {
    #pragma omp parallel for schedule(dynamic, 4)
    for (int j = 0; j < GH; j++)
        for (int i = 0; i < GW; i++) {
            size_t c = (size_t)j * GW + i;
            float open = 0;
            for (int d = 0; d < 10; d++) {
                float a = 0.628318f * d + hash2(i, j, 5) * 0.628f, dx = cosf(a), dy = sinf(a), top = 0;
                for (float r = 1.5f; r < 80.0f; r *= 1.45f) {
                    int x = i + (int)(dx * r), y = j + (int)(dy * r);
                    if (x < 0 || y < 0 || x >= GW || y >= GH) break;
                    float t = (H[(size_t)y * GW + x] - H[c]) / (r * CELL);
                    if (t > top) top = t;
                }
                open += 1.0f - top / sqrtf(1 + top * top);
            }
            AO[c] = open / 10.0f;
        }
}

static float bil(const float *m, float x, float y) {
    float fx = clampf((x - X0) / CELL, 0, GW - 1.001f), fy = clampf((y - Y0) / CELL, 0, GH - 1.001f);
    int i = (int)fx, j = (int)fy;
    float u = fx - i, v = fy - j;
    const float *p = m + (size_t)j * GW + i;
    return (p[0] * (1 - u) + p[1] * u) * (1 - v) + (p[GW] * (1 - u) + p[GW + 1] * u) * v;
}

typedef struct Hit { float x, y, z; } Hit;

// Where the ray of art pixel (px, py) meets the ground.
static Hit cast_ray(float px, float py) {
    float cp = cosf(PITCH), sp = sinf(PITCH);
    float ox = 0, oy = -AWAY * cp, oz = AWAY * sp;
    float a = (px - 0.5f * ART_W) / FOCAL, b = (py - ANCHOR) / FOCAL;
    float dx = a, dy = cp - sp * b, dz = -sp - cp * b;
    float t = (0.30f - oz) / dz, step = 0.0016f, last = t;
    for (int k = 0; k < 2000; k++) {
        float x = ox + dx * t, y = oy + dy * t, z = oz + dz * t;
        if (z < bil(H, x, y)) break;
        if (z < -0.25f) break;
        last = t;
        t += step;
    }
    for (int k = 0; k < 8; k++) {
        float m = 0.5f * (last + t);
        if (oz + dz * m < bil(H, ox + dx * m, oy + dy * m)) t = m; else last = m;
    }
    return (Hit){ ox + dx * t, oy + dy * t, oz + dz * t };
}

static uint8_t byte(float v) { return (uint8_t)(clampf(v, 0, 1) * 255.0f + 0.5f); }

int main(int argc, char **argv) {
    if (argc < 2) return 2;
    int seed = argc > 2 ? atoi(argv[2]) : 3;
    size_t n = (size_t)GW * GH;
    H = malloc(n * 4); GLOSS = malloc(n * 4); AO = malloc(n * 4); CRACK = malloc(n * 4); SOFT = malloc(n * 4);
    build(seed);
    occlude();
    uint8_t *tex = calloc(TEX_W * TEX_H, 4);
    float *zs = malloc(sizeof(float) * ART_W * ART_H);
    #pragma omp parallel for schedule(dynamic, 4)
    for (int py = 0; py < ART_H; py++)
        for (int px = 0; px < ART_W; px++) {
            float nx = 0, ny = 0, nz = 0, ao = 0, gl = 0, z = 0;
            for (int s = 0; s < 4; s++) {
                Hit h = cast_ray(px + 0.25f + 0.5f * (s & 1), py + 0.25f + 0.5f * (s >> 1));
                const float e = 0.0014f;
                float gx = (bil(H, h.x + e, h.y) - bil(H, h.x - e, h.y)) / (2 * e);
                float gy = (bil(H, h.x, h.y + e) - bil(H, h.x, h.y - e)) / (2 * e);
                float l = sqrtf(gx * gx + gy * gy + 1);
                nx += -gx / l; ny += -gy / l; nz += 1 / l;
                ao += bil(AO, h.x, h.y);
                gl += bil(GLOSS, h.x, h.y) * (1.0f - 0.8f * bil(CRACK, h.x, h.y));
                z += h.z;
            }
            float l = sqrtf(nx * nx + ny * ny + nz * nz);
            // Normals that disagree within a pixel are a rougher surface.
            float agree = l / 4.0f;
            uint8_t *p = tex + ((size_t)py * TEX_W + px) * 4;
            p[0] = byte(0.5f + 0.5f * nx / l);
            p[1] = byte(0.5f + 0.5f * ny / l);
            p[2] = byte(ao / 4);
            p[3] = byte(gl / 4 * agree * agree);
            zs[(size_t)py * ART_W + px] = z / 4;
        }
    #pragma omp parallel for
    for (int py = 0; py < ART_H / 2; py++)
        for (int px = 0; px < ART_W / 2; px++) {
            float z = 0.25f * (zs[(size_t)(2 * py) * ART_W + 2 * px] + zs[(size_t)(2 * py) * ART_W + 2 * px + 1]
                + zs[(size_t)(2 * py + 1) * ART_W + 2 * px] + zs[(size_t)(2 * py + 1) * ART_W + 2 * px + 1]);
            // Broken plates, in screen space: what a figure's edge breaks along.
            float ve, id, big, bid;
            float wx = 9.0f * fbm(px * 0.11f, py * 0.11f, 301, 3), wy = 9.0f * fbm(px * 0.11f, py * 0.11f, 302, 3);
            voronoi((2 * px + wx) / 26.0f, (2 * py + wy) / 17.0f, 303, &ve, &id, NULL, NULL);
            voronoi((2 * px + wx) / 74.0f, (2 * py + wy) / 48.0f, 304, &big, &bid, NULL, NULL);
            uint8_t *p = tex + ((size_t)(ART_H + py) * TEX_W + px) * 4;
            p[0] = byte((z + 0.10f) / 0.35f);
            p[1] = byte(id);
            p[2] = byte(bid);
            p[3] = byte(1.0f - step3(0.0f, 0.09f, ve)); // the joint between small plates
        }
    char path[1024];
    snprintf(path, sizeof path, "%s/crust.rgba", argv[1]);
    FILE *f = fopen(path, "wb");
    if (!f || fwrite(tex, 4, TEX_W * TEX_H, f) != TEX_W * TEX_H) { fprintf(stderr, "no %s\n", path); return 1; }
    fclose(f);
    printf("BAKED %s\n", path);
    return 0;
}
