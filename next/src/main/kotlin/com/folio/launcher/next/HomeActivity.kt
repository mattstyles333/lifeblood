package com.folio.launcher.next

import android.animation.ValueAnimator
import android.app.Activity
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.provider.Settings
import android.text.format.DateFormat
import android.util.Log
import android.view.GestureDetector
import android.view.Gravity
import android.view.MotionEvent
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import com.folio.launcher.R
import java.time.LocalTime
import java.util.Date
import java.util.Locale
import org.bloodlang.ui.BloodView

/** Shows the home that Blood draws over the 3D scene, and gives both the time. If Blood can't run, a plain page with a way out. */
class HomeActivity : Activity() {
    private val main = Handler(Looper.getMainLooper())
    private lateinit var ledger: StartLedger
    private var home: BloodView? = null
    private var scene: SceneView? = null
    private lateinit var holds: GestureDetector

    private val changes = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            when (intent.action) {
                Intent.ACTION_SCREEN_OFF -> scene?.onScreen = false
                Intent.ACTION_SCREEN_ON -> scene?.onScreen = true
                PowerManager.ACTION_POWER_SAVE_MODE_CHANGED -> tellScene()
                else -> {
                    sendClock()
                    tellScene()
                }
            }
        }
    }

    // Once a second, and only while the numbers line shows.
    private val count = object : Runnable {
        override fun run() {
            if (home == null || !Bridge.counting()) return
            sendNumbers()
            main.postDelayed(this, SECOND_MS)
        }
    }

    // A renderer that fails without crashing leaves an empty screen, so ask whether anything was drawn.
    private val checkDrawn = Runnable { if (home != null && Bridge.drawn() == 0) showPlain("nothing drawn") }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // BloodView keeps clear of the bars itself.
        window.setDecorFitsSystemWindows(false)
        ledger = StartLedger(this)
        when (ledger.next()) {
            StartLedger.Start.FULL -> showHome(withScene = true)
            StartLedger.Start.NO_SCENE -> showHome(withScene = false)
            StartLedger.Start.PLAIN -> showPlain("died again")
        }
    }

    private fun showHome(withScene: Boolean) {
        ledger.open()
        try {
            System.loadLibrary("next")
        } catch (e: LinkageError) {
            showPlain(e.javaClass.simpleName)
            return
        }
        val view = BloodView(this, BloodView.Blending.SRGB, BloodView.SurfaceMode.TRANSLUCENT)
        view.id = R.id.blood
        view.setDarkStatusBarIcons(false)
        home = view
        // Even without the scene its surface stays, plain: the interface's hole in the window needs something behind it.
        val ground = SceneView(this, allowed = withScene)
        scene = ground
        holds = GestureDetector(this, object : GestureDetector.SimpleOnGestureListener() {
            override fun onLongPress(e: MotionEvent) = heldAt(e.x, e.y)
        })
        setContentView(FrameLayout(this).apply {
            addView(ground)
            addView(view)
        })
    }

    private fun showPlain(why: String) {
        Log.w("OpagentNext", "plain home: $why")
        main.removeCallbacks(checkDrawn)
        main.removeCallbacks(count)
        home = null
        scene = null
        ledger.close()
        val page = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
        }
        page.addView(TextView(this).apply {
            setText(R.string.plain_reason)
            textSize = 17f
            gravity = Gravity.CENTER
        })
        page.addView(Button(this).apply {
            setText(R.string.plain_choose_home)
            setOnClickListener { startActivity(Intent(Settings.ACTION_HOME_SETTINGS)) }
        })
        page.addView(Button(this).apply {
            setText(R.string.plain_retry)
            setOnClickListener {
                ledger.forget()
                recreate()
            }
        })
        setContentView(page)
    }

    override fun onStart() {
        super.onStart()
        if (home == null) return
        ledger.open()
        val filter = IntentFilter().apply {
            addAction(Intent.ACTION_TIME_TICK)
            addAction(Intent.ACTION_TIME_CHANGED)
            addAction(Intent.ACTION_TIMEZONE_CHANGED)
            addAction(Intent.ACTION_LOCALE_CHANGED)
            addAction(Intent.ACTION_SCREEN_OFF)
            addAction(Intent.ACTION_SCREEN_ON)
            addAction(PowerManager.ACTION_POWER_SAVE_MODE_CHANGED)
        }
        registerReceiver(changes, filter)
        tellScene()
        scene?.onScreen = getSystemService(PowerManager::class.java).isInteractive
        main.post(count)
    }

    override fun onResume() {
        super.onResume()
        // View.post waits until the view is attached: before that it takes no events.
        // The clock always draws a frame, so clearing the flag here checks this return to the screen.
        if (home != null) Bridge.drawn()
        home?.post(::sendClock)
        main.postDelayed(checkDrawn, DRAW_LIMIT_MS)
    }

    /** There is nowhere to go back to from home. */
    @Deprecated("Used because the manifest does not opt in to predictive back")
    override fun onBackPressed() = Unit

    override fun onPause() {
        main.removeCallbacks(checkDrawn)
        super.onPause()
    }

    override fun onStop() {
        super.onStop()
        scene?.onScreen = false
        main.removeCallbacks(count)
        ledger.close()
        runCatching { unregisterReceiver(changes) }
    }

    /** "Remove animations" can change in quick settings, over this window, and nothing is broadcast. */
    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus) tellScene()
    }

    override fun dispatchTouchEvent(event: MotionEvent): Boolean {
        if (home != null) {
            scene?.watch(event)
            holds.onTouchEvent(event)
        }
        return super.dispatchTouchEvent(event)
    }

    /** Blood knows where the clock is, so it decides whether this turns the numbers line on or off. */
    private fun heldAt(x: Float, y: Float) {
        sendNumbers()
        home?.postEvent(Bridge.HOLD, Bridge.hold(x, y, resources.displayMetrics.density))
        main.removeCallbacks(count)
        main.postDelayed(count, SECOND_MS)
    }

    private fun sendNumbers() {
        val view = home ?: return
        scene?.numbers { view.postEvent(Bridge.NUMBERS, line(it).toByteArray()) }
    }

    private fun line(now: SceneNumbers): String = when (now.state) {
        SceneNumbers.State.OFF -> getString(R.string.scene_off)
        SceneNumbers.State.LOST -> getString(R.string.scene_lost)
        SceneNumbers.State.MEASURING -> getString(R.string.scene_measuring)
        SceneNumbers.State.WAITING -> getString(R.string.scene_waiting)
        SceneNumbers.State.STILL -> getString(R.string.scene_still, now.width, now.height)
        SceneNumbers.State.RUNNING -> getString(R.string.scene_running, now.fps, now.width, now.height)
    }

    private fun tellScene() {
        val calm = getSystemService(PowerManager::class.java).isPowerSaveMode || !ValueAnimator.areAnimatorsEnabled()
        scene?.set(LocalTime.now().toSecondOfDay() / DAY_SECONDS, calm)
    }

    private fun sendClock() {
        val now = Date()
        val time = DateFormat.format(if (DateFormat.is24HourFormat(this)) "HH:mm" else "h:mm", now)
        val day = DateFormat.format(DateFormat.getBestDateTimePattern(Locale.getDefault(), "EEEEdMMMM"), now)
        home?.postEvent(Bridge.CLOCK, Bridge.clock("$time", "$day"))
    }

    private companion object {
        const val DRAW_LIMIT_MS = 5_000L
        const val SECOND_MS = 1_000L
        const val DAY_SECONDS = 86_400f
    }
}
