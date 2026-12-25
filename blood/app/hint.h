// Android's performance hints (APerformanceHint, API 33), looked up at run time: below that, or on a phone without them,
// nothing happens. A session belongs to the thread that uses it and is kept in that thread's own storage, so only that
// thread can report to it or close it.
#ifndef NEXT_HINT_H
#define NEXT_HINT_H

#include <dlfcn.h>
#include <pthread.h>
#include <stddef.h>
#include <stdint.h>
#include <time.h>
#include <unistd.h>

typedef struct Hint {
    void *session;
    uint64_t target; // ns, as last told
    bool refused;    // asked once and got none
} Hint;

static struct {
    void *(*manager)(void);
    void *(*create)(void *, const int32_t *, size_t, int64_t);
    int (*target)(void *, int64_t);
    int (*actual)(void *, int64_t);
    void (*close)(void *);
} hint_api;

static void hint_find(void) {
    void *library = dlopen("libandroid.so", RTLD_NOW | RTLD_LOCAL);
    if (!library) return;
    hint_api.manager = (__typeof__(hint_api.manager))dlsym(library, "APerformanceHint_getManager");
    hint_api.create = (__typeof__(hint_api.create))dlsym(library, "APerformanceHint_createSession");
    hint_api.target = (__typeof__(hint_api.target))dlsym(library, "APerformanceHint_updateTargetWorkDuration");
    hint_api.actual = (__typeof__(hint_api.actual))dlsym(library, "APerformanceHint_reportActualWorkDuration");
    hint_api.close = (__typeof__(hint_api.close))dlsym(library, "APerformanceHint_closeSession");
}

static inline uint64_t clock_ns(void) {
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    return (uint64_t)now.tv_sec * 1000000000ull + (uint64_t)now.tv_nsec;
}

// `work` ns were spent on a frame that had `target` ns.
static void hint_report(Hint *h, uint64_t target, uint64_t work) {
    static pthread_once_t once = PTHREAD_ONCE_INIT;
    if (h->refused || !target || !work) return;
    if (!h->session) {
        pthread_once(&once, hint_find);
        if (hint_api.manager && hint_api.create && hint_api.target && hint_api.actual && hint_api.close) {
            void *manager = hint_api.manager();
            const int32_t thread = gettid();
            if (manager) h->session = hint_api.create(manager, &thread, 1, (int64_t)target);
        }
        h->refused = !h->session;
        if (h->refused) return;
        h->target = target;
    }
    if (h->target != target) {
        h->target = target;
        hint_api.target(h->session, (int64_t)target);
    }
    hint_api.actual(h->session, (int64_t)work);
}

static void hint_close(Hint *h) {
    if (h->session) hint_api.close(h->session);
    *h = (Hint){ 0 };
}

#endif
