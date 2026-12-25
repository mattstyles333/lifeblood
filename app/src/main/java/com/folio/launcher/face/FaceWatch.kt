package com.folio.launcher.face

import android.os.Handler
import android.os.HandlerThread
import android.os.SystemClock
import com.folio.launcher.next.Bridge

private const val LOOK_MS = 200L

/** One for the process, however often the home is rebuilt. */
private val watching by lazy { Handler(HandlerThread("face-watch").apply { start() }.looper) }

/**
 * The Blood home's two silent failures, judged off the main thread so a stuck one is still seen: nothing drawn after an
 * opening, or no frame after Home. It reports the first frame presented since [arm] to the ledger, once; without one by
 * the deadline it is [FaceLedger.silentFailure]. While [away] the screen can't be expected to draw, so the time starts
 * over. [arm] and [cancel] are main thread only.
 */
internal class FaceWatch(private val ledger: () -> FaceLedger?, private val away: () -> Boolean) {
    /** Raised by every [arm] and [cancel]: a look from before either does nothing. */
    @Volatile
    private var turn = 0

    fun arm(host: Any, limitMs: Long) {
        val mine = ++turn
        // A frame from before doesn't count.
        frame()
        var deadline = SystemClock.elapsedRealtime() + limitMs
        watching.post(object : Runnable {
            override fun run() {
                if (turn != mine) return
                val face = ledger() ?: return
                when {
                    frame() -> return face.drew(host)
                    SystemClock.elapsedRealtime() < deadline -> Unit
                    runCatching(away).getOrDefault(false) -> deadline = SystemClock.elapsedRealtime() + limitMs
                    // Once more: the main thread may have left while this looked.
                    else -> return if (turn == mine) face.silentFailure(host) else Unit
                }
                watching.postDelayed(this, LOOK_MS)
            }
        })
    }

    fun cancel() {
        turn++
    }

    /** Whether a frame reached the screen since the last time of asking. False while the library isn't there. */
    private fun frame(): Boolean = try {
        Bridge.drawn() != 0
    } catch (_: Throwable) {
        false
    }
}
