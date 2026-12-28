// The screen saver's picture for a look without a night of its own: the look's still as it stands on Home, the figures
// cut out of it, framed for a phone that stands or lies beside the bed, and dimmed until it is as dark as Cast's.
#ifndef OPAGENT_BEDSIDE_STILL_H
#define OPAGENT_BEDSIDE_STILL_H

#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include "scene.h"

// All in parts of the upright still. `clock` is the box the look is told (its Home's); `left` to `bottom` what is kept
// of the picture, and `flat_*` the tighter top and foot kept when the phone lies; `high` and `low` the top and foot of
// the figures. `pet_*` is where Bloody sleeps.
typedef struct OpagentBedside {
    uint32_t kind;
    float clock_x, clock_y, clock_w, clock_h;
    float left, top, right, bottom;
    float flat_top, flat_bottom;
    float high, low;
    float pet_feet, pet_tall, pet_x;
} OpagentBedside;

static const OpagentBedside OPAGENT_BEDSIDES[] = {
    { SCENE_NIXIE, 0.030f, 0.050f, 0.940f, 0.500f, 0.030f, 0.040f, 0.970f, 0.400f,
        0.045f, 0.388f, 0.141f, 0.274f, 0.366f, 0.052f, 0.895f },
    { SCENE_CANDLES, 0.030f, 0.050f, 0.940f, 0.500f, 0.000f, 0.070f, 1.000f, 0.450f,
        0.110f, 0.439f, 0.155f, 0.355f, 0.417f, 0.052f, 0.885f },
    { SCENE_FILINGS, 0.030f, 0.060f, 0.940f, 0.490f, 0.000f, 0.170f, 1.000f, 0.480f,
        0.190f, 0.469f, 0.207f, 0.385f, 0.447f, 0.052f, 0.885f },
    { SCENE_CLOCKWORK, 0.030f, 0.120f, 0.940f, 0.360f, 0.000f, 0.190f, 1.000f, 0.476f,
        0.200f, 0.476f, 0.213f, 0.392f, 0.454f, 0.052f, 0.885f },
    { SCENE_WEB, 0.030f, 0.140f, 0.940f, 0.410f, 0.062f, 0.120f, 0.960f, 0.396f,
        0.140f, 0.396f, 0.163f, 0.312f, 0.374f, 0.052f, 0.885f },
    { SCENE_ICE, 0.030f, 0.060f, 0.940f, 0.300f, 0.000f, 0.120f, 1.000f, 0.356f,
        0.130f, 0.356f, 0.150f, 0.272f, 0.334f, 0.052f, 0.885f },
    { SCENE_DEEP, 0.030f, 0.320f, 0.940f, 0.210f, 0.000f, 0.310f, 1.000f, 0.586f,
        0.320f, 0.586f, 0.345f, 0.502f, 0.564f, 0.052f, 0.885f },
    { SCENE_DESERT, 0.030f, 0.250f, 0.940f, 0.355f, 0.000f, 0.300f, 1.000f, 0.584f,
        0.310f, 0.584f, 0.340f, 0.500f, 0.562f, 0.052f, 0.885f },
    { SCENE_JUNGLE, 0.030f, 0.100f, 0.940f, 0.300f, 0.000f, 0.130f, 1.000f, 0.420f,
        0.160f, 0.392f, 0.200f, 0.308f, 0.370f, 0.052f, 0.885f },
    { SCENE_INSIDE, 0.030f, 0.120f, 0.940f, 0.360f, 0.000f, 0.180f, 1.000f, 0.454f,
        0.200f, 0.454f, 0.232f, 0.370f, 0.432f, 0.052f, 0.885f },
    { SCENE_VOYAGE, 0.039f, 0.085f, 0.922f, 0.155f, 0.000f, 0.055f, 1.000f, 0.248f,
        0.065f, 0.246f, 0.082f, 0.233f, 0.295f, 0.052f, 0.885f },
    { SCENE_CITY, 0.030f, 0.050f, 0.940f, 0.550f, 0.000f, 0.110f, 1.000f, 0.420f,
        0.120f, 0.418f, 0.171f, 0.323f, 0.396f, 0.052f, 0.885f },
    { SCENE_HIVE, 0.030f, 0.030f, 0.940f, 0.545f, 0.000f, 0.120f, 1.000f, 0.500f,
        0.135f, 0.500f, 0.206f, 0.406f, 0.478f, 0.052f, 0.885f },
    { SCENE_SHORE, 0.030f, 0.295f, 0.940f, 0.210f, 0.000f, 0.270f, 1.000f, 0.540f,
        0.278f, 0.540f, 0.323f, 0.466f, 0.518f, 0.052f, 0.885f },
};

// The row for `kind`, or NULL: such a look has no picture of this sort.
static const OpagentBedside *opagent_bedside_of(uint32_t kind) {
    for (size_t i = 0; i < sizeof(OPAGENT_BEDSIDES) / sizeof(OPAGENT_BEDSIDES[0]); i++)
        if (OPAGENT_BEDSIDES[i].kind == kind) return &OPAGENT_BEDSIDES[i];
    return NULL;
}

// How bright the framed picture is. The time is the brightest thing in it: the screen saver's lines and Bloody are
// written and drawn under it.
#define BEDSIDE_PEAK 150.0f  // what the brightest two hundredth of the figures becomes
#define BEDSIDE_LIT 0.125f   // at most this much of the window is not black
#define BEDSIDE_BLACK 0.10f  // and nothing under this part of the figures' brightest is lit at all
#define BEDSIDE_GAMMA 0.62f  // under 1: what is dim in the look stays to be seen
#define BEDSIDE_FILL 0.42f   // the inside of a filled figure, against its lit edge
#define BEDSIDE_ROUND 0.70f  // the floor and what stands round the figures, against the figures
#define BEDSIDE_HIM 0.42f    // how much of his own red Bloody keeps

// The size a row's parts are measured in, and the still is drawn at before it is framed.
#define BEDSIDE_WIDTH 1080
#define BEDSIDE_HEIGHT 2340

// Puts the look's own places into what the scene is told; a look without a row is left as it was.
static const OpagentBedside *opagent_bedside_place(uint32_t kind, OpagentStage *stage, OpagentPet *pet) {
    const OpagentBedside *b = opagent_bedside_of(kind);
    if (!b) return NULL;
    stage->clock_x = b->clock_x, stage->clock_y = b->clock_y, stage->clock_w = b->clock_w, stage->clock_h = b->clock_h;
    stage->night = STAGE_BEDSIDE;
    stage->mark_count = 1;
    stage->marks[0] = (OpagentMark){ .x = b->pet_x, .y = b->pet_feet, .h = b->pet_tall, .kind = MARK_FLOOR, .weight = 1.0f };
    pet->feet = b->pet_feet, pet->tall = b->pet_tall, pet->x = b->pet_x;
    return b;
}

static float bedside_ease(float x) {
    x = x < 0.0f ? 0.0f : x > 1.0f ? 1.0f : x;
    return x * x * (3.0f - 2.0f * x);
}

// How light a pixel is: its strongest colour, as it is all turned warm.
static int bedside_light(const uint8_t *p) {
    const int rg = p[0] > p[1] ? p[0] : p[1];
    return rg > p[2] ? rg : p[2];
}

// The value the brightest two hundredth of what `count` holds begins at.
static int bedside_top(const uint32_t *count) {
    size_t all = 0, seen = 0;
    for (int i = 8; i < 256; i++) all += count[i];
    int top = 255;
    while (top > 32 && seen + count[top] <= all / 200) seen += count[top--];
    return top;
}

// Frames the upright `from` (sw by sh, RGBA) into `to` (w by h, RGBA), on true black: the figures whole and as bright
// as the peak, their surroundings fading away, a filled figure lit at its edge. 0 if there is no memory.
static int opagent_bedside_compose(const OpagentBedside *b, const uint8_t *from, int sw, int sh, uint8_t *to, int w,
    int h) {
    const int lying = w > h;
    const float top_part = fminf(lying ? b->flat_top : b->top, b->high - 0.045f);
    const float bottom_part = lying ? b->flat_bottom : b->bottom;
    const float cw = (b->right - b->left) * (float)sw, ch = (bottom_part - top_part) * (float)sh;
    const float figures = (b->low - b->high) * (float)sh;
    float scale;
    // Standing: as wide as on Home. Lying: the time about as wide as Cast's.
    if (lying) scale = fminf(fminf(0.52f * (float)h / figures, 0.68f * (float)w / cw), 0.80f * (float)h / ch);
    else scale = fminf((float)w / cw, 0.66f * (float)h / ch);
    const float middle = ((b->high + b->low) * 0.5f - top_part) * (float)sh;
    const float out_w = cw * scale, out_h = ch * scale;
    const float x0 = ((float)w - out_w) * 0.5f;
    float y0 = (lying ? 0.40f : 0.37f) * (float)h - middle * scale;
    // Over the words, and inside the window.
    y0 = fminf(y0, (lying ? 0.80f : 0.72f) * (float)h - out_h);
    y0 = fmaxf(y0, 0.01f * (float)h);
    // The figures' top and foot in the window, and where he lies: there his own red is only dimmed.
    const float high = y0 + (b->high - top_part) * (float)sh * scale, low = y0 + (b->low - top_part) * (float)sh * scale;
    const float over = fmaxf(high - y0, 1.0f), under = fmaxf(y0 + out_h - low, 1.0f), ease = 0.03f * figures * scale;
    const float his_w = 0.75f * b->pet_tall * (float)sh * scale, his_h = 1.15f * b->pet_tall * (float)sh * scale;
    const float his_x = x0 + (b->pet_x - b->left) * (float)sw * scale;
    const float his_y = y0 + (b->pet_feet - top_part) * (float)sh * scale;
    const size_t area = (size_t)w * (size_t)h;
    // The columns and rows the picture falls on (those the laying below writes); everything else stays black.
    int left = 0, right = w, first = 0, end = h;
    while (left < right && (float)left + 0.5f - x0 < 0.0f) left++;
    while (right > left && (float)(right - 1) + 0.5f - x0 >= out_w) right--;
    while (first < end && (float)first + 0.5f - y0 < 0.0f) first++;
    while (end > first && (float)(end - 1) + 0.5f - y0 >= out_h) end--;
    // For how full each pixel's surroundings are, only the rows its window reaches are kept: which of their pixels are
    // lit, how many of those each column holds, and those counts summed from the left.
    const int r = (int)(0.035f * figures * scale) + 2, rows = 2 * r + 1, across = right - left;
    uint32_t *columns = calloc(2 * (size_t)across + 1 + ((size_t)across * rows + 3) / 4, sizeof(uint32_t));
    if (!columns) return 0;
    uint32_t *sums = columns + across;
    uint8_t *lit_rows = (uint8_t *)(sums + across + 1);
    uint32_t figure[256] = { 0 }, count[256] = { 0 };
    memset(to, 0, area * 4);
    // Laid first: turned warm, faded into the black towards the edges, Bloody set apart (alpha 254).
    for (int y = 0; y < h; y++) {
        const float ly = (float)y + 0.5f - y0;
        if (ly < 0.0f || ly >= out_h) continue;
        const float v = fminf(fmaxf(top_part * (float)sh + ly / scale - 0.5f, 0.0f), (float)(sh - 1));
        const int v0 = (int)v, v1 = v0 + 1 < sh ? v0 + 1 : v0;
        const float fv = v - (float)v0, at_y = (float)y + 0.5f;
        // 1 beside the figures, 0 well over or under them.
        const float beside = bedside_ease((at_y - high) / ease + 1.0f) * bedside_ease((low - at_y) / ease + 1.0f);
        const float towards = at_y < high ? bedside_ease(ly / over)
            : at_y > low ? BEDSIDE_ROUND * bedside_ease((out_h - ly) / under) : 1.0f;
        const float soft_x = (0.20f - 0.175f * beside) * out_w;
        const float round = at_y > low || at_y < high ? towards : 1.0f;
        for (int x = 0; x < w; x++) {
            const float lx = (float)x + 0.5f - x0;
            if (lx < 0.0f || lx >= out_w) continue;
            const float u = fminf(fmaxf(b->left * (float)sw + lx / scale - 0.5f, 0.0f), (float)(sw - 1));
            const int u0 = (int)u, u1 = u0 + 1 < sw ? u0 + 1 : u0;
            const float fu = u - (float)u0;
            float c[3];
            for (int i = 0; i < 3; i++) {
                const float a = (float)from[((size_t)v0 * sw + u0) * 4 + i] * (1.0f - fu)
                    + (float)from[((size_t)v0 * sw + u1) * 4 + i] * fu;
                const float z = (float)from[((size_t)v1 * sw + u0) * 4 + i] * (1.0f - fu)
                    + (float)from[((size_t)v1 * sw + u1) * 4 + i] * fu;
                c[i] = a * (1.0f - fv) + z * fv;
            }
            uint8_t *p = to + ((size_t)y * w + x) * 4;
            if (fabsf((float)x - his_x) < his_w && at_y < his_y + 0.1f * his_h && at_y > his_y - his_h
                    && c[0] > 2.0f * c[1] + 6.0f && c[0] > 2.0f * c[2] + 6.0f) {
                for (int i = 0; i < 3; i++) p[i] = (uint8_t)(c[i] * BEDSIDE_HIM + 0.5f);
                p[3] = 254;
                continue;
            }
            // No blue-white or green-grey light beside the bed: grey becomes a warm grey, the rest amber.
            if (c[0] < c[1] || c[0] < c[2]) {
                c[0] = fmaxf(c[0], fmaxf(c[1], c[2]));
                c[1] = 0.82f * c[0];
                c[2] = 0.63f * c[0];
            } else {
                c[1] = fminf(c[1], 0.84f * c[0]);
                c[2] = fminf(c[2], 0.66f * c[0]);
            }
            const float edge = round * bedside_ease(fminf(lx, out_w - lx) / soft_x);
            for (int i = 0; i < 3; i++) p[i] = (uint8_t)(c[i] * edge + 0.5f);
            const int light = bedside_light(p);
            count[light]++;
            if (beside > 0.5f) figure[light]++;
        }
    }
    // Nixie's thin glowing wire and Ice's frost lie far under their own glints: they are mapped from lower down.
    const int brightest = bedside_top(figure), top = b->kind == SCENE_NIXIE ? brightest * 11 / 20
        : b->kind == SCENE_ICE ? brightest * 7 / 10 : brightest;
    // Desert's night sky would stand behind its figures as a slab: more of it is taken for black.
    // Honeycomb keeps only a hint of its empty comb the same way.
    const float black = b->kind == SCENE_DESERT ? 0.22f : b->kind == SCENE_HIVE ? 0.24f : BEDSIDE_BLACK;
    // The black point: over the haze, and as much higher as it takes to leave the window dark.
    int floor_at = 255;
    for (size_t lit = 0; floor_at > (int)((float)top * black) && floor_at > 8
            && lit + count[floor_at] <= (size_t)(BEDSIDE_LIT * (float)area); floor_at--)
        lit += count[floor_at];
    if (floor_at < (int)((float)top * black)) floor_at = (int)((float)top * black);
    floor_at = floor_at > top * 2 / 5 ? top * 2 / 5 : floor_at;
    // Nixie's cages are left dim, not lifted.
    const float gamma = b->kind == SCENE_NIXIE ? 1.15f : BEDSIDE_GAMMA;
    // and its glow over the mesh is not a filled figure. Honey, water and lamps have no lit edge: they stay filled.
    const float fill = b->kind == SCENE_NIXIE ? 1.0f
        : b->kind == SCENE_HIVE || b->kind == SCENE_SHORE || b->kind == SCENE_CITY ? 0.75f : BEDSIDE_FILL;
    uint8_t curve[256];
    for (int i = 0; i < 256; i++) {
        const float t = fmaxf(((float)i - (float)floor_at) / fmaxf((float)(top - floor_at), 1.0f), 0.0f);
        curve[i] = (uint8_t)(BEDSIDE_PEAK * (t <= 1.0f ? powf(t, gamma) : 1.0f + 0.15f * (1.0f - 1.0f / t)) + 0.5f);
    }
    // The black margins only have to be made opaque.
    for (int y = 0; y < h; y++) {
        const int inside = y >= first && y < end;
        for (int x = 0; x < (inside ? left : w); x++) to[((size_t)y * w + x) * 4 + 3] = 255;
        for (int x = inside ? right : w; x < w; x++) to[((size_t)y * w + x) * 4 + 3] = 255;
    }
    for (int y = first, next = first; y < end; y++) {
        const int ya = y > r ? y - r : 0, yb = y + r + 1 < h ? y + r + 1 : h;
        // The row that leaves the window, then those that enter it, read before anything in them is changed.
        if (y - r - 1 >= first) {
            const uint8_t *gone = lit_rows + (size_t)((y - r - 1) % rows) * across;
            for (int i = 0; i < across; i++) columns[i] -= gone[i];
        }
        for (; next < end && next <= y + r; next++) {
            uint8_t *lit_row = lit_rows + (size_t)(next % rows) * across;
            for (int i = 0; i < across; i++) {
                lit_row[i] = bedside_light(to + ((size_t)next * w + left + i) * 4) > floor_at;
                columns[i] += lit_row[i];
            }
        }
        for (int i = 0; i < across; i++) sums[i + 1] = sums[i] + columns[i];
        for (int x = left; x < right; x++) {
            uint8_t *p = to + ((size_t)y * w + x) * 4;
            if (p[3] != 254) {
                const int light = bedside_light(p);
                float by = 0.0f;
                if (light > floor_at) {
                    const int xa = x > r ? x - r : 0, xb = x + r + 1 < w ? x + r + 1 : w;
                    // Nothing outside the picture is lit, but the whole window in the frame is counted over.
                    const uint32_t full = sums[(xb < right ? xb : right) - left] - sums[(xa > left ? xa : left) - left];
                    // A thin figure never fills its surroundings; a filled one does, and darkens towards its middle.
                    const float part = (float)full / (float)((xb - xa) * (yb - ya));
                    by = (float)curve[light] / (float)light
                        * (1.0f - (1.0f - fill) * bedside_ease((part - 0.62f) / 0.36f));
                }
                for (int i = 0; i < 3; i++) p[i] = (uint8_t)fminf((float)p[i] * by + 0.5f, 255.0f);
            }
            if (p[0] <= 6 && p[1] <= 6 && p[2] <= 6) p[0] = p[1] = p[2] = 0;
            p[3] = 255;
        }
    }
    free(columns);
    return 1;
}

#endif
