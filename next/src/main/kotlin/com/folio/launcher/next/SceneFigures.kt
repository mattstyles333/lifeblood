package com.folio.launcher.next

/**
 * What the scene's library says about each kind, asked for straight and not through `blood/app/scene_jni.c`. Throws
 * UnsatisfiedLinkError where there is no such library. Scene thread, with a scene that is open.
 */
object SceneFigures {
    const val KINDS = 7

    init {
        try {
            System.loadLibrary("opagent_scene")
        } catch (_: UnsatisfiedLinkError) {
        }
    }

    /** [which] as in `scene_host_figure` (blood/scene/host/scene.c). */
    @JvmStatic external fun read(scene: Long, kind: Int, which: Int): Long
}
