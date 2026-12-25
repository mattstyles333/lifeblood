package com.folio.launcher.next

import android.app.Activity
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.text.format.DateFormat
import android.util.Log
import android.view.Gravity
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import java.util.Date
import java.util.Locale
import org.bloodlang.ui.BloodView

/** Shows the home that Blood draws, and gives it the time. If Blood can't run, a plain page with a way out. */
class HomeActivity : Activity() {
    private val main = Handler(Looper.getMainLooper())
    private lateinit var ledger: StartLedger
    private var home: BloodView? = null

    private val clock = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) = sendClock()
    }

    // A renderer that fails without crashing leaves an empty screen, so ask whether anything was drawn.
    private val checkDrawn = Runnable { if (home != null && Bridge.drawn() == 0) showPlain("nothing drawn") }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // BloodView keeps clear of the bars itself.
        window.setDecorFitsSystemWindows(false)
        ledger = StartLedger(this)
        if (ledger.mayStart()) showHome() else showPlain("died twice")
    }

    private fun showHome() {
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
        setContentView(view)
    }

    private fun showPlain(why: String) {
        Log.w("OpagentNext", "plain home: $why")
        main.removeCallbacks(checkDrawn)
        home = null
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
        val changes = IntentFilter().apply {
            addAction(Intent.ACTION_TIME_TICK)
            addAction(Intent.ACTION_TIME_CHANGED)
            addAction(Intent.ACTION_TIMEZONE_CHANGED)
            addAction(Intent.ACTION_LOCALE_CHANGED)
        }
        registerReceiver(clock, changes)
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
        ledger.close()
        runCatching { unregisterReceiver(clock) }
    }

    private fun sendClock() {
        val now = Date()
        val time = DateFormat.format(if (DateFormat.is24HourFormat(this)) "HH:mm" else "h:mm", now)
        val day = DateFormat.format(DateFormat.getBestDateTimePattern(Locale.getDefault(), "EEEEdMMMM"), now)
        home?.postEvent(Bridge.CLOCK, Bridge.clock("$time", "$day"))
    }

    private companion object {
        const val DRAW_LIMIT_MS = 5_000L
    }
}
