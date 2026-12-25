// Whether a frame has reached the screen since the last time of asking. Blood's host knows, but its interface library drops
// the answer, so this compiles the host with its present call renamed and puts one in front that
// keeps it. The render thread sets the flag and the main thread reads it.
// Two more answers for the shell cross between the same two threads, so they are kept here too.
//
// It also puts itself between BloodView and three of the host's calls: each frame is timed against its vsync for the
// meter and for Android's performance hint, which is closed with the surface.
#define blood_ui_present_frame next_host_present_frame
#define blood_android_register_view next_host_register_view
#include "android/host/native_activity.c"
#undef blood_ui_present_frame
#undef blood_android_register_view

#include "hint.h"

#include <stdatomic.h>

// The meter: frames, late ones and the worst, for the interface (0) and the scene (1), each theme by its scene's kind.
// In memory only. The scene's worst is the longest time between two pictures, the interface's from vsync to handed over.
enum { METERS = 2, THEMES = 3 };
static _Atomic uint32_t meter[METERS][THEMES][3];

uint32_t next_theme(void); // scene_jni.c

void next_meter_add(uint32_t which, bool late, uint32_t us) {
    const uint32_t theme = next_theme();
    if (which >= METERS || theme >= THEMES) return;
    _Atomic uint32_t *at = meter[which][theme]; // one writer for each of the two
    atomic_fetch_add_explicit(&at[0], 1, memory_order_relaxed);
    if (late) atomic_fetch_add_explicit(&at[1], 1, memory_order_relaxed);
    if (us > atomic_load_explicit(&at[2], memory_order_relaxed)) atomic_store_explicit(&at[2], us, memory_order_relaxed);
}

// The theme on screen: frames, late, worst us for the interface, then for the scene.
void next_meter_read(int64_t out[METERS * 3]) {
    const uint32_t theme = next_theme() < THEMES ? next_theme() : 0;
    for (uint32_t i = 0; i < METERS * 3; i++) out[i] = atomic_load_explicit(&meter[i / 3][theme][i % 3], memory_order_relaxed);
}

static _Thread_local uint64_t handed_ns; // when this tick's frame was handed over, or 0
static _Thread_local Hint ui_hint;

// The display's frame time: the shortest of the last few steps between ticks. 120 Hz until two have been seen.
static uint64_t frame_period(uint64_t vsync) {
    static _Thread_local uint64_t last, steps[8], at;
    const uint64_t step = vsync - last;
    last = vsync;
    if (step > 4000000ull && step < 40000000ull) steps[at++ % 8] = step;
    uint64_t least = 0;
    for (int i = 0; i < 8; i++)
        if (steps[i] && (!least || steps[i] < least)) least = steps[i];
    return least ? least : 8333333ull;
}

static jint next_view_event(JNIEnv *env, jclass cls, jlong token, jint kind, jint mods, jint a, jint b, jlong time_ns,
                            jbyteArray text, jbooleanArray live, jboolean reduced) {
    if (kind != BLOOD_ANDROID_EV_TICK) return view_event(env, cls, token, kind, mods, a, b, time_ns, text, live, reduced);
    const uint64_t vsync = (uint64_t)time_ns, start = clock_ns(), period = frame_period(vsync);
    handed_ns = 0;
    const jint flags = view_event(env, cls, token, kind, mods, a, b, time_ns, text, live, reduced);
    if (handed_ns > vsync) {
        const uint64_t took = handed_ns - vsync;
        next_meter_add(0, took > period, (uint32_t)(took / 1000));
        hint_report(&ui_hint, period, handed_ns - start);
    }
    return flags;
}

static jboolean next_view_window(JNIEnv *env, jclass cls, jlong token, jobject surface, jint width, jint height,
                                 jfloat density) {
    const jboolean shown = view_window(env, cls, token, surface, width, height, density);
    if (!shown) hint_close(&ui_hint);
    return shown;
}

static void next_view_close(JNIEnv *env, jclass cls, jlong token) {
    hint_close(&ui_hint);
    view_close(env, cls, token);
}

int32_t blood_android_register_view(uint64_t java_vm) {
    const int32_t answer = next_host_register_view(java_vm);
    JavaVM *vm = (JavaVM *)(uintptr_t)java_vm;
    JNIEnv *env = NULL;
    if (answer != JNI_VERSION_1_6 || (*vm)->GetEnv(vm, (void **)&env, JNI_VERSION_1_6) != JNI_OK) return answer;
    jclass type = (*env)->FindClass(env, "org/bloodlang/ui/BloodView");
    static const JNINativeMethod methods[] = {
        { "close", "(J)V", (void *)next_view_close },
        { "window", "(JLandroid/view/Surface;IIF)Z", (void *)next_view_window },
        { "event", "(JIIIIJ[B[ZZ)I", (void *)next_view_event },
    };
    // Without these the host's own stay, and only the meter and the hints are missing.
    if (type) (*env)->RegisterNatives(env, type, methods, sizeof(methods) / sizeof(methods[0]));
    if ((*env)->ExceptionCheck(env)) (*env)->ExceptionClear(env);
    if (type) (*env)->DeleteLocalRef(env, type);
    return answer;
}

static _Atomic uint32_t drawn;

uint32_t next_drawn(void) { return atomic_exchange(&drawn, 0); }

static _Atomic uint32_t counting; // the numbers line shows
static _Atomic uint64_t row;      // where the row was last drawn, as bridge.blood packs it

// Showing the numbers starts the meter again.
void next_set_counting(uint32_t on) {
    if (on && !atomic_exchange(&counting, on)) {
        for (uint32_t i = 0; i < METERS * THEMES * 3; i++) atomic_store(&meter[i / (THEMES * 3)][i / 3 % THEMES][i % 3], 0);
    }
    atomic_store(&counting, on);
}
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
    if (us != 0) {
        atomic_store(&drawn, 1);
        handed_ns = clock_ns();
    }
    return us;
}
