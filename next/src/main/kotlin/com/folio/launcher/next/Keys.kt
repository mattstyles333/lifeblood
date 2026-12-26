package com.folio.launcher.next

import android.app.KeyguardManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.res.Configuration
import android.os.PowerManager
import android.os.SystemClock
import android.view.View
import android.view.WindowInsets
import android.view.WindowInsetsAnimation
import android.view.inputmethod.InputMethodManager
import com.folio.launcher.telemetry.Telemetry

/**
 * The safety net under Blood's editor, which asks Android for the keyboard only once. A field's keyboard is wanted while
 * the field has the cursor, the window has the focus and the owner has not sent it away. A round asks as soon as the
 * editor can be asked for and looks again at [LOOKS] until the keyboard is up; then nothing more happens.
 *
 * - [opened] (the field was opened, or clicked again by TalkBack) starts a round.
 * - A keyboard that came up and then left while the window kept the focus was sent away by the owner (Back, a swipe):
 *   nothing asks again until [opened], or until Android brings it up itself after a tap on the field.
 * - A keyboard that leaves as the screen goes off, or as another window takes over within [LEFT_MS], was taken, not
 *   sent away. With the focus kept, nothing runs until Android says the screen is on or the phone unlocked.
 * - The focus coming back starts a round if the keyboard was up when it went, or never came.
 * - The cursor leaving the field (Search closed) ends everything.
 *
 * `search.keys` says how each round went (shown, second_ask: asked again after [SETTLE_MS], none, gone): names, flags,
 * counts and milliseconds, nothing typed.
 */
internal class Keys(private val view: View) {
    private val input = view.context.getSystemService(InputMethodManager::class.java)
    private val power = view.context.getSystemService(PowerManager::class.java)
    private val keyguard = view.context.getSystemService(KeyguardManager::class.java)

    private var field = ""
    private var startedAt = 0L
    private var next = 0
    private var asks = 0
    private var late = false
    private var answered = false
    private var told = true

    private var visible = false
    /** It came up for this field: from here on, its leaving is the owner's doing. */
    private var rose = false
    private var away = false
    private var upAtLoss = false
    /** It left with the screen off or locked. */
    private var taken = false
    private var moving = false

    private val look = Runnable { look() }

    private var leaving = false

    // Waits a moment: a screen going off or another window can take the keyboard before it takes the focus.
    private val left = Runnable {
        // Without the focus it was taken, and [windowFocus] has it.
        if (!view.hasWindowFocus() || visibleNow()) return@Runnable
        if (!power.isInteractive || keyguard.isKeyguardLocked) {
            // The focus may go long after, or never: the phone's own word says when it is in use again.
            taken = true
            await()
            return@Runnable
        }
        away = true
        view.removeCallbacks(look)
        tell("shown")
    }

    /** Listening only between a keyboard taken in the dark and the phone being in use again. */
    private var waiting = false
    private val woke = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            // Screen on may still be the lock screen: then the unlock is waited for.
            if (intent.action != Intent.ACTION_USER_PRESENT && keyguard.isKeyguardLocked) return
            stopWaiting()
            if (!taken) return
            taken = false
            leaving = false
            rose = false
            if (view.hasWindowFocus()) start()
        }
    }

    private fun await() {
        if (waiting) return
        waiting = true
        val filter = IntentFilter(Intent.ACTION_SCREEN_ON)
        filter.addAction(Intent.ACTION_USER_PRESENT)
        view.context.registerReceiver(woke, filter)
    }

    private fun stopWaiting() {
        if (!waiting) return
        waiting = false
        view.context.unregisterReceiver(woke)
    }

    /** Set on a parent of the interface's view, which keeps its own. */
    val animation = object : WindowInsetsAnimation.Callback(DISPATCH_MODE_CONTINUE_ON_SUBTREE) {
        override fun onPrepare(animation: WindowInsetsAnimation) {
            if (animation.typeMask and WindowInsets.Type.ime() != 0) moving = true
        }

        override fun onProgress(insets: WindowInsets, running: MutableList<WindowInsetsAnimation>) = insets

        override fun onEnd(animation: WindowInsetsAnimation) {
            if (animation.typeMask and WindowInsets.Type.ime() == 0) return
            moving = false
            if (field.isNotEmpty() && !away && view.hasWindowFocus() && visibleNow()) came()
        }
    }

    init {
        view.addOnAttachStateChangeListener(object : View.OnAttachStateChangeListener {
            override fun onViewAttachedToWindow(v: View) = Unit

            override fun onViewDetachedFromWindow(v: View) = stopWaiting()
        })
        // The observer of an unattached view is merged into the window's when it attaches.
        view.viewTreeObserver.addOnGlobalFocusChangeListener { old, new ->
            if (old?.onCheckIsTextEditor() == true && new?.onCheckIsTextEditor() != true) close()
        }
    }

    fun opened(name: String) {
        field = name
        away = false
        rose = false
        upAtLoss = false
        leaving = false
        taken = false
        visible = visibleNow()
        view.removeCallbacks(left)
        stopWaiting()
        start()
    }

    fun insets(insets: WindowInsets) {
        val now = insets.isVisible(WindowInsets.Type.ime())
        val was = visible
        visible = now
        if (field.isEmpty() || !view.hasWindowFocus() || now == was) return
        if (now) {
            // Also after it was sent away: Android brought it back, for a tap on the field.
            rose = true
            away = false
            leaving = false
            taken = false
            view.removeCallbacks(left)
            stopWaiting()
        } else if (rose) {
            leaving = true
            view.postDelayed(left, LEFT_MS)
        }
    }

    fun windowFocus(focused: Boolean) {
        if (field.isEmpty()) return
        if (!focused) {
            upAtLoss = !away && (leaving || taken || visibleNow())
            leaving = false
            taken = false
            view.removeCallbacks(left)
            view.removeCallbacks(look)
            stopWaiting()
            return
        }
        visible = visibleNow()
        if (away || (rose && !upAtLoss)) return
        // It may still be counted as up and be on its way out: the round finds out.
        rose = false
        upAtLoss = false
        start()
    }

    private fun close() {
        if (field.isEmpty()) return
        view.removeCallbacks(look)
        view.removeCallbacks(left)
        stopWaiting()
        if (!told) tell("gone")
        field = ""
    }

    private fun start() {
        view.removeCallbacks(look)
        startedAt = SystemClock.uptimeMillis()
        next = 0
        asks = 0
        late = false
        answered = false
        told = false
        view.post(look)
    }

    private fun visibleNow() = view.rootWindowInsets?.isVisible(WindowInsets.Type.ime()) == true

    private fun editor() = view.rootView.findFocus()?.takeIf { it.onCheckIsTextEditor() }

    private fun came() {
        rose = true
        view.removeCallbacks(look)
        tell(if (late) "second_ask" else "shown")
    }

    private fun look() {
        // Looked at again when the focus comes.
        if (field.isEmpty() || away || !view.hasWindowFocus()) return
        val age = SystemClock.uptimeMillis() - startedAt
        val last = next == LOOKS.lastIndex
        val up = visibleNow()
        // Too early to believe: a keyboard that is just leaving still counts as visible.
        if (up && age >= SETTLE_MS && (!moving || last)) return came()
        val editor = editor()
        val config = view.resources.configuration
        val hard = config.keyboard != Configuration.KEYBOARD_NOKEYS &&
            config.hardKeyboardHidden == Configuration.HARDKEYBOARDHIDDEN_NO
        if (!up && !leaving && !hard && editor != null && editor.isAttachedToWindow) {
            if (!input.isActive(editor)) input.restartInput(editor)
            asks++
            if (age >= SETTLE_MS) late = true
            if (input.showSoftInput(editor, 0)) answered = true
            editor.windowInsetsController?.show(WindowInsets.Type.ime())
        }
        if (!last) {
            next++
            view.postDelayed(look, (startedAt + LOOKS[next] - SystemClock.uptimeMillis()).coerceAtLeast(0L))
        } else if (editor == null) {
            // "gone": there is no field to type in, which is no fault of the keyboard's.
            tell("gone")
            field = ""
        } else {
            tell("none")
        }
    }

    private fun tell(result: String) {
        if (told) return
        told = true
        Telemetry.event(
            "search.keys",
            mapOf(
                "result" to result,
                "field" to field,
                "focus" to view.hasWindowFocus(),
                "served" to (editor()?.let(input::isActive) == true),
                "answered" to answered,
                "asks" to asks,
                "ms" to SystemClock.uptimeMillis() - startedAt,
            ),
        )
    }

    private companion object {
        /** When a round looks, in ms after its start. */
        val LOOKS = longArrayOf(0, 50, 120, 250, 450, 700, 1000, 1500)
        const val SETTLE_MS = 250L
        const val LEFT_MS = 500L
    }
}
