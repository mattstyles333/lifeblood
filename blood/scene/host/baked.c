// The packed form is tools/baked.py's: strips of whole rows, each a lossless WebP picture of its own with the set it
// belongs to and a sum of its bytes. Several threads take strips until none is left. The form before it, zlib streams of
// each byte less the one four before it, is read as well: it has no mark in front.
#define _GNU_SOURCE // pthread_setname_np
#include "baked.h"
#include <fcntl.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <time.h>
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

// The strips of `set` among the rows from `first` to `h`, their tops counted from `first`.
static bool strips_of(const uint8_t *packed, size_t size, uint32_t set, uint32_t first, uint32_t h, bool alone, Job *job) {
    Table t;
    if (!table_of(packed, size, &t)) return false;
    size_t at = t.start + (size_t)t.count * t.step;
    job->webp = t.webp;
    job->count = 0;
    for (uint32_t i = 0; i < t.count; i++) {
        uint32_t head[5] = { 0 };
        memcpy(head, packed + t.start + (size_t)i * t.step, t.step);
        if (head[3] > size - at) return false;
        if (head[0] == set || (head[0] == BOTH && !alone)) {
            if (head[1] < first || head[1] > h || head[2] > h - head[1]) return false;
            job->strips[job->count++] = (Strip){ packed + at, head[0], head[1] - first, head[2], head[3], head[4] };
        }
        at += head[3];
    }
    return true;
}

static bool load(const uint8_t *packed, size_t size, uint32_t set, uint8_t *to, uint32_t w, uint32_t first, uint32_t h,
    bool alone, uint64_t *done, const atomic_uint *stop, bool *whole) {
    Job job = { .w = w, .to = to };
    if (!strips_of(packed, size, set, first, h, alone, &job)) return false;
    atomic_init(&job.next, 0);
    atomic_init(&job.failed, false);
    job.stop = stop;
    atomic_init(&job.done, done ? *done : 0);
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

#define KEPT_MARK 0x3141504fu    // "OPA1"
#define KEPT_MOST (40u << 20)    // bytes of art a file may hold
#define KEPT_ROOM (512ull << 20) // free space below which nothing is written
enum { KEPT_AFTER_S = 3, KEPT_PATH = 600 };

typedef struct KeptHead {
    uint32_t mark;
    BakedKey key;
} KeptHead;

static size_t kept_bytes(const BakedKey *key) { return (size_t)key->w * key->rows * 4; }

// Whether all `size` bytes of the file are in memory. The mapping is only asked about, never read. False when that
// cannot be told: the art is then unpacked.
static bool resident(int fd, size_t size) {
    const long page = sysconf(_SC_PAGESIZE);
    if (page <= 0) return false;
    uint8_t *map = mmap(NULL, size, PROT_READ, MAP_PRIVATE, fd, 0);
    if (map == MAP_FAILED) return false;
    unsigned char in[1024];
    bool all = true;
    for (size_t at = 0; all && at < size; at += sizeof(in) * (size_t)page) {
        const size_t part = size - at < sizeof(in) * (size_t)page ? size - at : sizeof(in) * (size_t)page;
        if (mincore(map + at, part, in) != 0) all = false;
        for (size_t i = 0; all && i < (part + (size_t)page - 1) / (size_t)page; i++) all = in[i] & 1;
    }
    munmap(map, size);
    return all;
}

// The file, open and at its first byte of art, when it is whole, holds `key`'s art and is to be used; else -1. Art with one
// picture for both lights is held by a file of either; one of the other light is used only while all of it is in memory.
// `*holds` says the file has the art, used or not.
static int kept_open(const char *path, const BakedKey *key, const uint8_t *packed, size_t size, bool *holds) {
    *holds = false;
    const int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return -1;
    KeptHead want = { KEPT_MARK, *key };
    KeptHead got;
    struct stat file;
    if (fstat(fd, &file) == 0 && (uint64_t)file.st_size == sizeof(got) + (uint64_t)kept_bytes(key)
        && read(fd, &got, sizeof(got)) == (ssize_t)sizeof(got)) {
        const bool other = got.key.set != key->set && got.key.set <= 1 && key->set <= 1;
        if (other) want.key.set = got.key.set;
        uint32_t top;
        *holds = memcmp(&got, &want, sizeof(got)) == 0 && (!other || !baked_differs(packed, size, &top));
        if (*holds && (!other || resident(fd, (size_t)file.st_size))) return fd;
    }
    close(fd);
    return -1;
}

bool baked_kept_read(const char *path, const BakedKey *key, const uint8_t *packed, size_t size, uint8_t *to) {
    bool holds;
    const int fd = kept_open(path, key, packed, size, &holds);
    if (fd < 0) return false;
    posix_fadvise(fd, 0, 0, POSIX_FADV_SEQUENTIAL);
    size_t left = kept_bytes(key);
    while (left) {
        const ssize_t got = read(fd, to, left);
        if (got <= 0) break;
        to += got;
        left -= (size_t)got;
    }
    close(fd);
    return !left;
}

// What is wanted of the file now. One writer at a time takes it up.
static struct {
    pthread_mutex_t lock;
    pthread_cond_t changed; // signalled with each wish
    struct timespec due;    // on the monotonic clock: when the last wish has stood long enough
    char path[KEPT_PATH];
    BakedKey key;
    const uint8_t *packed;
    size_t size;
    atomic_uint turn; // goes up with each wish
    bool writing;
} wish = { .lock = PTHREAD_MUTEX_INITIALIZER };

// Under the lock, before the first use: `changed` counts on the monotonic clock. (pthread_cond_clockwait needs a newer
// Android than the library is built for.)
static bool changed_ready(void) {
    static bool ready;
    pthread_condattr_t how;
    if (ready || pthread_condattr_init(&how) != 0) return ready;
    ready = pthread_condattr_setclock(&how, CLOCK_MONOTONIC) == 0 && pthread_cond_init(&wish.changed, &how) == 0;
    pthread_condattr_destroy(&how);
    return ready;
}

static bool put(int fd, const void *from, size_t size, size_t at) {
    const uint8_t *p = from;
    while (size) {
        const ssize_t done = pwrite(fd, p, size, (off_t)at);
        if (done <= 0) return false;
        p += done;
        at += (size_t)done;
        size -= (size_t)done;
    }
    return true;
}

// The art, unpacked anew a strip at a time, so that no second copy of it is ever held.
static bool kept_fill(int fd, const BakedKey *key, const uint8_t *packed, size_t size, uint32_t turn) {
    Job job = { 0 };
    if (!strips_of(packed, size, key->set, 0, key->rows, false, &job) || !job.webp) return false;
    const KeptHead head = { KEPT_MARK, *key };
    if (!put(fd, &head, sizeof(head), 0)) return false;
    const size_t row = (size_t)key->w * 4;
    uint32_t rows = 0;
    for (uint32_t i = 0; i < job.count; i++) {
        if (atomic_load(&wish.turn) != turn) return false;
        Strip s = job.strips[i];
        const size_t at = sizeof(head) + s.top * row;
        s.top = 0;
        uint8_t *strip = malloc(s.rows * row);
        const bool ok = strip && unpack(&s, strip, key->w) && put(fd, strip, s.rows * row, at);
        free(strip);
        if (!ok) return false;
        rows += s.rows;
    }
    return rows == key->rows;
}

// Whether the flash `fd` is on has `need` bytes free for us.
static bool has_room(int fd, uint64_t need) {
    struct statvfs room;
    return fstatvfs(fd, &room) == 0 && (uint64_t)room.f_bavail * room.f_frsize >= need;
}

// Written beside the file and moved over it once it is on flash, so the file is never half written. The lock on the one
// beside keeps two processes from writing it at once.
static void kept_write(const char *path, const BakedKey *key, const uint8_t *packed, size_t size, uint32_t turn) {
    char beside[KEPT_PATH + 8];
    snprintf(beside, sizeof(beside), "%s.new", path);
    const int fd = open(beside, O_WRONLY | O_CREAT | O_CLOEXEC, 0600);
    if (fd < 0) return;
    struct stat held, named;
    // Another writer has it, or it was moved over the file between the open and the lock.
    if (flock(fd, LOCK_EX | LOCK_NB) != 0 || fstat(fd, &held) != 0 || stat(beside, &named) != 0
        || held.st_ino != named.st_ino) {
        close(fd);
        return;
    }
    if (!packed || !kept_bytes(key) || kept_bytes(key) > KEPT_MOST) { // nothing to keep: the last one's goes
        unlink(path);
        unlink(beside);
        close(fd);
        return;
    }
    bool holds;
    const int there = kept_open(path, key, packed, size, &holds);
    if (there >= 0 || atomic_load(&wish.turn) != turn) { // nothing to do, or no longer wanted: the file stays
        if (there >= 0) close(there);
        unlink(beside);
        close(fd);
        return;
    }
    // Never two on flash. Another's goes at once; one that holds this art stays when space is already known to be low.
    // Room for the new one is asked once the old is gone: an open reader can keep its blocks from coming free.
    if (!holds) unlink(path);
    const bool ok = ftruncate(fd, 0) == 0 && (!holds || (has_room(fd, KEPT_ROOM) && unlink(path) == 0))
        && has_room(fd, KEPT_ROOM + kept_bytes(key)) && kept_fill(fd, key, packed, size, turn) && fsync(fd) == 0;
    if (!ok || rename(beside, path) != 0) unlink(beside);
    close(fd);
}

static void *kept_work(void *unused) {
    (void)unused;
    pthread_setname_np(pthread_self(), "scene-keep");
    setpriority(PRIO_PROCESS, (id_t)gettid(), 10);
    for (;;) {
        // Looking through the themes writes nothing: only one that stays is kept.
        pthread_mutex_lock(&wish.lock);
        uint32_t turn;
        int woke;
        do { // a new wish, or a wake for nothing: waits on, for the time now set
            turn = atomic_load(&wish.turn);
            const struct timespec due = wish.due;
            woke = pthread_cond_timedwait(&wish.changed, &wish.lock, &due);
        } while (woke == 0 || atomic_load(&wish.turn) != turn);
        char path[KEPT_PATH];
        const BakedKey key = wish.key;
        const uint8_t *packed = wish.packed;
        const size_t size = wish.size;
        memcpy(path, wish.path, sizeof(path));
        pthread_mutex_unlock(&wish.lock);
        kept_write(path, &key, packed, size, turn);
        pthread_mutex_lock(&wish.lock);
        const bool done = atomic_load(&wish.turn) == turn;
        if (done) wish.writing = false;
        pthread_mutex_unlock(&wish.lock);
        if (done) return NULL;
    }
}

void baked_keep(const char *path, const BakedKey *key, const uint8_t *packed, size_t size) {
    if (strlen(path) >= sizeof(wish.path)) return;
    pthread_mutex_lock(&wish.lock);
    if (!changed_ready()) { // nothing is kept: the art is unpacked as ever
        pthread_mutex_unlock(&wish.lock);
        return;
    }
    strcpy(wish.path, path);
    wish.key = *key;
    wish.packed = packed;
    wish.size = size;
    atomic_fetch_add(&wish.turn, 1);
    clock_gettime(CLOCK_MONOTONIC, &wish.due);
    wish.due.tv_sec += KEPT_AFTER_S;
    pthread_cond_signal(&wish.changed);
    pthread_t thread;
    if (!wish.writing && pthread_create(&thread, NULL, kept_work, NULL) == 0) {
        pthread_detach(thread);
        wish.writing = true;
    }
    pthread_mutex_unlock(&wish.lock);
}
