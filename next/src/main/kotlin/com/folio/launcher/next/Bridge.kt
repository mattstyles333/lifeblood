package com.folio.launcher.next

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

    private const val COUNTING = 1
    private const val ON_ROW = 2

    /** The numbers line is showing. */
    fun counting() = flags() and COUNTING != 0

    /** The last press began on the row. */
    fun pressedRow() = flags() and ON_ROW != 0

    @JvmStatic
    private external fun flags(): Int

    /** 1 if a frame reached the screen since the last call. The library exports this one itself. */
    @JvmStatic
    external fun drawn(): Int
}
