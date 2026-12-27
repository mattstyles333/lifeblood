// Appended after desk/stubs.c and ../../tools/perf_count.h in the perf build of the desk host. In a measured region
// the GPU is given nothing (wgpuQueueSubmit does nothing), so instructions are the interface's own work and the
// encoding of its draws, not llvmpipe shading them; draw calls, instances and uploaded bytes are counted on the way.
#include <dlfcn.h>
#include <stdio.h>

static atomic_ullong perf_draws, perf_instances, perf_upload;

#define NEXT(name) static __typeof__(&name) next; if (!next) next = (__typeof__(&name))dlsym(RTLD_NEXT, #name)
#define ARMED atomic_load_explicit(&perf_armed, memory_order_relaxed)

void wgpuRenderPassEncoderDraw(void *p, uint32_t v, uint32_t i, uint32_t fv, uint32_t fi) {
    NEXT(wgpuRenderPassEncoderDraw);
    if (ARMED) { atomic_fetch_add(&perf_draws, 1); atomic_fetch_add(&perf_instances, i); }
    next(p, v, i, fv, fi);
}

void wgpuRenderPassEncoderDrawIndexed(void *p, uint32_t n, uint32_t i, uint32_t first, int32_t base, uint32_t fi) {
    NEXT(wgpuRenderPassEncoderDrawIndexed);
    if (ARMED) { atomic_fetch_add(&perf_draws, 1); atomic_fetch_add(&perf_instances, i); }
    next(p, n, i, first, base, fi);
}

void wgpuQueueWriteBuffer(void *q, void *b, uint64_t at, const void *data, size_t n) {
    NEXT(wgpuQueueWriteBuffer);
    if (ARMED) atomic_fetch_add(&perf_upload, n);
    next(q, b, at, data, n);
}

void wgpuQueueWriteTexture(void *q, const void *to, const void *data, size_t n, const void *layout, const void *size) {
    NEXT(wgpuQueueWriteTexture);
    if (ARMED) atomic_fetch_add(&perf_upload, n);
    next(q, to, data, n, layout, size);
}

void wgpuQueueSubmit(void *q, size_t n, const void *commands) {
    NEXT(wgpuQueueSubmit);
    if (!ARMED) next(q, n, commands);
}

void next_perf_begin(void) { perf_begin(); }

void next_perf_end(void) {
    perf_end();
    fprintf(stderr, "PERF allocs=%llu bytes=%llu draws=%llu instances=%llu upload=%llu\n",
        (unsigned long long)atomic_load(&perf_allocs), (unsigned long long)atomic_load(&perf_alloc_bytes),
        (unsigned long long)atomic_load(&perf_draws), (unsigned long long)atomic_load(&perf_instances),
        (unsigned long long)atomic_load(&perf_upload));
    fflush(stderr);
    _exit(0); // the frames after the region would be drawn with a queue that was never given them
}
