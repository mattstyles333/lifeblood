package com.folio.launcher.limit

import android.accessibilityservice.AccessibilityService
import android.app.Activity
import android.app.AlarmManager
import android.app.Application
import android.app.KeyguardManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.media.AudioManager
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.os.SystemClock
import com.folio.launcher.FolioApp
import com.folio.launcher.data.RingerController

/** Long enough after leaving Opagent for the next app to have resumed. */
private const val LEFT_MS = 3_000L

/** One more look for a window that couldn't be read while an app was opening. */
private const val AGAIN_MS = 1_000L

/** The most usage history read in one go. */
private const val HISTORY_MS = 60 * 60_000L

private enum class Why { Left, Unlocked, Timer, Other }

/**
 * The scroll limit's edges: what says which app is in front, the timers and the buzz; the rules are in `Rules.kt`. Main
 * thread only. Nothing runs while it is off, and no timer is left while nothing that counts can be open (by Usage
 * access alone, one look `minutes` after leaving Opagent). No foreground service, nothing logged.
 */
internal class ScrollLimit(private val app: Application) {
    val store = LimitStore(app)
    private val buzz = LimitBuzz(app)
    private val handler = Handler(Looper.getMainLooper())
    private val alarms = app.getSystemService(AlarmManager::class.java)
    private val audio = app.getSystemService(AudioManager::class.java)
    private var service: AccessibilityService? = null
    private var stretch = Stretch()
    private var watching = false
    private var screens = 0

    private val timer = Runnable { look(Why.Timer) }
    private val left = Runnable { look(Why.Left) }
    private val again = Runnable { look(Why.Timer) }
    private val calls = AudioManager.OnModeChangedListener { if (it != AudioManager.MODE_NORMAL) buzz.stop() }

    private val screen = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            if (intent.action == Intent.ACTION_SCREEN_OFF) buzz.stop()
            look(if (intent.action == Intent.ACTION_USER_PRESENT) Why.Unlocked else Why.Other)
        }
    }

    /** The stretch as it stands, null while the limit is off. Changes nothing. */
    fun standing(): Standing? = if (store.on) stretch.standing(SystemClock.elapsedRealtime(), limitMs) else null

    fun start() {
        stretch = store.stretch()
        // Opagent's own screens, both homes: coming back stops a buzz, leaving is when Usage access gets a look.
        app.registerActivityLifecycleCallbacks(object : Application.ActivityLifecycleCallbacks {
            override fun onActivityStarted(activity: Activity) {
                if (screens++ == 0 && store.on) {
                    handler.removeCallbacks(left)
                    buzz.stop()
                    if (service == null) look(Why.Other)
                }
            }

            override fun onActivityStopped(activity: Activity) {
                screens = (screens - 1).coerceAtLeast(0)
                if (screens == 0 && store.on && service == null) {
                    handler.removeCallbacks(left)
                    handler.postDelayed(left, LEFT_MS)
                }
            }

            override fun onActivityCreated(activity: Activity, savedInstanceState: Bundle?) = Unit
            override fun onActivityResumed(activity: Activity) = Unit
            override fun onActivityPaused(activity: Activity) = Unit
            override fun onActivitySaveInstanceState(activity: Activity, outState: Bundle) = Unit
            override fun onActivityDestroyed(activity: Activity) = Unit
        })
        changed()
    }

    /** The switch, the minutes or the apps changed, or the process started. */
    fun changed() {
        if (!store.on) {
            if (watching) forget()
            return
        }
        watch()
        look(Why.Other)
    }

    /** The minutes changed: the time spent stands, the buzzes start over. */
    fun minutesChanged() {
        buzz.stop()
        keep(stretch.copy(nextMs = null, level = 0))
        changed()
    }

    fun connected(it: AccessibilityService) {
        service = it
        handler.removeCallbacks(left)
        cancelAlarm()
        if (store.on) look(Why.Other)
    }

    fun disconnected(it: AccessibilityService) {
        if (service !== it) return
        service = null
        handler.removeCallbacks(timer)
        handler.removeCallbacks(again)
        buzz.stop()
        if (store.on) look(Why.Other)
    }

    /** A window came, went or moved. */
    fun windows() {
        if (store.on) look(Why.Other)
    }

    /** The alarm that stands in for the timer when only Usage access is there. */
    fun alarm() {
        if (store.on) look(Why.Timer)
    }

    private fun watch() {
        if (watching) return
        watching = true
        app.registerReceiver(
            screen,
            IntentFilter().apply {
                addAction(Intent.ACTION_SCREEN_OFF)
                addAction(Intent.ACTION_SCREEN_ON)
                addAction(Intent.ACTION_USER_PRESENT)
            },
        )
        audio.addOnModeChangedListener(app.mainExecutor, calls)
    }

    private fun forget() {
        handler.removeCallbacks(timer)
        handler.removeCallbacks(left)
        handler.removeCallbacks(again)
        cancelAlarm()
        buzz.stop()
        keep(Stretch())
        store.front = false
        store.readTo = 0
        if (!watching) return
        watching = false
        runCatching { app.unregisterReceiver(screen) }
        audio.removeOnModeChangedListener(calls)
    }

    private fun usable(): Boolean =
        app.getSystemService(PowerManager::class.java).isInteractive &&
            !app.getSystemService(KeyguardManager::class.java).isKeyguardLocked

    private val limitMs get() = store.minutes * 60_000L

    private fun look(why: Why) {
        if (!store.on) return
        val watcher = service
        when {
            watcher != null -> {
                // Asleep or locked no window is read. What can't be seen says nothing: the last answer stands.
                val seen = if (usable()) inFront(watcher, store.counted()) else null
                val front = seen != null && (seen.front ?: (stretch.since != null))
                handler.removeCallbacks(again)
                if (seen?.unsure == true && why != Why.Timer) handler.postDelayed(again, AGAIN_MS)
                val wake = apply(front, SystemClock.elapsedRealtime(), limitMs + AWAY_RESET_MS)
                handler.removeCallbacks(timer)
                if (wake != null) handler.postDelayed(timer, wake - SystemClock.elapsedRealtime())
            }
            RingerController.hasUsageAccess(app) -> read(why)
            // No way to tell. The stretch stays: at process start the Accessibility service is not connected yet.
            else -> {
                handler.removeCallbacks(timer)
                cancelAlarm()
                buzz.stop()
            }
        }
    }

    /** Usage access alone: play what happened since the last look through the same rules, then decide now. */
    private fun read(why: Why) {
        val wall = System.currentTimeMillis()
        val now = SystemClock.elapsedRealtime()
        val counted = store.counted()
        var front = store.front
        var on = true
        var locked = false
        // History from before what the stretch already holds adds nothing.
        var at = stretch.since ?: stretch.awayAt ?: 0L
        val from = store.readTo.coerceIn(wall - HISTORY_MS, wall)
        for (change in changes(app, from, wall)) {
            change.app?.let { front = it in counted }
            change.screen?.let { on = it }
            change.locked?.let { locked = it }
            at = (now - (wall - change.at)).coerceIn(at.coerceAtMost(now), now)
            val s = step(stretch, front && on && !locked, at, limitMs, Ring.Past).stretch
            stretch = s
        }
        store.front = front
        store.readTo = wall
        val counting = front && screens == 0 && usable()
        val wake = apply(counting, now, null)
        val away = stretch.awayAt
        // The timer is on time while the process lives; the alarm may be held back without exact alarm access.
        handler.removeCallbacks(timer)
        if (wake != null) handler.postDelayed(timer, wake - now)
        when {
            wake != null -> setAlarm(wake)
            // One look later for what was opened after the first, and no more.
            why == Why.Left || why == Why.Unlocked -> setAlarm(now + limitMs)
            // Just left a counted app: one look when the stretch would end.
            away != null && now - away < AWAY_RESET_MS -> setAlarm(away + AWAY_RESET_MS)
            else -> cancelAlarm()
        }
    }

    private fun apply(counting: Boolean, now: Long, gap: Long?): Long? {
        val muted = buzz.muted()
        val result = step(stretch, counting, now, limitMs, if (muted) Ring.Muted else Ring.Yes, gap)
        if (!counting && stretch.since != null) buzz.stop()
        keep(result.stretch)
        result.buzz?.let(buzz::play)
        return result.wakeAt
    }

    /** `spentMs` and `since` move together, so they are written only when something else does. */
    private fun keep(next: Stretch) {
        val same = (next.since == null) == (stretch.since == null) && next.awayAt == stretch.awayAt &&
            next.nextMs == stretch.nextMs && next.level == stretch.level
        stretch = next
        // Usage access adds up in memory first, so what is on disk may be older than `stretch` was.
        if (!same || service == null) store.save(next)
    }

    private fun pending(): PendingIntent = PendingIntent.getBroadcast(
        app, 0, Intent(app, LimitReceiver::class.java),
        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
    )

    /** Never wakes the phone: a counted app is only in front while it is awake. */
    private fun setAlarm(at: Long) {
        runCatching {
            if (alarms.canScheduleExactAlarms()) alarms.setExact(AlarmManager.ELAPSED_REALTIME, at, pending())
            else alarms.setWindow(AlarmManager.ELAPSED_REALTIME, at, 60_000, pending())
        }
    }

    private fun cancelAlarm() {
        runCatching { alarms.cancel(pending()) }
    }
}

class LimitReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        runCatching { (context.applicationContext as FolioApp).limit?.alarm() }
    }
}
