package com.folio.launcher.next

import android.view.Surface

/**
 * The 3D scene's library, `blood/scene`, through `blood/app/scene_jni.c`. Those two files are the only ones that know its
 * interface (`blood/scene/host/scene.h`). Call everything from the one scene thread, and nothing after [close].
 */
object Scene {
    /** What [tick] answers. On [REST], stop asking for vsyncs until something changes. */
    const val REST = 1
    const val WAIT = 2
    const val DREW = 3
    const val LOST = 4

    /** 0 when the library is missing or out of memory. */
    @JvmStatic external fun open(seed: Int, start: Float): Long

    @JvmStatic external fun close(scene: Long)

    /** With null, the old window is out of use when this returns. */
    @JvmStatic external fun surface(scene: Long, surface: Surface?, width: Int, height: Int)

    /** [day] is 0 at midnight and 0.5 at noon; [x] and [y] are the finger, -1..1, right and up. */
    @JvmStatic external fun state(scene: Long, day: Float, x: Float, y: Float, calm: Boolean)

    /** One ring out from [x], [y]: 0..1 of the window from the top left. */
    @JvmStatic external fun touch(scene: Long, x: Float, y: Float)

    @JvmStatic external fun quality(scene: Long, scale: Float, fps: Int)

    @JvmStatic external fun tick(scene: Long, ns: Long): Int

    @JvmStatic external fun shown(scene: Long, shown: Boolean)

    /** The last picture's width in the high half and height in the low half. */
    @JvmStatic external fun size(scene: Long): Long
}
