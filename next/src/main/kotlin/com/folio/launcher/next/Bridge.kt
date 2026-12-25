package com.folio.launcher.next

/** What the shell and the interface say to each other. Mirrors `blood/app/bridge.blood`: change both together. */
object Bridge {
    /** The time and the line under it, as UTF-8 "time\nline". */
    const val CLOCK = 1

    fun clock(time: String, line: String): ByteArray = "$time\n$line".toByteArray()

    /** 1 once Blood has drawn a frame since its view opened. Blood exports this one itself. */
    @JvmStatic
    external fun drawn(): Int
}
