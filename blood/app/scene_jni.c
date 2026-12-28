// Scene.kt's way into libopagent_scene.so. The scene is its own library, opened here by name: without it the interface
// still loads and `open` answers 0. This file and Scene.kt are all that know the scene's C interface.
#include "../scene/host/bedside_still.h"
#include "../scene/host/scene.h"

#include "android/host/vulkan_android.h"
#include "hint.h"

#include <android/native_window_jni.h>
#include <dlfcn.h>
#include <jni.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdlib.h>
#include <string.h>

void next_meter_add(uint32_t which, bool late, uint32_t us); // drawn.c
void next_meter_read(int64_t out[6]);

static struct {
    __typeof__(&opagent_scene_create) create;
    __typeof__(&opagent_scene_destroy) destroy;
    __typeof__(&opagent_scene_set_surface) set_surface;
    __typeof__(&opagent_scene_set_state) set_state;
    __typeof__(&opagent_scene_touch) touch;
    __typeof__(&opagent_scene_set_quality) set_quality;
    __typeof__(&opagent_scene_tick) tick;
    __typeof__(&opagent_scene_pause) pause;
    __typeof__(&opagent_scene_resume) resume;
    __typeof__(&opagent_scene_stats) stats;
} api;

// What only a newer scene has: Glass and panels. The engine takes six numbers a panel, in the order the shell sends them.
static void (*set_panels)(OpagentScene *, const float *, uint32_t);
// Found by the scene's thread as it loads, called by the main one.
static void (*_Atomic hurry)(uint32_t);
static __typeof__(&opagent_scene_set_cache) set_cache;
static __typeof__(&opagent_scene_prepare) prepare;
static __typeof__(&opagent_scene_set_pet) set_pet;
static __typeof__(&opagent_scene_stir) stir;
static __typeof__(&opagent_scene_set_stage) set_stage;
static __typeof__(&opagent_scene_set_ambience) set_ambience;
static __typeof__(&opagent_scene_set_voyage_view) set_voyage_view;

// The scene thread is the only caller of everything below but `next_set_page`, so `api` needs no lock.
static bool load_scene(void) {
    if (api.create) return true;
    void *library = dlopen("libopagent_scene.so", RTLD_NOW | RTLD_LOCAL);
    if (!library) return false;
#define FIND(name) (api.name = (__typeof__(api.name))dlsym(library, "opagent_scene_" #name))
    bool whole = FIND(destroy) && FIND(set_surface) && FIND(set_state) && FIND(touch) && FIND(set_quality) &&
        FIND(tick) && FIND(pause) && FIND(resume) && FIND(stats) && FIND(create);
#undef FIND
    if (!whole) {
        api.create = NULL;
        dlclose(library);
    }
    else {
        set_panels = (__typeof__(set_panels))dlsym(library, "opagent_scene_set_panels");
        set_cache = (__typeof__(set_cache))dlsym(library, "opagent_scene_set_cache");
        atomic_store(&hurry, (void (*)(uint32_t))dlsym(library, "opagent_scene_hurry"));
        prepare = (__typeof__(prepare))dlsym(library, "opagent_scene_prepare");
        set_pet = (__typeof__(set_pet))dlsym(library, "opagent_scene_set_pet");
        stir = (__typeof__(stir))dlsym(library, "opagent_scene_stir");
        set_stage = (__typeof__(set_stage))dlsym(library, "opagent_scene_set_stage");
        set_ambience = (__typeof__(set_ambience))dlsym(library, "opagent_scene_set_ambience");
        set_voyage_view = (__typeof__(set_voyage_view))dlsym(library, "opagent_scene_set_voyage_view");
    }
    return whole;
}

static OpagentScene *scene_of(jlong handle) { return (OpagentScene *)(uintptr_t)handle; }

// The page position comes from the interface's thread and the rest of the state from the scene's. The lock keeps the
// scene alive while the page is told, and the state whole.
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static OpagentScene *showing;
static OpagentSceneState state;
static bool told; // the shell has given a state
static float page;
static _Atomic uint32_t kind = SCENE_SIGNAL;
static uint32_t agents;
static uint32_t year; // the season and the day

uint32_t next_theme(void) { return atomic_load(&kind); }

// The panels as the interface last reported them, under `lock`. The scene is handed these, whole, straight from the
// interface's thread, and takes the latest at the start of its own frame.
enum { MOST_PANELS = 8, EACH = 6 };
static float panels_now[MOST_PANELS * EACH];
static uint32_t panel_count;

// What the stages were last told, under `lock`.
static OpagentStage stage_now;
static bool staged;

static void give_stage(void) {
    if (showing && staged && set_stage) set_stage(showing, &stage_now);
}

static void give_panels(void) {
    if (showing && set_panels) set_panels(showing, panels_now, panel_count);
}

// What moves: one change is a jump, a second within a tenth of a second is motion. Panels count by where they are, not
// by how strong. A hand-over to another theme is motion for as long as it lasts.
static _Atomic uint64_t moved_ns, gliding_ns;
static const uint64_t APART_NS = 100000000ull, HANDOVER_NS = 900000000ull;

static void changed(uint64_t *last) {
    const uint64_t now = clock_ns();
    if (now - *last < APART_NS) atomic_store(&moved_ns, now);
    *last = now;
}

void next_set_page(float at) {
    static uint64_t last; // the interface's thread only
    pthread_mutex_lock(&lock);
    if (page != at) changed(&last);
    page = at;
    if (showing && told && state.page != at) {
        state.page = at;
        api.set_state(showing, &state);
    }
    pthread_mutex_unlock(&lock);
}

// The panels go the long way, through `Bridge.panels` and the scene's own thread: only that thread can start its
// vsyncs again after SCENE_REST, and it looks the scene's function up.
static JavaVM *machine;
static jclass bridge;
static jmethodID panels_to;

static void wake_with(const float *values, uint64_t count) {
    JNIEnv *env = NULL;
    // The interface's thread is Java's, so it is attached already.
    if (!panels_to || count > 48 || (*machine)->GetEnv(machine, (void **)&env, JNI_VERSION_1_6) != JNI_OK) return;
    jfloatArray array = (*env)->NewFloatArray(env, (jsize)count);
    if (array) {
        if (count) (*env)->SetFloatArrayRegion(env, array, 0, (jsize)count, values);
        (*env)->CallStaticVoidMethod(env, bridge, panels_to, array);
        (*env)->DeleteLocalRef(env, array);
    }
    if ((*env)->ExceptionCheck(env)) (*env)->ExceptionClear(env);
}

void next_set_panels(const float *values, uint64_t count) {
    static uint64_t last; // the interface's thread only
    if (count > MOST_PANELS * EACH) return;
    pthread_mutex_lock(&lock);
    bool moved = count / EACH != panel_count;
    for (uint32_t i = 0; !moved && i < panel_count; i++)
        moved = memcmp(&panels_now[i * EACH], &values[i * EACH], 4 * sizeof(float)) != 0;
    if (moved) changed(&last);
    panel_count = (uint32_t)(count / EACH);
    if (count) memcpy(panels_now, values, count * sizeof(float));
    give_panels();
    give_stage();
    pthread_mutex_unlock(&lock);
    // Java is told too: only the scene's thread can start its vsyncs again.
    wake_with(values, count);
}

// The stage as `find_stage` (stage.blood) lays it out: 16 numbers, then six for each mark.
void next_set_stage(const float *v, uint64_t count) {
    if (count != 16 + STAGE_MARKS * 6) return;
    OpagentStage s = {
        .clock_x = v[0], .clock_y = v[1], .clock_w = v[2], .clock_h = v[3], .digits = (uint32_t)v[4],
        .home = v[5], .sessions = v[6], .sheet = v[7], .other = v[8], .text = v[9], .needs = (uint32_t)v[10],
        .mark_count = (uint32_t)v[11], .weather = (uint32_t)v[12], .night = (uint32_t)v[13],
        .charge = v[14], .charging = (uint32_t)v[15],
    };
    for (uint32_t i = 0; i < STAGE_MARKS; i++) {
        const float *m = v + 16 + i * 6;
        s.marks[i] = (OpagentMark){ m[0], m[1], m[2], m[3], (uint32_t)m[5], m[4] };
    }
    float panels[MOST_PANELS * EACH];
    pthread_mutex_lock(&lock);
    stage_now = s;
    staged = true;
    give_stage();
    const uint32_t many = panel_count * EACH;
    memcpy(panels, panels_now, many * sizeof(float));
    pthread_mutex_unlock(&lock);
    // As for the panels: the scene's thread may be resting, and only it can start its vsyncs again.
    wake_with(panels, many);
}

static _Thread_local Hint scene_hint; // the scene's thread only, as are the calls that use it
static _Thread_local uint64_t scene_target_ns;

static jlong scene_open(JNIEnv *env, jclass type, jint seed, jfloat start) {
    (void)env, (void)type;
    if (!load_scene()) return 0;
    OpagentScene *scene = api.create((uint32_t)seed, start);
    pthread_mutex_lock(&lock);
    showing = scene;
    told = false;
    pthread_mutex_unlock(&lock);
    return (jlong)(uintptr_t)scene;
}

static void scene_close(JNIEnv *env, jclass type, jlong handle) {
    (void)env, (void)type;
    pthread_mutex_lock(&lock);
    if (showing == scene_of(handle)) showing = NULL;
    pthread_mutex_unlock(&lock);
    hint_close(&scene_hint);
    api.destroy(scene_of(handle));
}

static void scene_surface(JNIEnv *env, jclass type, jlong handle, jobject surface, jint width, jint height) {
    (void)type;
    // The scene takes its own reference, so this one is given back at once.
    ANativeWindow *window = surface ? ANativeWindow_fromSurface(env, surface) : NULL;
    if (!window) hint_close(&scene_hint);
    api.set_surface(scene_of(handle), window, window ? (uint32_t)width : 0, window ? (uint32_t)height : 0);
    if (window) ANativeWindow_release(window);
}

static void scene_state(JNIEnv *env, jclass type, jlong handle, jfloat day, jfloat x, jfloat y, jboolean calm) {
    (void)env, (void)type;
    // In the scene's own colours: a theme strength of 0 leaves the accent for later.
    pthread_mutex_lock(&lock);
    const OpagentSceneState now = {
        .time_of_day = day, .pointer_x = x, .pointer_y = y, .page = page, .calm = calm,
        .accent = 0xFF8A3B, .theme_strength = 0.0f, .kind = kind, .agents = agents, .year = year,
    };
    if (showing == scene_of(handle)) {
        state = now;
        told = true;
    }
    api.set_state(scene_of(handle), &now);
    pthread_mutex_unlock(&lock);
}

static void scene_kind(JNIEnv *env, jclass type, jlong handle, jint next) {
    (void)env, (void)type;
    // An older scene knows two kinds.
    if (next < 0 || next > (set_panels ? (jint)SCENE_KINDS - 1 : (jint)SCENE_SIGNAL)) return;
    pthread_mutex_lock(&lock);
    const bool other = atomic_exchange(&kind, (uint32_t)next) != (uint32_t)next;
    if (showing == scene_of(handle) && told) {
        if (other) atomic_store(&gliding_ns, clock_ns() + HANDOVER_NS);
        state.kind = kind;
        api.set_state(showing, &state);
    }
    pthread_mutex_unlock(&lock);
}

static void scene_agents(JNIEnv *env, jclass type, jlong handle, jint count) {
    (void)env, (void)type;
    pthread_mutex_lock(&lock);
    agents = count < 0 ? 0 : count > 8 ? 8 : (uint32_t)count;
    if (showing == scene_of(handle) && told) {
        state.agents = agents;
        api.set_state(showing, &state);
    }
    pthread_mutex_unlock(&lock);
}

static void scene_year(JNIEnv *env, jclass type, jlong handle, jint word) {
    (void)env, (void)type;
    pthread_mutex_lock(&lock);
    year = (uint32_t)word;
    if (showing == scene_of(handle) && told) {
        state.year = year;
        api.set_state(showing, &state);
    }
    pthread_mutex_unlock(&lock);
}

// The wake after a change of panels: `next_set_panels` has them already, and newer ones must not be written over.
static void scene_panels(JNIEnv *env, jclass type, jlong handle, jfloatArray values) {
    (void)env, (void)type, (void)handle, (void)values;
    pthread_mutex_lock(&lock);
    give_panels();
    give_stage();
    pthread_mutex_unlock(&lock);
}

// When something last moved on screen, on the clock of System.nanoTime.
static jlong scene_moved(JNIEnv *env, jclass type, jlong now) {
    (void)env, (void)type;
    const uint64_t moved = atomic_load(&moved_ns), gliding = atomic_load(&gliding_ns);
    const uint64_t glided = gliding < (uint64_t)now ? gliding : (uint64_t)now;
    return (jlong)(gliding && glided > moved ? glided : moved);
}

static void scene_counted(JNIEnv *env, jclass type, jboolean late, jint us) {
    (void)env, (void)type;
    next_meter_add(1, late, us < 0 ? 0 : (uint32_t)us);
}

static void scene_meter(JNIEnv *env, jclass type, jlongArray out) {
    (void)type;
    int64_t values[6];
    next_meter_read(values);
    jlong copy[9];
    for (int i = 0; i < 6; i++) copy[i] = values[i];
    // With room for them: the interface's frames presented, repeats skipped and draw calls, since the process began.
    uint64_t counts[3];
    blood_android_vulkan_counts(counts);
    copy[6] = (jlong)counts[0], copy[7] = (jlong)counts[1], copy[8] = (jlong)counts[2];
    jsize len = (*env)->GetArrayLength(env, out);
    (*env)->SetLongArrayRegion(env, out, 0, len < 9 ? 6 : 9, copy);
}

static void scene_cache(JNIEnv *env, jclass type, jlong handle, jstring path) {
    (void)type;
    if (!set_cache) return;
    const char *text = (*env)->GetStringUTFChars(env, path, NULL);
    if (!text) return;
    set_cache(scene_of(handle), text);
    (*env)->ReleaseStringUTFChars(env, path, text);
}

static jboolean scene_prepare(JNIEnv *env, jclass type, jlong handle) {
    (void)env, (void)type;
    return prepare && prepare(scene_of(handle)) != 0;
}

static void scene_stir(JNIEnv *env, jclass type, jlong handle) {
    (void)env, (void)type;
    if (stir) stir(scene_of(handle));
}

// The fields of `OpagentPet` in its order, or null for no pet.
static void scene_pet(JNIEnv *env, jclass type, jlong handle, jfloatArray values) {
    (void)type;
    if (!set_pet) return;
    jfloat v[30];
    if (!values) {
        set_pet(scene_of(handle), NULL);
        return;
    }
    if ((*env)->GetArrayLength(env, values) != 30) return;
    (*env)->GetFloatArrayRegion(env, values, 0, 30, v);
    OpagentPet pet = {
        .state = (uint32_t)v[0], .weather = (uint32_t)v[1], .hat = (uint32_t)v[2], .calm = (uint32_t)v[3],
        .touches = (uint32_t)v[4], .busy = v[5], .look_x = v[6], .look_y = v[7], .feet = v[8], .tall = v[9],
        .shown = (uint32_t)v[10], .cheap = (uint32_t)v[11], .kind = (uint32_t)v[12],
        .roams = (uint32_t)v[13], .head = v[14], .feel = (uint32_t)v[15],
        .x = v[16], .suit = v[17],
    };
    memcpy(pet.toy, v + 18, sizeof(pet.toy));
    set_pet(scene_of(handle), &pet);
}

// The fields of `OpagentAmbience` in its order.
static void scene_ambience(JNIEnv *env, jclass type, jlong handle, jfloatArray values) {
    (void)type;
    jfloat v[9];
    if (!set_ambience || !values || (*env)->GetArrayLength(env, values) != 9) return;
    (*env)->GetFloatArrayRegion(env, values, 0, 9, v);
    const OpagentAmbience now = {
        .rain = v[0], .snow = v[1], .cloud = v[2], .fog = v[3], .sun = v[4], .wind = v[5],
        .playing = (uint32_t)v[6], .colour = (uint32_t)v[7], .indoors = (uint32_t)v[8],
    };
    set_ambience(scene_of(handle), &now);
}

// Voyage from the pilot's seat. A still never gets it: the screen saver keeps the ship.
static void scene_view(JNIEnv *env, jclass type, jlong handle, jboolean seat) {
    (void)env, (void)type;
    if (set_voyage_view) set_voyage_view(scene_of(handle), seat);
}

static void scene_touch(JNIEnv *env, jclass type, jlong handle, jfloat x, jfloat y) {
    (void)env, (void)type;
    api.touch(scene_of(handle), x, y);
}

static void scene_quality(JNIEnv *env, jclass type, jlong handle, jfloat scale, jint fps) {
    (void)env, (void)type;
    scene_target_ns = 1000000000ull / (uint64_t)(fps > 0 ? fps : 30); // 0: coming to rest, at 30
    api.set_quality(scene_of(handle), scale, (uint32_t)fps);
}

static jint scene_tick(JNIEnv *env, jclass type, jlong handle, jlong ns) {
    (void)env, (void)type;
    const uint64_t start = clock_ns();
    const uint32_t answer = api.tick(scene_of(handle), (uint64_t)ns);
    if (answer == SCENE_DREW) hint_report(&scene_hint, scene_target_ns, clock_ns() - start);
    return (jint)answer;
}

static void scene_hurry(JNIEnv *env, jclass type, jboolean on) {
    (void)env, (void)type;
    void (*const say)(uint32_t) = atomic_load(&hurry);
    if (say) say(on == JNI_TRUE);
}

static void scene_shown(JNIEnv *env, jclass type, jlong handle, jboolean shown) {
    (void)env, (void)type;
    if (shown) api.resume(scene_of(handle));
    else api.pause(scene_of(handle));
}

// The last picture's width and height in one number.
static jlong scene_size(JNIEnv *env, jclass type, jlong handle) {
    (void)env, (void)type;
    OpagentSceneStats stats = { 0 };
    api.stats(scene_of(handle), &stats);
    return (jlong)stats.width << 32 | stats.height;
}

// The GPU memory for the numbers line: asked for, then of the lazily allocated part the committed and the asked for.
static void scene_memory(JNIEnv *env, jclass type, jlong handle, jlongArray out) {
    (void)type;
    OpagentSceneStats stats = { 0 };
    api.stats(scene_of(handle), &stats);
    const jlong values[3] = { (jlong)(stats.gpu_bytes + stats.lazy_bytes), (jlong)stats.lazy_committed,
        (jlong)stats.lazy_bytes };
    (*env)->SetLongArrayRegion(env, out, 0, 3, values);
}

// The screen saver's one still picture (`Scene.still`): a scene of its own, offscreen, gone when this returns. It never
// goes through `scene_open`, so `showing`, `kind` and all else that is Home's stay as they are, under it and after it.
// `values`: kind, the clock's x, y, w, h, the digits, the pet (below 0 none), his feet's y, his height and his x.
// `pixels` is a direct buffer of width * height RGBA. `cache` is the file its pipelines are kept in, its own alone.
static jboolean scene_still(JNIEnv *env, jclass type, jfloatArray values, jint width, jint height, jobject pixels,
    jstring cache) {
    (void)type;
    jfloat v[10];
    if (width <= 0 || height <= 0 || (*env)->GetArrayLength(env, values) != 10) return JNI_FALSE;
    (*env)->GetFloatArrayRegion(env, values, 0, 10, v);
    uint8_t *out = (*env)->GetDirectBufferAddress(env, pixels);
    const size_t length = (size_t)width * (size_t)height * 4;
    if (!out || (*env)->GetDirectBufferCapacity(env, pixels) < (jlong)length) return JNI_FALSE;
    void *library = dlopen("libopagent_scene.so", RTLD_NOW | RTLD_LOCAL);
    if (!library) return JNI_FALSE;
#define FIND(name) __typeof__(&opagent_scene_##name) name = (__typeof__(name))dlsym(library, "opagent_scene_" #name)
    FIND(create);
    FIND(destroy);
    FIND(set_state);
    FIND(set_offscreen);
    FIND(set_cache);
    FIND(set_quality);
    FIND(set_stage);
    FIND(set_pet);
    FIND(tick);
    FIND(read);
#undef FIND
    if (!create || !destroy || !set_state || !set_offscreen || !set_quality || !set_stage || !set_pet || !tick || !read)
        return JNI_FALSE;
    OpagentScene *scene = create(7, 0.0f);
    if (!scene) return JNI_FALSE;
    const OpagentSceneState now = { .time_of_day = 0.98f, .calm = 1, .accent = 0xFF8A3B, .kind = (uint32_t)v[0] };
    OpagentStage stage = {
        .clock_x = v[1], .clock_y = v[2], .clock_w = v[3], .clock_h = v[4], .digits = (uint32_t)v[5], .home = 1.0f,
        .text = 1.0f, .night = STAGE_BEDSIDE, .mark_count = 1,
    };
    stage.marks[0] = (OpagentMark){ .x = v[9], .y = v[7], .h = v[8], .kind = MARK_FLOOR, .weight = 1.0f };
    OpagentPet pet = { .state = 1, .calm = 1, .feet = v[7], .tall = v[8], .shown = 1, .kind = (uint32_t)v[6], .x = v[9] };
    // A look without a night of its own is drawn upright at its own size, whichever way the phone lies, then framed.
    const OpagentBedside *framed = opagent_bedside_place(now.kind, &stage, &pet);
    const int draw_w = framed ? BEDSIDE_WIDTH : width, draw_h = framed ? BEDSIDE_HEIGHT : height;
    const size_t draw_length = (size_t)draw_w * (size_t)draw_h * 4;
    set_state(scene, &now);
    set_offscreen(scene, (uint32_t)draw_w, (uint32_t)draw_h);
    // Before the first tick, which opens the GPU. Without it the pipelines are built every minute, and no worse.
    const char *path = set_cache ? (*env)->GetStringUTFChars(env, cache, NULL) : NULL;
    if (path) {
        set_cache(scene, path);
        (*env)->ReleaseStringUTFChars(env, cache, path);
    }
    set_quality(scene, 1.0f, 30);
    set_stage(scene, &stage);
    if (v[6] >= 0.0f) set_pet(scene, &pet);
    uint64_t at = clock_ns();
    uint32_t answer = SCENE_WAIT;
    bool drew = false;
    // A calm picture rests once it is whole; the bound is for one that never does.
    for (int i = 0; i < 400 && answer != SCENE_REST && answer != SCENE_LOST; i++, at += 33333333ull) {
        answer = tick(scene, at);
        drew = drew || answer == SCENE_DREW;
    }
    uint8_t *drawn = framed ? malloc(draw_length) : out;
    bool ok = drawn && drew && answer != SCENE_LOST && read(scene, drawn, framed ? draw_length : length);
    // The GPU memory goes before the framing, which needs none.
    destroy(scene);
    if (framed) {
        ok = ok && opagent_bedside_compose(framed, drawn, draw_w, draw_h, out, width, height);
        free(drawn);
    }
    return ok ? JNI_TRUE : JNI_FALSE;
}

// A library built by Blood exports only what Blood exports, so these are registered by hand. If that fails, Scene.open
// throws a LinkageError, which the shell takes as "no scene".
void next_scene_register(uint64_t vm_bits) {
    JavaVM *vm = (JavaVM *)(uintptr_t)vm_bits;
    JNIEnv *env = NULL;
    if ((*vm)->GetEnv(vm, (void **)&env, JNI_VERSION_1_6) != JNI_OK) return;
    jclass shell = (*env)->FindClass(env, "com/folio/launcher/next/Bridge");
    if (shell) {
        panels_to = (*env)->GetStaticMethodID(env, shell, "panels", "([F)V");
        if (panels_to) {
            bridge = (*env)->NewGlobalRef(env, shell);
            machine = vm;
        }
    }
    if ((*env)->ExceptionCheck(env)) (*env)->ExceptionClear(env);
    if (shell) (*env)->DeleteLocalRef(env, shell);
    static const JNINativeMethod methods[] = {
        { "open", "(IF)J", (void *)scene_open },
        { "close", "(J)V", (void *)scene_close },
        { "surface", "(JLandroid/view/Surface;II)V", (void *)scene_surface },
        { "state", "(JFFFZ)V", (void *)scene_state },
        { "touch", "(JFF)V", (void *)scene_touch },
        { "quality", "(JFI)V", (void *)scene_quality },
        { "tick", "(JJ)I", (void *)scene_tick },
        { "shown", "(JZ)V", (void *)scene_shown },
        { "hurry", "(Z)V", (void *)scene_hurry },
        { "size", "(J)J", (void *)scene_size },
    };
    jclass type = (*env)->FindClass(env, "com/folio/launcher/next/Scene");
    if (type) (*env)->RegisterNatives(env, type, methods, sizeof(methods) / sizeof(methods[0]));
    if ((*env)->ExceptionCheck(env)) (*env)->ExceptionClear(env);
    // One by one, since a shell without them must keep all of the above.
    static const JNINativeMethod newer[] = {
        { "kind", "(JI)V", (void *)scene_kind },
        { "panels", "(J[F)V", (void *)scene_panels },
        { "agents", "(JI)V", (void *)scene_agents },
        { "year", "(JI)V", (void *)scene_year },
        { "view", "(JZ)V", (void *)scene_view },
        { "moved", "(J)J", (void *)scene_moved },
        { "counted", "(ZI)V", (void *)scene_counted },
        { "meter", "([J)V", (void *)scene_meter },
        { "cache", "(JLjava/lang/String;)V", (void *)scene_cache },
        { "prepare", "(J)Z", (void *)scene_prepare },
        { "pet", "(J[F)V", (void *)scene_pet },
        { "ambience", "(J[F)V", (void *)scene_ambience },
        { "stir", "(J)V", (void *)scene_stir },
        { "still", "([FIILjava/nio/ByteBuffer;Ljava/lang/String;)Z", (void *)scene_still },
        { "memory", "(J[J)V", (void *)scene_memory },
    };
    for (size_t i = 0; type && i < sizeof(newer) / sizeof(newer[0]); i++) {
        (*env)->RegisterNatives(env, type, &newer[i], 1);
        if ((*env)->ExceptionCheck(env)) (*env)->ExceptionClear(env);
    }
    if (type) (*env)->DeleteLocalRef(env, type);
}
