// A stage's picture that was baked off the phone and is carried in the library (tools/baked.py writes it).
#pragma once
#include <stdatomic.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

// Unpacks the strips of `set` (0 dark, 1 day) and those of both into `to`, `w` by `h` RGBA8, on several threads. `to`
// may be slow to read: it is only written. False when the data is not exactly that.
// With `done` (a bit a strip, 0 at first) it stops between strips once `*stop` is above 0, and a later call with the same
// `done` and `to` goes on: true then means "nothing wrong", and `*whole` says whether all are there.
bool baked_load_part(const uint8_t *packed, size_t size, uint32_t set, uint8_t *to, uint32_t w, uint32_t h, uint64_t *done,
    const atomic_uint *stop, bool *whole);
bool baked_load(const uint8_t *packed, size_t size, uint32_t set, uint8_t *to, uint32_t w, uint32_t h);

// The rows that differ from set to set: `*top` to the returned end, 0 when both sets wear the same picture.
uint32_t baked_differs(const uint8_t *packed, size_t size, uint32_t *top);

// `baked_load` of the strips of `set` alone, into `to`, whose first row is row `top` of the picture and which ends at
// row `end`.
bool baked_change(const uint8_t *packed, size_t size, uint32_t set, uint8_t *to, uint32_t w, uint32_t top, uint32_t end);

// The art of the theme in use, kept decoded in one file so that a later opening doesn't unpack it. What the file holds is
// said in its header; anything else, or another length, and the art is unpacked as ever.
typedef struct BakedKey {
    uint32_t build[3];          // the app's library: another install is another key
    uint32_t kind, set, w, rows; // rows of art, under any the theme fills itself
} BakedKey;

// Reads the file at `path` straight into `to` (`w * rows * 4` bytes). False: unpack instead; `to` may be partly written.
// Where `packed` wears one picture in both lights, a file written in the other light holds it too, and is read only if it
// is known to be all in memory: from flash, unpacking is quicker. `baked_keep` then writes it again for the light asked.
bool baked_kept_read(const char *path, const BakedKey *key, const uint8_t *packed, size_t size, uint8_t *to);
// Has the file at `path` hold this art, on a thread of its own, once it has stayed wanted for a few seconds. NULL
// `packed`, or art over the limit: has the file removed. `packed` must outlive the process. A later call takes over.
void baked_keep(const char *path, const BakedKey *key, const uint8_t *packed, size_t size);
