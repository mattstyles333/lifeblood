// Voyage's maps and figures, kept as JPEG inside the library (host/art/, made by tools/voyage_art.py and
// tools/voyage_rock.py from NASA's pictures) and unpacked into the stage's one texture, off the first frame's path.
// Where each lies is said again in ../shaders/voyage.glsl.
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#pragma clang diagnostic ignored "-Weverything"
#define STB_IMAGE_IMPLEMENTATION
#define STB_IMAGE_STATIC
#define STBI_ONLY_JPEG
#define STBI_NO_STDIO
#include "stb_image.h"

#include "gpu.h"

static const uint8_t GIANT[] = {
#embed "art/giant.jpg"
};
static const uint8_t RUST[] = {
#embed "art/rust.jpg"
};
static const uint8_t OCEAN[] = {
#embed "art/ocean.jpg"
};
static const uint8_t MOON[] = {
#embed "art/moon.jpg"
};
static const uint8_t MOON_SMALL[] = {
#embed "art/moon_small.jpg"
};
static const uint8_t OCEAN_SMALL[] = {
#embed "art/ocean_small.jpg"
};
static const uint8_t RUST_SMALL[] = {
#embed "art/rust_small.jpg"
};
static const uint8_t RING[] = {
#embed "art/ring.jpg"
};
static const uint8_t ROCK[] = {
#embed "art/rock.jpg"
};
static const uint8_t ROCK_EDGE[] = {
#embed "art/rock_a.jpg"
};

#define ACROSS 3072
#define DOWN 2064

static const struct { const uint8_t *jpg; size_t bytes; int x, y, w, h; bool alpha; } PARTS[] = {
#define PART(name, x, y, w, h) { name, sizeof(name), x, y, w, h, false }
    PART(GIANT, 0, 0, 1536, 768),
    { MOON, sizeof(MOON), 0, 0, 1536, 768, true }, // one tone: it rides in the giant's fourth channel
    PART(RUST, 1536, 0, 1536, 768),
    PART(OCEAN, 0, 768, 1536, 768),
    PART(ROCK, 1536, 768, 1440, 564),
    PART(MOON_SMALL, 512, 1536, 1024, 512),
    PART(OCEAN_SMALL, 1792, 1536, 256, 128),
    PART(RUST_SMALL, 1792, 1664, 256, 128),
    PART(RING, 0, 2048, 1024, 16),
#undef PART
};

// `rgba` is only written: on a phone it may be slow to read. A part that fails to unpack is left as it was.
bool voyage_art(uint8_t *rgba, size_t bytes) {
    if (bytes < (size_t)ACROSS * DOWN * 4) return false;
    bool all = true;
    for (size_t i = 0; i < sizeof(PARTS) / sizeof(PARTS[0]); i++) {
        int w = 0, h = 0, n = 0, ew = 0, eh = 0;
        uint8_t *got = stbi_load_from_memory(PARTS[i].jpg, (int)PARTS[i].bytes, &w, &h, &n, 4);
        uint8_t *edge = PARTS[i].jpg == ROCK
            ? stbi_load_from_memory(ROCK_EDGE, (int)sizeof(ROCK_EDGE), &ew, &eh, &n, 1) : NULL;
        const bool fits = got && w == PARTS[i].w && h == PARTS[i].h && (PARTS[i].jpg != ROCK || (edge && ew == w && eh == h));
        if (fits && edge)
            for (size_t p = 0; p < (size_t)w * h; p++) got[p * 4 + 3] = edge[p];
        if (fits && PARTS[i].alpha)
            for (int y = 0; y < h; y++)
                for (int x = 0; x < w; x++)
                    rgba[((size_t)(PARTS[i].y + y) * ACROSS + PARTS[i].x + x) * 4 + 3] = got[((size_t)y * w + x) * 4];
        else if (fits)
            for (int y = 0; y < h; y++)
                memcpy(rgba + ((size_t)(PARTS[i].y + y) * ACROSS + PARTS[i].x) * 4, got + (size_t)y * w * 4, (size_t)w * 4);
        all = all && fits;
        stbi_image_free(got);
        stbi_image_free(edge);
    }
    return all;
}
