// Scene.kt's way into libopagent_scene.so. The scene is its own library, opened here by name: without it the interface
// still loads and `open` answers 0. This file and Scene.kt are all that know the scene's C interface.
#include "../scene/host/scene.h"

#include <android/native_window_jni.h>
#include <dlfcn.h>
#include <jni.h>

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

// The scene thread is the only caller of everything below, so `api` needs no lock.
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
    return whole;
}

static OpagentScene *scene_of(jlong handle) { return (OpagentScene *)(uintptr_t)handle; }

static jlong scene_open(JNIEnv *env, jclass type, jint seed, jfloat start) {
    (void)env, (void)type;
    return load_scene() ? (jlong)(uintptr_t)api.create((uint32_t)seed, start) : 0;
}

static void scene_close(JNIEnv *env, jclass type, jlong handle) {
    (void)env, (void)type;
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
    // Signal in its own colours: a theme strength of 0 leaves the accent for later.
    const OpagentSceneState state = {
        .time_of_day = day, .pointer_x = x, .pointer_y = y, .page = 0.0f, .calm = calm,
        .accent = 0xFF8A3B, .theme_strength = 0.0f, .kind = SCENE_SIGNAL, .agents = 0,
    };
    api.set_state(scene_of(handle), &state);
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
    if (type) (*env)->DeleteLocalRef(env, type);
}
