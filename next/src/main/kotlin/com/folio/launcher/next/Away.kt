package com.folio.launcher.next

import android.content.Context
import androidx.core.content.edit
import com.folio.launcher.data.HomeLink
import com.folio.launcher.data.HomeUiState
import com.folio.launcher.data.SessionState
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.serialization.Serializable

/** What `blood/app/away.blood` draws. [id] 0: nothing yet; [on] false rolls away what [id] showed. */
@Serializable
internal data class AwaySlice(
    val id: Long = 0,
    val finished: Int = 0,
    val failed: Int = 0,
    val asks: Int = 0,
    val more: Boolean = false,
    val on: Boolean = false,
)

/**
 * "While you were away": whether this look at Home comes after long enough, what to count, and when it is over. A look
 * is Home with the focus on an unlocked phone. Only the time of the last one is kept, in prefs "away". It reads the board
 * the app already has and asks nothing of anyone. Main thread.
 */
internal class Away(context: Context, private val scope: CoroutineScope, private val state: StateFlow<HomeUiState>) {
    private val prefs = context.applicationContext.getSharedPreferences("away", Context.MODE_PRIVATE)
    private val extras = ExtrasStore(context)
    private val shown = MutableStateFlow(AwaySlice())
    val slice: StateFlow<AwaySlice> get() = shown

    private var looking = false
    private var counting: Job? = null
    private var glance: Job? = null
    private var onScreen = false

    fun look() {
        if (looking) return
        looking = true
        val now = System.currentTimeMillis()
        val since = prefs.getLong(SEEN, 0L)
        prefs.edit { putLong(SEEN, now) }
        val choice = extras.state.value
        if ("away" !in Extras.READY || !choice.away || since == 0L || now - since < choice.awayAfter * MINUTE_MS) return
        counting = scope.launch {
            // A board read for this look, or nothing: an old one could give a wrong number.
            val read = withTimeoutOrNull(READ_MS) {
                state.first { it.homeLink == HomeLink.Live && !it.boardPreRead && it.openCodeReadAtMs >= now - FRESH_MS }
            } ?: return@launch
            val board = read.sessionGroups
            val done = board.finished.filter { (it.finishedMs ?: 0L) > since }
            if (done.isEmpty() && board.waiting.isEmpty()) return@launch
            shown.value = AwaySlice(
                id = now,
                finished = done.size,
                failed = done.count { it.state == SessionState.Failed },
                asks = board.waiting.size,
                more = board.more && done.size == board.finished.size,
                on = true,
            )
        }
    }

    /** Home has left the screen. */
    fun left() {
        if (!looking) return
        looking = false
        prefs.edit { putLong(SEEN, System.currentTimeMillis()) }
        end()
    }

    /** It is on screen: a glance long, then it goes. */
    fun seen() {
        onScreen = true
        time()
    }

    /** Under the shade or a dialog the glance waits, and starts again after. */
    fun focus(has: Boolean) {
        if (!has) {
            glance?.cancel()
            glance = null
        } else if (onScreen) {
            time()
        }
    }

    private fun time() {
        if (glance == null && shown.value.on) {
            glance = scope.launch {
                delay(GLANCE_MS)
                end()
            }
        }
    }

    /** Over, and it doesn't come back: a glance long, or a touch. */
    fun end() {
        counting?.cancel()
        counting = null
        glance?.cancel()
        glance = null
        onScreen = false
        if (shown.value.on) shown.value = shown.value.copy(on = false)
    }

    private companion object {
        const val SEEN = "seen"
        const val MINUTE_MS = 60_000L
        const val READ_MS = 3_000L
        /** A read that landed just before the focus did is this look's. */
        const val FRESH_MS = 5_000L
        const val GLANCE_MS = 8_000L
    }
}
