// One scene measurement on a desk: `perf_scene KIND MODE FRAMES WxH clock_top clock_foot`. MODE is first, moving, rest or
// dark. Only the measured part is counted: under `perf stat --control` (PERF_CTL, PERF_ACK: fds), between strace marks
// (PERF_MARK set), and by the malloc wrappers below. Driven by perf.py.
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <unistd.h>

#include "scene.h"
#include "perf_count.h"

// A loaded host can leave the last picture unfinished: asked again until this one is drawn.
static bool drawn(OpagentScene *scene, uint64_t *now) {
    for (int i = 0; i < 2000; i++) {
        const uint32_t answer = opagent_scene_tick(scene, *now);
        if (answer != SCENE_WAIT) return answer == SCENE_DREW;
        usleep(5000);
        *now += 16666667ull; // its own wait before trying again is by this clock
    }
    return false;
}

int main(int argc, char **argv) {
    if (argc != 7) return 2;
    const uint32_t kind = (uint32_t)strtoul(argv[1], NULL, 10), frames = (uint32_t)strtoul(argv[3], NULL, 10);
    const char *mode = argv[2];
    unsigned w, h;
    if (sscanf(argv[4], "%ux%u", &w, &h) != 2) return 2;
    const float top = strtof(argv[5], NULL), foot = strtof(argv[6], NULL);
    const bool first = !strcmp(mode, "first"), dark = !strcmp(mode, "dark"), moving = !strcmp(mode, "moving");
    OpagentSceneState state = { .time_of_day = dark ? 23.0f / 24.0f : 0.5f, .kind = kind };
    OpagentStage stage = { .digits = 0x0941, .home = 1.0f, .text = 1.0f, .clock_x = 0.08f, .clock_y = top,
        .clock_w = 0.84f, .clock_h = foot - top, .night = dark, .charge = 0.7f };
    OpagentPet pet = { .feet = 0.775f, .tall = 0.14f, .shown = 1 };
    uint64_t now = 1000000000ull;

    if (first) perf_begin();
    OpagentScene *scene = opagent_scene_create(7, 0);
    opagent_scene_set_state(scene, &state);
    opagent_scene_set_offscreen(scene, w, h);
    opagent_scene_set_quality(scene, 1.0f, 60);
    opagent_scene_set_stage(scene, &stage);
    opagent_scene_set_pet(scene, &pet);
    if (!drawn(scene, &now)) return 3;
    if (first) perf_end();
    uint32_t drew = first ? 1 : 0;
    if (!first) {
        // As the phone does while nothing moves (`SceneLoop.prepare`): what it builds then isn't part of a frame.
        // Before the warm-up frame: the desk's driver compiles what is new on its first draw.
        while (opagent_scene_prepare(scene)) {}
        if (!drawn(scene, (now += 16666667ull, &now))) return 3;
        perf_begin();
        for (uint32_t i = 0; i < frames; i++) {
            if (moving) { // a swipe between pages with a finger on the glass
                state.page = (float)(i + 1) / (float)frames;
                state.pointer_x = state.page - 0.5f;
                stage.home = 1.0f - state.page;
                stage.sessions = state.page;
                opagent_scene_set_state(scene, &state);
                opagent_scene_set_stage(scene, &stage);
            }
            if (!drawn(scene, (now += 16666667ull, &now))) return 3;
            drew++;
        }
        perf_end();
    }
    OpagentSceneStats stats;
    opagent_scene_stats(scene, &stats);
    long peak = 0;
    char line[256];
    FILE *status = fopen("/proc/self/status", "r");
    while (status && fgets(line, sizeof(line), status))
        if (sscanf(line, "VmHWM: %ld", &peak) == 1) break;
    if (status) fclose(status);
    printf("PERF drew=%u gpu=%llu peak_kb=%ld allocs=%llu bytes=%llu\n", drew, (unsigned long long)stats.gpu_bytes, peak,
        (unsigned long long)atomic_load(&perf_allocs), (unsigned long long)atomic_load(&perf_alloc_bytes));
    opagent_scene_destroy(scene);
    return 0;
}
