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

    /**
     * Which scene: 0 land, 1 signal, 2 glass. Throws UnsatisfiedLinkError until scene_jni.c registers it, and [panels] too.
     * Not a part of [state], whose signature is registered together with all the others: one that differs loses the scene.
     */
    @JvmStatic external fun kind(scene: Long, kind: Int)

    /** Six numbers for each panel, in the order of `OpagentPanel`. */
    @JvmStatic external fun panels(scene: Long, values: FloatArray)

    /** How many agents work now, 0 to 8. Registered on its own, as [kind] is. */
    @JvmStatic external fun agents(scene: Long, count: Int)

    /** The time of year, as [Season.word] packs it. */
    @JvmStatic external fun year(scene: Long, word: Int)

    /** Voyage from the pilot's seat. The scene draws it from its next frame. */
    @JvmStatic external fun view(scene: Long, seat: Boolean)

    /** `OpagentAmbience`, field for field. */
    @JvmStatic external fun ambience(scene: Long, values: FloatArray)

    /** One ring out from [x], [y]: 0..1 of the window from the top left. */
    @JvmStatic external fun touch(scene: Long, x: Float, y: Float)

    @JvmStatic external fun quality(scene: Long, scale: Float, fps: Int)

    @JvmStatic external fun tick(scene: Long, ns: Long): Int

    @JvmStatic external fun shown(scene: Long, shown: Boolean)

    /** True before waiting for the scene's thread to drop a surface, false once it has: a long build stops early. */
    @JvmStatic external fun hurry(on: Boolean)

    // The rest came later and is registered one by one, as [kind] is.

    /** When something last moved on screen, on the clock of [System.nanoTime]; 0 for never. [now] is that clock now. */
    @JvmStatic external fun moved(now: Long): Long

    /** One picture for the meter: whether it was late, and the time since the one before. */
    @JvmStatic external fun counted(late: Boolean, us: Int)

    /** Six numbers, for the theme on screen: frames, late ones and the worst in µs, for the interface and then the scene. Room for nine adds interface counts. */
    @JvmStatic external fun meter(out: LongArray)

    /** Three numbers in bytes: GPU memory asked for, then of the lazily allocated part the committed and the asked for. */
    @JvmStatic external fun memory(scene: Long, out: LongArray)

    /** The file the GPU's pipelines are kept in. Before the first [surface]. */
    @JvmStatic external fun cache(scene: Long, path: String)

    /** Builds one thing likely to be needed next. True if there is more. */
    @JvmStatic external fun prepare(scene: Long): Boolean

    /**
     * Bloody: the fields of `OpagentPet` in its order, or null for none. Registered on its own, as [kind] is.
     */
    @JvmStatic external fun pet(scene: Long, values: FloatArray?)

    /** A finger is dragging somewhere the scene is told nothing else of. Registered on its own, as [kind] is. */
    @JvmStatic external fun stir(scene: Long)

    /**
     * The screen saver's still, drawn by a scene of its own into [pixels] (direct, width * height RGBA). Takes a moment:
     * not on the main thread. False when it could not be drawn. Registered on its own, as [kind] is.
     * [cache] is the file the stills' pipelines are kept in, never Home's (see [cache]).
     */
    @JvmStatic external fun still(
        values: FloatArray,
        width: Int,
        height: Int,
        pixels: java.nio.ByteBuffer,
        cache: String,
    ): Boolean

    /** The last picture's width in the high half and height in the low half. */
    @JvmStatic external fun size(scene: Long): Long
}
