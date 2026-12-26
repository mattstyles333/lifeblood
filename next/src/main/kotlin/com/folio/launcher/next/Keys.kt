package com.folio.launcher.next

import android.content.res.Configuration
import android.os.SystemClock
import android.view.View
import android.view.WindowInsets
import com.folio.launcher.telemetry.Telemetry

/**
 * The safety net under Blood's editor, which asks Android for the keyboard only once. When the cursor is put in a field by
 * opening it, and the keyboard is still not there [WAIT_MS] later, it is asked for once more: never a second time for one
 * opening, never once it has been seen and closed, and never beside a hardware keyboard. An opening made while the window
 * had no focus is looked at when the focus comes. A field left with its keyboard up gets it back the same one time.
 *
 * `search.keys` says how each opening went (shown, second_ask, none, gone): names and milliseconds, nothing typed.
 */
internal class Keys(private val view: View) {
    private var field = ""
    private var openedAt = 0L
    private var seen = false
    private var asked = false
    private var told = true
    private var upAtLoss = false

    private val look = Runnable { look() }
    private val giveUp = Runnable { tell("none") }

    fun opened(name: String) {
        stop()
        field = name
        openedAt = SystemClock.uptimeMillis()
        seen = false
        asked = false
        told = false
        upAtLoss = false
        if (view.rootWindowInsets?.let(::up) == true) came() else view.postDelayed(look, WAIT_MS)
    }

    fun insets(insets: WindowInsets) {
        if (field.isNotEmpty() && up(insets)) came()
    }

    fun windowFocus(focused: Boolean) {
        if (field.isEmpty()) return
        if (!focused) {
            upAtLoss = view.rootWindowInsets?.let(::up) == true
            view.removeCallbacks(look)
        } else if (view.rootWindowInsets?.let(::up) == true) {
            // Still there: closed from here on, it is the owner who closed it.
            upAtLoss = false
            came()
        } else if (!asked && (!seen || upAtLoss)) {
            view.removeCallbacks(look)
            view.postDelayed(look, WAIT_MS)
        }
    }

    private fun up(insets: WindowInsets) = insets.isVisible(WindowInsets.Type.ime())

    private fun came() {
        seen = true
        view.removeCallbacks(look)
        tell(if (asked) "second_ask" else "shown")
    }

    private fun look() {
        // Looked at again when the focus comes.
        if (asked || !view.hasWindowFocus()) return
        if (view.rootWindowInsets?.let(::up) == true) return came()
        val editor = view.rootView.findFocus()?.takeIf { it.onCheckIsTextEditor() }
        val keys = view.resources.configuration
        val hard = keys.keyboard != Configuration.KEYBOARD_NOKEYS &&
            keys.hardKeyboardHidden == Configuration.HARDKEYBOARDHIDDEN_NO
        if (editor == null || hard) {
            // "gone": the field was closed first, which is no fault of the keyboard's.
            tell(if (editor == null) "gone" else "none")
            field = ""
            return
        }
        asked = true
        editor.windowInsetsController?.show(WindowInsets.Type.ime())
        view.postDelayed(giveUp, GIVE_UP_MS)
    }

    private fun tell(result: String) {
        view.removeCallbacks(giveUp)
        if (told) return
        told = true
        Telemetry.event(
            "search.keys",
            mapOf("result" to result, "field" to field, "ms" to SystemClock.uptimeMillis() - openedAt),
        )
    }

    private fun stop() {
        view.removeCallbacks(look)
        view.removeCallbacks(giveUp)
    }

    private companion object {
        const val WAIT_MS = 250L
        const val GIVE_UP_MS = 750L
    }
}
