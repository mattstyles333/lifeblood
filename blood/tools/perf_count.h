// Counting for one measured region: instructions (perf stat --control), allocations (glibc's malloc wrapped), and
// marks that strace shows. Include in exactly one C file of a program.
#ifndef PERF_COUNT_H
#define PERF_COUNT_H
#include <stdatomic.h>
#include <stddef.h>
#include <stdlib.h>
#include <sys/syscall.h>
#include <unistd.h>

extern void *__libc_malloc(size_t), *__libc_calloc(size_t, size_t), *__libc_realloc(void *, size_t),
    *__libc_memalign(size_t, size_t);

static atomic_int perf_armed;
static atomic_ullong perf_allocs, perf_alloc_bytes;

static void perf_note(size_t n) {
    if (!atomic_load_explicit(&perf_armed, memory_order_relaxed)) return;
    atomic_fetch_add_explicit(&perf_allocs, 1, memory_order_relaxed);
    atomic_fetch_add_explicit(&perf_alloc_bytes, n, memory_order_relaxed);
}

void *malloc(size_t n) { perf_note(n); return __libc_malloc(n); }
void *calloc(size_t a, size_t b) { perf_note(a * b); return __libc_calloc(a, b); }
void *realloc(void *p, size_t n) { perf_note(n); return __libc_realloc(p, n); }
void *aligned_alloc(size_t a, size_t n) { perf_note(n); return __libc_memalign(a, n); }
void *memalign(size_t a, size_t n) { perf_note(n); return __libc_memalign(a, n); }
int posix_memalign(void **out, size_t a, size_t n) {
    perf_note(n);
    void *p = __libc_memalign(a, n);
    if (!p) return 12;
    *out = p;
    return 0;
}

static void perf_ctl(const char *command) {
    const char *ctl = getenv("PERF_CTL"), *ack = getenv("PERF_ACK");
    if (!ctl || !ack) return;
    char got[8];
    size_t n = 0;
    while (command[n]) n++;
    if (write(atoi(ctl), command, n) != (ssize_t)n || read(atoi(ack), got, sizeof(got)) <= 0) _exit(9);
}

static void perf_mark(const char *mark) {
    if (getenv("PERF_MARK")) syscall(SYS_write, -7, mark, 2);
}

static void perf_begin(void) {
    perf_mark("PB");
    perf_ctl("enable\n");
    atomic_store(&perf_armed, 1);
}

static void perf_end(void) {
    atomic_store(&perf_armed, 0);
    perf_ctl("disable\n");
    perf_mark("PE");
}
#endif
