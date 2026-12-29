// The desk harness's counter: instructions retired by this thread, user space only.
#include <linux/perf_event.h>
#include <stdio.h>
#include <stdlib.h>
#include <fcntl.h>
#include <string.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <stdint.h>

static int fd = -2;

uint64_t desk_instructions(void) {
    if (fd == -2) {
        struct perf_event_attr a;
        memset(&a, 0, sizeof a);
        a.size = sizeof a;
        a.type = PERF_TYPE_HARDWARE;
        a.config = PERF_COUNT_HW_INSTRUCTIONS;
        a.exclude_kernel = 1;
        a.exclude_hv = 1;
        fd = syscall(SYS_perf_event_open, &a, 0, -1, -1, 0);
    }
    uint64_t n = 0;
    if (fd < 0 || read(fd, &n, sizeof n) != sizeof n) return 0;
    return n;
}

// Under `--perf` the recorder starts off and is on only for what is metered: DESK_PERF_CTL is its control pipe, and
// the answer on DESK_PERF_CTL.ack says it has happened.
void desk_record(int32_t on) {
    static int pipe = -2, ack = -1;
    if (pipe == -2) {
        const char *path = getenv("DESK_PERF_CTL");
        char back[512];
        pipe = path ? open(path, O_WRONLY) : -1;
        if (pipe >= 0 && snprintf(back, sizeof back, "%s.ack", path) > 0) ack = open(back, O_RDONLY);
    }
    if (pipe < 0) return;
    char said[16];
    if (write(pipe, on ? "enable\n" : "disable\n", on ? 7 : 8) < 0 || read(ack, said, sizeof said) <= 0) pipe = -1;
}

// Desk stubs for ui.AndroidViewHost side-channel callbacks.
void blood_android_set_wake_delay(uint64_t host, int64_t delay_ns) {
    (void)host;
    (void)delay_ns;
}

void blood_android_set_frame_rate(uint64_t host, uint32_t kind, uint32_t hz_milli) {
    (void)host;
    (void)kind;
    (void)hz_milli;
}
