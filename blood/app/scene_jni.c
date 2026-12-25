// Scene.kt's way into libopagent_scene.so. The scene is its own library, opened here by name: without it the interface
// still loads and `open` answers 0. This file and Scene.kt are all that know the scene's C interface.
#include "../scene/host/scene.h"

#include <android/native_window_jni.h>
#include <dlfcn.h>
#include <jni.h>
#include <pthread.h>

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
    else set_panels = (__typeof__(set_panels))dlsym(library, "opagent_scene_set_panels");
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
static uint32_t kind = SCENE_SIGNAL;
static uint32_t agents;

void next_set_page(float at) {
    pthread_mutex_lock(&lock);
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

void next_set_panels(const float *values, uint64_t count) {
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
    api.destroy(scene_of(handle));
}

static void scene_surface(JNIEnv *env, jclass type, jlong handle, jobject surface, jint width, jint height) {
    (void)type;
    // The scene takes its own reference, so this one is given back at once.
    ANativeWindow *window = surface ? ANativeWindow_fromSurface(env, surface) : NULL;
    api.set_surface(scene_of(handle), window, window ? (uint32_t)width : 0, window ? (uint32_t)height : 0);
    if (window) ANativeWindow_release(window);
}

static void scene_state(JNIEnv *env, jclass type, jlong handle, jfloat day, jfloat x, jfloat y, jboolean calm) {
    (void)env, (void)type;
    // In the scene's own colours: a theme strength of 0 leaves the accent for later.
    pthread_mutex_lock(&lock);
    const OpagentSceneState now = {
        .time_of_day = day, .pointer_x = x, .pointer_y = y, .page = page, .calm = calm,
        .accent = 0xFF8A3B, .theme_strength = 0.0f, .kind = kind, .agents = agents,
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
    if (next < 0 || next > (set_panels ? 2 : (jint)SCENE_SIGNAL)) return;
    pthread_mutex_lock(&lock);
    kind = (uint32_t)next;
    if (showing == scene_of(handle) && told) {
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

static void scene_panels(JNIEnv *env, jclass type, jlong handle, jfloatArray values) {
    (void)type;
    enum { MOST = 8, EACH = 6 };
    jfloat panels[MOST * EACH];
    if (!set_panels || !values) return;
    jsize count = (*env)->GetArrayLength(env, values) / EACH;
    if (count > MOST) count = MOST;
    (*env)->GetFloatArrayRegion(env, values, 0, count * EACH, panels);
    set_panels(scene_of(handle), panels, (uint32_t)count);
}

static void scene_touch(JNIEnv *env, jclass type, jlong handle, jfloat x, jfloat y) {
    (void)env, (void)type;
    api.touch(scene_of(handle), x, y);
}

static void scene_quality(JNIEnv *env, jclass type, jlong handle, jfloat scale, jint fps) {
    (void)env, (void)type;
    api.set_quality(scene_of(handle), scale, (uint32_t)fps);
}

static jint scene_tick(JNIEnv *env, jclass type, jlong handle, jlong ns) {
    (void)env, (void)type;
    return (jint)api.tick(scene_of(handle), (uint64_t)ns);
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
    };
    for (int i = 0; type && i < 3; i++) {
        (*env)->RegisterNatives(env, type, &newer[i], 1);
        if ((*env)->ExceptionCheck(env)) (*env)->ExceptionClear(env);
    }
    if (type) (*env)->DeleteLocalRef(env, type);
}
