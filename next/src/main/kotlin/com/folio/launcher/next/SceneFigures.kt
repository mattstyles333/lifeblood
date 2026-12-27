package com.folio.launcher.next

/**
 * What the scene's library says about each kind, asked for straight and not through `blood/app/scene_jni.c`. Throws
 * UnsatisfiedLinkError where there is no such library. Scene thread, with a scene that is open.
 */
object SceneFigures {
    /** One past the highest kind in the theme table: kinds are their own numbers, not places in the list. */
    val KINDS = Theme.entries.maxOf { it.scene } + 1

    init {
        try {
            System.loadLibrary("opagent_scene")
        } catch (_: UnsatisfiedLinkError) {
        }
    }

    /** [which] as in `scene_host_figure` (blood/scene/host/scene.c). */
    @JvmStatic external fun read(scene: Long, kind: Int, which: Int): Long
}
