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
