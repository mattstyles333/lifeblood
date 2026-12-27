// The packed form is tools/baked.py's: strips of whole rows, each a zlib stream of its own with the set it belongs to,
// each byte less the one four before it in its row. Several threads take strips until none is left.
#include "baked.h"
#include <pthread.h>
#include <stdatomic.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <zlib.h>

enum { BOTH = 2, MOST_THREADS = 4, MOST_STRIPS = 64 };

typedef struct Strip {
    const uint8_t *packed;
    uint32_t set, top, rows, size;
} Strip;

typedef struct Job {
    Strip strips[MOST_STRIPS];
    uint32_t count, w;
    uint8_t *to;
    atomic_uint next;
    atomic_bool failed;
} Job;

static bool undo(const Strip *s, uint8_t *to, uint32_t w) {
    const size_t row = (size_t)w * 4;
    uint8_t *line = malloc(row); // a row is undone in memory of our own
    z_stream z = { .next_in = (Bytef *)s->packed, .avail_in = s->size };
    bool ok = line && inflateInit(&z) == Z_OK;
    for (uint32_t y = 0; ok && y < s->rows; y++) {
        z.next_out = line;
        z.avail_out = (uInt)row;
        const int got = inflate(&z, Z_SYNC_FLUSH);
        ok = (got == Z_OK || got == Z_STREAM_END) && z.avail_out == 0;
        for (size_t i = 4; ok && i < row; i++) line[i] = (uint8_t)(line[i] + line[i - 4]);
        if (ok) memcpy(to + (s->top + y) * row, line, row);
    }
    inflateEnd(&z);
    free(line);
    return ok;
}

static void *work(void *arg) {
    Job *job = arg;
    for (;;) {
        const uint32_t at = atomic_fetch_add(&job->next, 1);
        if (at >= job->count) return NULL;
        if (!undo(&job->strips[at], job->to, job->w)) atomic_store(&job->failed, true);
    }
}

static bool load(const uint8_t *packed, size_t size, uint32_t set, uint8_t *to, uint32_t w, uint32_t first, uint32_t h,
    bool alone) {
    uint32_t count = 0;
    if (size < 4) return false;
    memcpy(&count, packed, 4);
    size_t at = 4 + (size_t)count * 16;
    if (count > MOST_STRIPS || at > size) return false;
    Job job = { .w = w, .to = to };
    atomic_init(&job.next, 0);
    atomic_init(&job.failed, false);
    for (uint32_t i = 0; i < count; i++) {
        uint32_t head[4];
        memcpy(head, packed + 4 + (size_t)i * 16, sizeof(head));
        if (head[3] > size - at) return false;
        if (head[0] == set || (head[0] == BOTH && !alone)) {
            if (head[1] < first || head[1] > h || head[2] > h - head[1]) return false;
            job.strips[job.count++] = (Strip){ packed + at, head[0], head[1] - first, head[2], head[3] };
        }
        at += head[3];
    }
    const long cores = sysconf(_SC_NPROCESSORS_ONLN);
    pthread_t others[MOST_THREADS - 1];
    uint32_t started = 0;
    while (started + 1 < MOST_THREADS && started + 1 < (uint32_t)(cores > 0 ? cores : 1)
        && pthread_create(&others[started], NULL, work, &job) == 0) started++;
    work(&job);
    for (uint32_t i = 0; i < started; i++) pthread_join(others[i], NULL);
    return job.count && !atomic_load(&job.failed);
}

bool baked_load(const uint8_t *packed, size_t size, uint32_t set, uint8_t *to, uint32_t w, uint32_t h) {
    return load(packed, size, set, to, w, 0, h, false);
}

bool baked_change(const uint8_t *packed, size_t size, uint32_t set, uint8_t *to, uint32_t w, uint32_t top, uint32_t end) {
    return load(packed, size, set, to, w, top, end, true);
}

uint32_t baked_differs(const uint8_t *packed, size_t size, uint32_t *top) {
    uint32_t count = 0, end = 0;
    *top = UINT32_MAX;
    if (size < 4) return 0;
    memcpy(&count, packed, 4);
    if (count > MOST_STRIPS || 4 + (size_t)count * 16 > size) return 0;
    for (uint32_t i = 0; i < count; i++) {
        uint32_t head[4];
        memcpy(head, packed + 4 + (size_t)i * 16, sizeof(head));
        if (head[0] == BOTH) continue;
        if (head[1] < *top) *top = head[1];
        if (head[1] + head[2] > end) end = head[1] + head[2];
    }
    return end;
}
