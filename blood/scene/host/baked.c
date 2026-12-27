// The packed form: each byte less the one four before it in its row (the same channel of the pixel to the left), all of
// it one zlib stream.
#include "baked.h"
#include <stdlib.h>
#include <string.h>
#include <zlib.h>

bool baked_load(const uint8_t *packed, size_t size, uint8_t *to, uint32_t w, uint32_t h) {
    const size_t row = (size_t)w * 4;
    uint8_t *line = malloc(row); // a row is undone in memory of our own
    z_stream z = { .next_in = (Bytef *)packed, .avail_in = (uInt)size };
    bool ok = line && inflateInit(&z) == Z_OK;
    for (uint32_t y = 0; ok && y < h; y++) {
        z.next_out = line;
        z.avail_out = (uInt)row;
        const int got = inflate(&z, Z_SYNC_FLUSH);
        ok = (got == Z_OK || got == Z_STREAM_END) && z.avail_out == 0;
        for (size_t i = 4; ok && i < row; i++) line[i] = (uint8_t)(line[i] + line[i - 4]);
        if (ok) memcpy(to + y * row, line, row);
    }
    inflateEnd(&z);
    free(line);
    return ok;
}
