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
    { SCENE_NIXIE, 0.030f, 0.050f, 0.940f, 0.500f, 0.030f, 0.090f, 0.970f, 0.400f,
        0.126f, 0.388f, 0.141f, 0.274f, 0.366f, 0.052f, 0.895f },
    { SCENE_CANDLES, 0.030f, 0.050f, 0.940f, 0.500f, 0.000f, 0.070f, 1.000f, 0.450f,
        0.110f, 0.439f, 0.155f, 0.355f, 0.417f, 0.052f, 0.885f },
    { SCENE_FILINGS, 0.030f, 0.060f, 0.940f, 0.490f, 0.000f, 0.170f, 1.000f, 0.480f,
        0.190f, 0.469f, 0.207f, 0.385f, 0.447f, 0.052f, 0.885f },
    { SCENE_CLOCKWORK, 0.030f, 0.120f, 0.940f, 0.360f, 0.000f, 0.190f, 1.000f, 0.476f,
        0.200f, 0.476f, 0.213f, 0.392f, 0.454f, 0.052f, 0.885f },
    { SCENE_WEB, 0.030f, 0.140f, 0.940f, 0.410f, 0.000f, 0.120f, 1.000f, 0.396f,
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
    { SCENE_VOYAGE, 0.039f, 0.085f, 0.922f, 0.155f, 0.000f, 0.055f, 1.000f, 0.317f,
        0.065f, 0.317f, 0.082f, 0.233f, 0.295f, 0.052f, 0.885f },
};

// The row for `kind`, or NULL: such a look has no picture of this sort.
static const OpagentBedside *opagent_bedside_of(uint32_t kind) {
    for (size_t i = 0; i < sizeof(OPAGENT_BEDSIDES) / sizeof(OPAGENT_BEDSIDES[0]); i++)
        if (OPAGENT_BEDSIDES[i].kind == kind) return &OPAGENT_BEDSIDES[i];
    return NULL;
}

// What Cast's picture measures, standing and lying: its mean luminance, and the value its brightest thousandth begins at.
#define BEDSIDE_MEAN_UP 0.80f
#define BEDSIDE_MEAN_LYING 1.75f
#define BEDSIDE_PEAK_UP 72.0f
#define BEDSIDE_PEAK_LYING 112.0f
#define BEDSIDE_LEAST 0.82f
#define BEDSIDE_GAMMA 0.65f // under 1: what is dim in the look stays to be seen
#define BEDSIDE_LIT 0.085f // at most this much of the window is not black
#define BEDSIDE_HIM 0.55f  // how much of his own red Bloody keeps

// Over the peak it bends away, to twice the peak at the very most.
static float bedside_tone(float value, float at, float top, float peak) {
    const float t = fmaxf((value - at) / fmaxf(top - at, 1.0f), 0.0f);
    return peak * (t <= 1.0f ? powf(t, BEDSIDE_GAMMA) : 2.0f - 1.0f / t);
}

// How light a pixel is. Red counts for more than it does to the eye, or the dimming would take Bloody first.
static int bedside_light(const uint8_t *p) {
    const int luma = (2 * p[0] + 5 * p[1] + p[2]) / 8, red = p[0] * 6 / 10;
    return luma > red ? luma : red;
}

// The window's mean with this black point and peak. The warm lean takes some of the light away again.
static float bedside_mean(const uint32_t *count, float at, float top, float peak, size_t area) {
    float sum = 0.0f;
    for (int i = 1; i < 256; i++) sum += (float)count[i] * bedside_tone((float)i, at, top, peak);
    return sum * 0.93f / (float)area;
}

static float bedside_ease(float x) {
    x = x < 0.0f ? 0.0f : x > 1.0f ? 1.0f : x;
    return x * x * (3.0f - 2.0f * x);
}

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

// Frames the upright `from` (sw by sh, RGBA) into `to` (w by h, RGBA), on true black. 0 if there is no memory.
static int opagent_bedside_compose(const OpagentBedside *b, const uint8_t *from, int sw, int sh, uint8_t *to, int w,
    int h) {
    const int lying = w > h;
    const float top_at = lying ? b->flat_top : b->top, bottom_at = lying ? b->flat_bottom : b->bottom;
    const float cw = (b->right - b->left) * (float)sw, ch = (bottom_at - top_at) * (float)sh;
    const float figures = (b->low - b->high) * (float)sh;
    // Standing: as wide as on Home. Lying: the figures as tall as Cast's.
    float scale;
    if (lying) scale = fminf(fminf(0.44f * (float)h / figures, 0.96f * (float)w / cw), 0.79f * (float)h / ch);
    else scale = fminf((float)w / cw, 0.66f * (float)h / ch);
    const float middle = (b->high + b->low) * 0.5f * (float)sh - top_at * (float)sh;
    const float out_w = cw * scale, out_h = ch * scale;
    const float x0 = ((float)w - out_w) * 0.5f;
    float y0 = (lying ? 0.40f : 0.37f) * (float)h - middle * scale;
    // Over the words, and inside the window.
    y0 = fminf(y0, (lying ? 0.80f : 0.72f) * (float)h - out_h);
    y0 = fmaxf(y0, 0.01f * (float)h);
    const float soft_x = 0.035f * out_w, soft_y = 0.07f * out_h;
    const size_t area = (size_t)w * (size_t)h;
    uint32_t count[256] = { 0 };
    memset(to, 0, area * 4);
    // Laid first, the edges faded into the black, and counted by how light each pixel is.
    for (int y = 0; y < h; y++) {
        const float ly = (float)y + 0.5f - y0;
        if (ly < 0.0f || ly >= out_h) continue;
        const float v = fminf(fmaxf(top_at * (float)sh + ly / scale - 0.5f, 0.0f), (float)(sh - 1));
        const int v0 = (int)v, v1 = v0 + 1 < sh ? v0 + 1 : v0;
        const float fv = v - (float)v0, ey = bedside_ease(fminf(ly, out_h - ly) / soft_y);
        for (int x = 0; x < w; x++) {
            const float lx = (float)x + 0.5f - x0;
            if (lx < 0.0f || lx >= out_w) continue;
            const float u = fminf(fmaxf(b->left * (float)sw + lx / scale - 0.5f, 0.0f), (float)(sw - 1));
            const int u0 = (int)u, u1 = u0 + 1 < sw ? u0 + 1 : u0;
            const float fu = u - (float)u0, edge = ey * bedside_ease(fminf(lx, out_w - lx) / soft_x);
            uint8_t *p = to + ((size_t)y * w + x) * 4;
            for (int c = 0; c < 3; c++) {
                const float a = (float)from[((size_t)v0 * sw + u0) * 4 + c] * (1.0f - fu)
                    + (float)from[((size_t)v0 * sw + u1) * 4 + c] * fu;
                const float z = (float)from[((size_t)v1 * sw + u0) * 4 + c] * (1.0f - fu)
                    + (float)from[((size_t)v1 * sw + u1) * 4 + c] * fu;
                p[c] = (uint8_t)((a * (1.0f - fv) + z * fv) * edge + 0.5f);
            }
            count[bedside_light(p)]++;
        }
    }
    // Where the brightest thousandth of what is laid begins, and the lowest black point that leaves the window dark.
    size_t seen = 0, laid = 0;
    for (int i = 1; i < 256; i++) laid += count[i];
    int top = 255;
    while (top > 32 && seen + count[top] <= laid / 200) seen += count[top--];
    int floor_at = 255;
    for (size_t lit = 0; floor_at > 10 && lit + count[floor_at] <= (size_t)(BEDSIDE_LIT * (float)area); floor_at--)
        lit += count[floor_at];
    // Never so high that it takes the figures themselves: past this, the window is a little lighter instead.
    const int most_floor = top * 3 / 10;
    if (floor_at > most_floor) floor_at = most_floor;
    float peak = lying ? BEDSIDE_PEAK_LYING : BEDSIDE_PEAK_UP;
    float want = lying ? BEDSIDE_MEAN_LYING : BEDSIDE_MEAN_UP;
    // Solid figures light far more of the glass than Cast's rims do. They are screened: of each two by two pixels two
    // stay, or one, the others true black. From the bed it is a dimmer figure of the same size, shape and grain.
    int screen = 1;
    size_t lit = 0;
    for (int i = 1; i < 256; i++)
        if (bedside_tone((float)i, (float)floor_at, (float)top, peak) > 8.0f) lit += count[i];
    while (screen < 4 && ((float)lit > BEDSIDE_LIT * (float)area * (float)screen
        || bedside_mean(count, (float)floor_at, (float)top, peak * BEDSIDE_LEAST, area) > want * (float)screen))
        screen *= 2;
    want *= (float)screen;
    // As dim as Cast's: first the gain comes down, to four fifths of its peak at the least, so that the dim side of a
    // figure stays. Only then does the black point go up.
    float at = (float)floor_at;
    const float mean = bedside_mean(count, at, (float)top, peak, area);
    if (mean > want) peak *= fmaxf(want / mean, BEDSIDE_LEAST);
    if (at < (float)most_floor && bedside_mean(count, at, (float)top, peak, area) > want) {
        float cut = at, high = (float)most_floor;
        for (int turn = 0; turn < 8; turn++) {
            const float mid = (cut + high) * 0.5f;
            if (bedside_mean(count, mid, (float)top, peak, area) <= want) high = mid; else cut = mid;
        }
        at = high;
    }
    uint8_t curve[256];
    for (int i = 0; i < 256; i++) curve[i] = (uint8_t)(bedside_tone((float)i, at, (float)top, peak) + 0.5f);
    // Where he lies in the window: there his own red is only dimmed, or the black point would take him.
    const float his_w = 0.75f * b->pet_tall * (float)sh * scale, his_h = 1.15f * b->pet_tall * (float)sh * scale;
    const float his_x = x0 + (b->pet_x - b->left) * (float)sw * scale;
    const float his_y = y0 + (b->pet_feet - top_at) * (float)sh * scale;
    for (size_t i = 0; i < area; i++) {
        uint8_t *p = to + i * 4;
        const float at_x = (float)(i % (size_t)w), at_y = (float)(i / (size_t)w);
        if (fabsf(at_x - his_x) < his_w && at_y < his_y + 0.1f * his_h && at_y > his_y - his_h && p[0] > 2 * p[1] + 6
                && p[0] > 2 * p[2] + 6) {
            p[0] = (uint8_t)((float)p[0] * BEDSIDE_HIM);
            p[1] = (uint8_t)((float)p[1] * BEDSIDE_HIM);
            p[2] = (uint8_t)((float)p[2] * BEDSIDE_HIM);
            if (p[0] <= 6) p[0] = p[1] = p[2] = 0;
            p[3] = 255;
            continue;
        }
        // The screen: a checker for one in two, every other pixel of every other row for one in four.
        const int px = (int)(i % (size_t)w), py = (int)(i / (size_t)w);
        const int out_of_it = screen == 2 ? (px + py) & 1 : screen == 4 ? (px | py) & 1 : 0;
        const int light = out_of_it ? 0 : bedside_light(p);
        // The colour stays, and leans warm: no blue-white light beside the bed.
        float by = light ? (float)curve[light] / (float)light : 0.0f;
        for (int c = 0; c < 3; c++) if ((float)p[c] * by > 255.0f) by = 255.0f / (float)p[c];
        p[0] = (uint8_t)((float)p[0] * by + 0.5f);
        p[1] = (uint8_t)((float)p[1] * by * 0.92f + 0.5f);
        p[2] = (uint8_t)((float)p[2] * by * 0.72f + 0.5f);
        if (p[2] > p[0]) p[2] = p[0];
        if (p[0] <= 6 && p[1] <= 6 && p[2] <= 6) p[0] = p[1] = p[2] = 0;
        p[3] = 255;
    }
    return 1;
}

#endif
