package com.folio.launcher.next

import android.os.Process
import android.os.SystemClock
import com.folio.launcher.telemetry.Telemetry

/**
 * How long a cold start took to each of its steps, in milliseconds since the process started: the app object made, the
 * library loaded, the first frame of Blood's interface and the first of the scene. One event for a process, numbers only,
 * and none when the process was already up for something else before the home was asked for.
 */
internal object StartParts {
    @Volatile private var app = 0L
    @Volatile private var library = 0L
    @Volatile private var activity = 0L
    @Volatile private var frame = 0L
    @Volatile private var scene = 0L
    private var sent = false

    /** A home made this long after the app object was made for some other reason: an alarm, a push. */
    private const val COLD_MS = 1_000L

    private fun now() = SystemClock.uptimeMillis() - Process.getStartUptimeMillis()

    /** A frame has been seen, so nobody needs to look for one more often than usual. */
    val framed: Boolean get() = frame != 0L

    fun appMade() {
        if (app == 0L) app = now()
    }

    fun libraryLoaded() {
        if (library == 0L) library = now()
    }

    fun homeAsked() {
        if (activity == 0L) activity = now()
    }

    fun firstFrame() {
        if (frame == 0L) frame = now()
    }

    fun firstScene() {
        if (scene == 0L) scene = now()
        send()
    }

    /** Once both pictures are up, or as the home leaves the screen with what it has. */
    @Synchronized
    fun send(leaving: Boolean = false) {
        if (sent || activity == 0L || frame == 0L || (scene == 0L && !leaving)) return
        sent = true
        if (activity - app > COLD_MS) return
        val parts = linkedMapOf<String, Any>("app_ms" to app, "lib_ms" to library, "activity_ms" to activity, "frame_ms" to frame)
        if (scene != 0L) parts["scene_ms"] = scene
        Telemetry.event("home.parts", parts)
    }
}
