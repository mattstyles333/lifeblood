// A stage's picture that was baked off the phone and is carried in the library (tools/baked.py writes it).
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

// Inflates the strips of `set` (0 dark, 1 day) and those of both into `to`, `w` by `h` RGBA8, on several threads. `to`
// may be slow to read: it is only written. False when the data is not exactly that.
bool baked_load(const uint8_t *packed, size_t size, uint32_t set, uint8_t *to, uint32_t w, uint32_t h);
