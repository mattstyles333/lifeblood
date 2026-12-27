// The packed form is tools/baked.py's: strips of whole rows, each a lossless WebP picture of its own with the set it
// belongs to and a sum of its bytes. Several threads take strips until none is left. The form before it, zlib streams of
// each byte less the one four before it, is read as well: it has no mark in front.
#define _GNU_SOURCE // pthread_setname_np
#include "baked.h"
#include <pthread.h>
#include <stdatomic.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <zlib.h>

#include "webp/src/webp/decode.h"

enum { BOTH = 2, MOST_THREADS = 4, MOST_STRIPS = 64 };
#define MARK 0x3157504fu // "OPW1"

typedef struct Strip {
    const uint8_t *packed;
    uint32_t set, top, rows, size, sum;
} Strip;

// Where the table lies, and how wide its entries are.
typedef struct Table {
    uint32_t count;
    size_t start, step;
    bool webp;
} Table;

static bool table_of(const uint8_t *packed, size_t size, Table *t) {
    uint32_t first = 0;
    if (size < 4) return false;
    memcpy(&first, packed, 4);
    *t = (Table){ .count = first, .start = 4, .step = 16 };
    if (first == MARK) {
        if (size < 8) return false;
        memcpy(&t->count, packed + 4, 4);
        *t = (Table){ .count = t->count, .start = 8, .step = 20, .webp = true };
    }
    return t->count <= MOST_STRIPS && t->start + (size_t)t->count * t->step <= size;
}

typedef struct Job {
    Strip strips[MOST_STRIPS];
    uint32_t count, w;
    uint8_t *to;
    bool webp;
    atomic_uint next;
    atomic_bool failed;
    const atomic_uint *stop;  // NULL: never
    _Atomic uint64_t done;    // a bit a strip
} Job;

// A strip that is its own picture, decoded straight into `to`, which is only written.
static bool unpack(const Strip *s, uint8_t *to, uint32_t w) {
    const size_t row = (size_t)w * 4;
    int wide = 0, tall = 0;
    return s->rows && (uint32_t)crc32(0, s->packed, s->size) == s->sum
        && WebPGetInfo(s->packed, s->size, &wide, &tall) && (uint32_t)wide == w && (uint32_t)tall == s->rows
        && WebPDecodeRGBAInto(s->packed, s->size, to + s->top * row, s->rows * row, (int)row);
}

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
        if (job->stop && atomic_load(job->stop)) return NULL;
        const uint32_t at = atomic_fetch_add(&job->next, 1);
        if (at >= job->count) return NULL;
        if (atomic_load(&job->done) >> at & 1) continue;
        if (!(job->webp ? unpack : undo)(&job->strips[at], job->to, job->w)) atomic_store(&job->failed, true);
        else atomic_fetch_or(&job->done, (uint64_t)1 << at);
    }
}

static void *helper(void *arg) {
    pthread_setname_np(pthread_self(), "scene-art");
    return work(arg);
}

static bool load(const uint8_t *packed, size_t size, uint32_t set, uint8_t *to, uint32_t w, uint32_t first, uint32_t h,
    bool alone, uint64_t *done, const atomic_uint *stop, bool *whole) {
    Table t;
    if (!table_of(packed, size, &t)) return false;
    size_t at = t.start + (size_t)t.count * t.step;
    Job job = { .w = w, .to = to, .webp = t.webp };
    atomic_init(&job.next, 0);
    atomic_init(&job.failed, false);
    job.stop = stop;
    atomic_init(&job.done, done ? *done : 0);
    for (uint32_t i = 0; i < t.count; i++) {
        uint32_t head[5] = { 0 };
        memcpy(head, packed + t.start + (size_t)i * t.step, t.step);
        if (head[3] > size - at) return false;
        if (head[0] == set || (head[0] == BOTH && !alone)) {
            if (head[1] < first || head[1] > h || head[2] > h - head[1]) return false;
            job.strips[job.count++] = (Strip){ packed + at, head[0], head[1] - first, head[2], head[3], head[4] };
        }
        at += head[3];
    }
    const long cores = sysconf(_SC_NPROCESSORS_ONLN);
    pthread_t others[MOST_THREADS - 1];
    uint32_t started = 0;
    while (started + 1 < MOST_THREADS && started + 1 < (uint32_t)(cores > 0 ? cores : 1)
        && pthread_create(&others[started], NULL, helper, &job) == 0) started++;
    work(&job);
    for (uint32_t i = 0; i < started; i++) pthread_join(others[i], NULL);
    if (done) *done = atomic_load(&job.done);
    if (whole) *whole = atomic_load(&job.done) == (job.count < 64 ? ((uint64_t)1 << job.count) - 1 : UINT64_MAX);
    return job.count && !atomic_load(&job.failed);
}

bool baked_load(const uint8_t *packed, size_t size, uint32_t set, uint8_t *to, uint32_t w, uint32_t h) {
    return load(packed, size, set, to, w, 0, h, false, NULL, NULL, NULL);
}

bool baked_load_part(const uint8_t *packed, size_t size, uint32_t set, uint8_t *to, uint32_t w, uint32_t h, uint64_t *done,
    const atomic_uint *stop, bool *whole) {
    return load(packed, size, set, to, w, 0, h, false, done, stop, whole);
}

bool baked_change(const uint8_t *packed, size_t size, uint32_t set, uint8_t *to, uint32_t w, uint32_t top, uint32_t end) {
    return load(packed, size, set, to, w, top, end, true, NULL, NULL, NULL);
}

uint32_t baked_differs(const uint8_t *packed, size_t size, uint32_t *top) {
    uint32_t end = 0;
    *top = UINT32_MAX;
    Table t;
    if (!table_of(packed, size, &t)) return 0;
    for (uint32_t i = 0; i < t.count; i++) {
        uint32_t head[3];
        memcpy(head, packed + t.start + (size_t)i * t.step, sizeof(head));
        if (head[0] == BOTH) continue;
        if (head[1] < *top) *top = head[1];
        if (head[1] + head[2] > end) end = head[1] + head[2];
    }
    return end;
}
