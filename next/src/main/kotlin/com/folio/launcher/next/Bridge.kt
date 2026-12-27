package com.folio.launcher.next

import android.os.Handler
import android.os.Looper
import java.nio.ByteBuffer
import java.nio.ByteOrder

/** What the shell and the interface say to each other. Mirrors `blood/app/bridge.blood`: change both together. */
object Bridge {
    /** The time and the line under it, as UTF-8 "time\nline". */
    const val CLOCK = 1

    fun clock(time: String, line: String): ByteArray = "$time\n$line".toByteArray()

    /** A finger was held still: where, as two little-endian ints in sixteenths of a point. */
    const val HOLD = 2

    fun hold(x: Float, y: Float, density: Float): ByteArray = ByteBuffer.allocate(8).order(ByteOrder.LITTLE_ENDIAN)
        .putInt((x / density * 16).toInt()).putInt((y / density * 16).toInt()).array()

    /** The scene's numbers as one line of UTF-8. */
    const val NUMBERS = 3

    // The slices, each a whole UTF-8 JSON object, sent only when it changed. Slices.kt has their fields.
    const val HOME = 10
    const val APPS = 11
    const val DOCK = 12
    const val PAGES = 13
    const val SESSIONS = 14
    const val PEEK = 15
    const val SEARCH = 16

    // 17 to 23 are built in pages/.
    const val ASK = 17
    const val NOTES = 18
    const val FEED = 19
    const val DAY = 20
    const val HEALTH = 21
    const val GYM = 22
    const val SETTINGS = 23
    const val LOOK = 24
    /** When each package was opened, for Search's ranking; apart from the app list so an open never resends it. */
    const val OPENS = 25
    /** The app sheet's order. */
    const val GRID = 26

    /** Whether to offer to become the home app. */
    const val ONBOARDING = 27

    /** Whether there is a pet, and what he says of himself. */
    const val PET = 28
    const val IMPORT = 29

    /** Every app icon in one binary batch, as Icons.kt writes it. An id it doesn't list is gone. */
    const val ICONS = 30

    /** Pictures of the looks, in the form of [ICONS]. */
    const val STILLS = 31

    /** The drawer's plates, a batch of tiles. */
    const val PLATES = 32

    /** Go to a page; with "reset", close everything first. */
    const val ROUTE = 40

    /** A sample of this press left the touch slop: a hold to approve no longer counts. Empty. */
    const val SLIP = 42

    /** The answer to the command "shortcuts". */
    const val SHORTCUTS = 41

    /** Opagent went out of sight. Empty. */
    const val STOPPED = 43

    /** The phone's lean while the ball is out: one byte, 100 is level (Tilt.kt). */
    const val TILT = 46

    /** "While you were away" (Away.kt). */
    const val AWAY = 45

    private val main = Handler(Looper.getMainLooper())

    /** What the home on screen hears from Blood's thread. Main thread only. */
    interface Home {
        /** [command]'s JSON. */
        fun command(json: ByteArray)

        /** [panels]' numbers. */
        fun panels(values: FloatArray)
    }

    /** The home on screen. Main thread only. */
    internal var home: Home? = null

    /** Blood calls this from its own thread: one JSON object, `{"do": …}`, for one press. Commands.kt has them all. */
    @JvmStatic
    fun command(json: ByteArray) {
        main.post { home?.command(json) }
    }

    /**
     * Blood calls this from its own thread when its panels move: x, y, width, height, corner and strength for each, as
     * `OpagentPanel` in `scene.h` has them. For the scene to soften what lies under them.
     */
    @JvmStatic
    fun panels(values: FloatArray) {
        main.post { home?.panels(values) }
    }

    /** The numbers line is showing. */
    fun counting() = flags() != 0

    /**
     * Whether a point, in pixels, is on the row as last drawn. The main thread can ask while the finger comes down, before
     * the interface's own thread has heard of it.
     */
    fun onRow(x: Float, y: Float, density: Float): Boolean {
        val bounds = row()
        val left = (bounds ushr 48).toInt()
        val top = (bounds ushr 32).toInt() and 0xFFFF
        val width = (bounds ushr 16).toInt() and 0xFFFF
        val height = bounds.toInt() and 0xFFFF
        val atX = x / density * 16
        val atY = y / density * 16
        return atX >= left && atX < left + width && atY >= top && atY < top + height
    }

    @JvmStatic
    private external fun flags(): Int

    @JvmStatic
    private external fun row(): Long

    /** 1 if a frame reached the screen since the last call. The library exports this one itself. */
    @JvmStatic
    external fun drawn(): Int
}
