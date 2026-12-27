package com.folio.launcher.face

import android.os.Handler
import android.os.HandlerThread
import android.os.Looper
import android.os.SystemClock
import android.view.SurfaceView
import com.folio.launcher.next.Bridge
import com.folio.launcher.next.StartParts

private const val LOOK_MS = 200L

/** As [LOOK_MS], while the process waits for its first frame. */
private const val FIRST_LOOK_MS = 16L

/** From the first frame to the first look at it: the entry animation is over. Then this long to the second. */
private const val SETTLE_MS = 3_000L
private const val AGAIN_MS = 1_000L

/** Copies that may fail before an opening is left unjudged. */
private const val FAILED_LOOKS = 3

/** One for the process, however often the home is rebuilt. */
private val watching by lazy { Handler(HandlerThread("face-watch").apply { start() }.looper) }

/**
 * The Blood home's silent failures. Two are judged off the main thread so a stuck one is still seen: nothing drawn after an
 * opening, or no frame after Home. It reports the first frame presented since [arm] to the ledger, once; without one by
 * the deadline it is [FaceLedger.silentFailure]. While [away] the screen can't be expected to draw, so the time starts
 * over.
 *
 * The third is a frame that reached the screen with nothing in it, which counts as drawn above. Once per [opening], while
 * [front] and not [away], [surface] is looked at twice ([lookBlank]); blank both times is the same silent failure. A copy that fails says nothing
 * either way and is tried again, [FAILED_LOOKS] in all.
 * Everything here is main thread only.
 */
internal class FaceWatch(
    private val ledger: () -> FaceLedger?,
    private val away: () -> Boolean,
    private val front: () -> Boolean,
    private val surface: () -> SurfaceView?,
) {
    private val main = Handler(Looper.getMainLooper())

    /** This opening's frame has had its verdict. */
    private var judged = false

    /** Raised by every [look]: only the newest one goes on. */
    private var looks = 0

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
                    frame() -> {
                        StartParts.firstFrame()
                        face.drew(host)
                        main.post { if (turn == mine) look(host) }
                        return
                    }
                    SystemClock.elapsedRealtime() < deadline -> Unit
                    runCatching(away).getOrDefault(false) -> deadline = SystemClock.elapsedRealtime() + limitMs
                    // Once more: the main thread may have left while this looked.
                    else -> return if (turn == mine) face.silentFailure(host) else Unit
                }
                watching.postDelayed(this, if (StartParts.early) FIRST_LOOK_MS else LOOK_MS)
            }
        })
    }

    fun cancel() {
        turn++
    }

    /** Blood is opening again: what it draws now has not been judged. */
    fun opening() {
        judged = false
    }

    /** A frame is on screen: judge it once it has settled, unless this opening's has been. [cancel] and [arm] stop it. */
    fun look(host: Any) {
        if (!judged) lookLater(host, turn, ++looks, SETTLE_MS, blankOnce = false, failed = 0)
    }

    private fun lookLater(host: Any, mine: Int, chain: Int, afterMs: Long, blankOnce: Boolean, failed: Int) {
        fun current() = turn == mine && looks == chain && !judged
        fun seen() = front() && !away()
        main.postDelayed({
            if (!current()) return@postDelayed
            // Out of sight: start over, two looks in front of the owner or none.
            if (!seen()) return@postDelayed lookLater(host, mine, chain, AGAIN_MS, blankOnce = false, failed)
            val view = surface() ?: return@postDelayed
            lookBlank(view) { blank ->
                main.post {
                    if (!current()) return@post
                    when {
                        !seen() -> lookLater(host, mine, chain, AGAIN_MS, blankOnce = false, failed)
                        blank == null ->
                            if (failed + 1 < FAILED_LOOKS) {
                                lookLater(host, mine, chain, AGAIN_MS, blankOnce, failed + 1)
                            } else {
                                judged = true
                            }
                        !blank -> judged = true
                        !blankOnce -> lookLater(host, mine, chain, AGAIN_MS, blankOnce = true, failed)
                        else -> {
                            judged = true
                            ledger()?.silentFailure(host)
                        }
                    }
                }
            }
        }, afterMs)
    }

    /** Whether a frame reached the screen since the last time of asking. False while the library isn't there. */
    private fun frame(): Boolean = try {
        Bridge.drawn() != 0
    } catch (_: Throwable) {
        false
    }
}
