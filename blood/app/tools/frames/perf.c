// The desk harness's counter: instructions retired by this thread, user space only.
#include <linux/perf_event.h>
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
