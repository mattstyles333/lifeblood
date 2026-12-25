// Whether a frame has reached the screen since the last time of asking. Blood's host knows, but its interface library drops
// the answer, so this compiles the host with its present call renamed and puts one in front that
// keeps it. The render thread sets the flag and the main thread reads it.
// Two more answers for the shell cross between the same two threads, so they are kept here too.
#define blood_ui_present_frame next_host_present_frame
#include "android/host/native_activity.c"
#undef blood_ui_present_frame

#include <stdatomic.h>

static _Atomic uint32_t drawn;

uint32_t next_drawn(void) { return atomic_exchange(&drawn, 0); }

static _Atomic uint32_t counting; // the numbers line shows
static _Atomic uint64_t row;      // where the row was last drawn, as bridge.blood packs it

void next_set_counting(uint32_t on) { atomic_store(&counting, on); }
uint32_t next_counting(void) { return atomic_load(&counting); }
void next_set_row(uint64_t bounds) { atomic_store(&row, bounds); }
uint64_t next_row(void) { return atomic_load(&row); }

BLOOD_ANDROID_EXPORT uint64_t blood_ui_present_frame(
    uint64_t host, const QuadInst *quads, uint64_t quads_len, const TriInst *tris, uint64_t tris_len,
    const IconRun *icons, uint64_t icons_len, const TextRun *runs, uint64_t runs_len,
    const uint8_t *text, uint64_t text_len, const StrokeInst *strokes, uint64_t strokes_len,
    const ImageInst *images, uint64_t images_len, const ClipRect *clips, uint64_t clips_len,
    uint64_t flags, uint64_t sidebar_w_milli) {
    // Microseconds spent, or 0 when nothing was shown.
    uint64_t us = next_host_present_frame(host, quads, quads_len, tris, tris_len, icons, icons_len, runs,
                                          runs_len, text, text_len, strokes, strokes_len, images, images_len,
                                          clips, clips_len, flags, sidebar_w_milli);
    if (us != 0) atomic_store(&drawn, 1);
    return us;
}
