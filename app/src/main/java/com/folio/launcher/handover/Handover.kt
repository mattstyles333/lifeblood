package com.folio.launcher.handover

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Handler
import android.os.Looper
import android.os.Process
import android.os.SystemClock
import android.provider.Settings
import android.widget.Toast
import com.folio.launcher.FolioApp
import java.io.File
import java.time.Instant
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

const val OPAGENT_PACKAGE = "com.folio.launcher"
const val LIFEBLOOD_PACKAGE = "com.lifeblood.launcher"

sealed interface HandoverOutcome {
    /** Saved (or already so). The caller answers now; a needed restart follows about 2 s later. */
    data class Done(val record: HandoverRecord) : HandoverOutcome
    data class Refused(val reason: HandoverRefusal) : HandoverOutcome
}

/**
 * The one owner of the hand-over record: the `handover` prefs file, one lock for check, timeout and
 * change, and [mayWork], the gate every place that does work asks. A missing file is the role's
 * first state (the giver works, the taker is empty) and nothing is written, scheduled or posted for
 * it. A file that exists without a valid state is unreadable: no work.
 */
object Handover {
    private const val FILE = "handover"
    private const val KEY_STATE = "state"
    private const val KEY_EPOCH = "epoch"
    private const val KEY_RELEASED = "released_epoch"
    private const val KEY_CALL_ELAPSED = "call_elapsed"
    private const val KEY_CALL_BOOT = "call_boot"
    private const val KEY_MOVED = "moved"
    private const val RESTART_DELAY_MS = 2_000L
    private const val WAKE_DELAY_MS = 3_000L

    private val lock = Any()

    /**
     * Lifeblood's way to ask Opagent whether it has handed over, set by the taker's client. Unset,
     * or an Opagent too old to answer, counts as not: no hub connect while Opagent is installed.
     */
    @Volatile
    var giverHanded: (suspend () -> Boolean)? = null

    @Volatile
    private var context: Context? = null

    @Volatile
    private var loaded = false

    /** Null once loaded = unreadable. */
    @Volatile
    private var current: HandoverRecord? = null

    /** True once this process has started work, so a change to ACTIVE needs a new process. */
    @Volatile
    private var started = false

    private val flow = MutableStateFlow<HandoverRecord?>(null)

    /** The saved record, for screens and links that follow it; null while unreadable or not yet read. */
    val records: StateFlow<HandoverRecord?> = flow.asStateFlow()

    /** From `Application.attachBaseContext`, so the gate is right before any provider or `onCreate`. */
    fun attach(base: Context) {
        context = base
    }

    val role: HandoverRole
        get() = if (context?.packageName?.startsWith("com.lifeblood.") == true) HandoverRole.TAKER
        else HandoverRole.GIVER

    /** The gate: one volatile read once the record is loaded. */
    fun mayWork(): Boolean = record()?.state == HandoverState.ACTIVE

    /** The saved record, or null when it can't be read. */
    fun record(): HandoverRecord? {
        if (loaded) return current
        synchronized(lock) {
            if (!loaded) {
                val app = context ?: return null
                current = runCatching { read(app) }.getOrNull()
                flow.value = current
                loaded = true
            }
        }
        return current
    }

    /**
     * First thing in `Application.onCreate`, safe mode too: a run-out freeze (or a reboot) ends here
     * with no restart, a live one gets its alarm again, and a handed-over giver whose taker is gone
     * says so.
     */
    fun onProcessStart() {
        val app = context ?: return
        apply(HandoverEvent.Check)
        val record = record()
        if (record?.state == HandoverState.FROZEN) setUnfreezeAlarm(app, record)
        if (role == HandoverRole.GIVER && exists(app)) {
            val stuck = record == null || record.state == HandoverState.HANDED
            HandoverNotice.update(app, stuck && !takerInstalled())
        }
    }

    /** Just before the first thing that registers work. */
    fun started() {
        started = true
    }

    fun apply(event: HandoverEvent): HandoverOutcome = synchronized(lock) {
        val app = context ?: return HandoverOutcome.Refused(HandoverRefusal.UNREADABLE)
        val before = record()
        val step = when {
            before != null -> handoverStep(role, before, event, clock(app))
            // Unreadable: the owner's Take over again is the one way out, once the taker is gone.
            role == HandoverRole.GIVER && event is HandoverEvent.TakeOver && !event.takerInstalled ->
                HandoverStep.Next(HandoverRecord(HandoverState.ACTIVE, moved = MOVED_WAITING))
            else -> return HandoverOutcome.Refused(HandoverRefusal.UNREADABLE)
        }
        val next = when (step) {
            is HandoverStep.Next -> step.record
            is HandoverStep.Refused -> step.record
        }
        if (next != before) {
            // Before FROZEN is saved: a process that dies right after still unfreezes.
            if (next.state == HandoverState.FROZEN && before?.state != HandoverState.FROZEN) setUnfreezeAlarm(app, next)
            if (!save(app, next)) return HandoverOutcome.Refused(HandoverRefusal.NOT_SAVED)
            if (started && next.state == HandoverState.ACTIVE && before?.state != HandoverState.ACTIVE) restart(app)
        }
        return when (step) {
            is HandoverStep.Next -> HandoverOutcome.Done(next)
            is HandoverStep.Refused -> HandoverOutcome.Refused(step.reason)
        }
    }

    fun takerInstalled(): Boolean = installed(LIFEBLOOD_PACKAGE)

    fun giverInstalled(): Boolean = installed(OPAGENT_PACKAGE)

    private fun installed(name: String): Boolean {
        val app = context ?: return false
        return try {
            app.packageManager.getPackageInfo(name, 0)
            true
        } catch (_: PackageManager.NameNotFoundException) {
            false
        }
    }

    /** The first successful sync after a return has not saved the hub's time yet. */
    fun returnPending(): Boolean = role == HandoverRole.GIVER && record()?.moved == MOVED_WAITING

    /** Saves the return's hub `server_time`; false when it couldn't, and then nothing may be applied. */
    fun saveReturnTime(serverTime: Instant): Boolean = synchronized(lock) {
        val app = context ?: return false
        val record = record() ?: return false
        if (record.moved != MOVED_WAITING) return true
        save(app, record.copy(moved = serverTime.toString()))
    }

    /** Items the hub made up to this moment belong to the other app; null when there was no return. */
    fun movedBefore(): Instant? {
        if (role != HandoverRole.GIVER) return null
        val moved = record()?.moved ?: return null
        return runCatching { Instant.parse(moved) }.getOrNull()
    }

    /** What a refused press says. */
    fun refusal(): String {
        val state = record()?.state
        return when {
            state == null -> "Not now · the hand-over record can't be read"
            role == HandoverRole.GIVER && state == HandoverState.FROZEN -> "Not now · Lifeblood is copying"
            role == HandoverRole.GIVER -> "Not now · Lifeblood is in charge"
            state == HandoverState.RETURNING -> "Not now · going back to Opagent"
            else -> "Not now · Lifeblood isn't set up yet"
        }
    }

    /** Says [refusal] on screen; any thread. */
    fun say(text: String = refusal()) {
        val app = context ?: return
        Handler(Looper.getMainLooper()).post {
            runCatching { Toast.makeText(app.applicationContext ?: app, text, Toast.LENGTH_LONG).show() }
        }
    }

    internal fun clock(app: Context) = HandoverClock(
        SystemClock.elapsedRealtime(),
        runCatching { Settings.Global.getInt(app.contentResolver, Settings.Global.BOOT_COUNT) }.getOrDefault(0),
    )

    private fun exists(app: Context): Boolean {
        val dir = File(app.applicationInfo.dataDir, "shared_prefs")
        return File(dir, "$FILE.xml").exists() || File(dir, "$FILE.xml.bak").exists()
    }

    private fun prefs(app: Context) = app.getSharedPreferences(FILE, Context.MODE_PRIVATE)

    private fun read(app: Context): HandoverRecord? {
        if (!exists(app)) {
            return HandoverRecord(if (role == HandoverRole.GIVER) HandoverState.ACTIVE else HandoverState.NEW)
        }
        val saved = prefs(app)
        val state = HandoverState.entries.find { it.name == saved.getString(KEY_STATE, null) } ?: return null
        return HandoverRecord(
            state = state,
            epoch = saved.getLong(KEY_EPOCH, 0L),
            releasedEpoch = saved.getLong(KEY_RELEASED, 0L),
            callElapsedMs = saved.getLong(KEY_CALL_ELAPSED, 0L),
            callBoot = saved.getInt(KEY_CALL_BOOT, 0),
            moved = saved.getString(KEY_MOVED, null),
        )
    }

    /** `commit()`: the new state counts only once it is on disk. Caller holds [lock]. */
    private fun save(app: Context, record: HandoverRecord): Boolean {
        val saved = prefs(app).edit()
            .putString(KEY_STATE, record.state.name)
            .putLong(KEY_EPOCH, record.epoch)
            .putLong(KEY_RELEASED, record.releasedEpoch)
            .putLong(KEY_CALL_ELAPSED, record.callElapsedMs)
            .putInt(KEY_CALL_BOOT, record.callBoot)
            .putString(KEY_MOVED, record.moved)
            .commit()
        if (saved) {
            current = record
            flow.value = record
        }
        return saved
    }

    private fun pending(app: Context, action: String): PendingIntent = PendingIntent.getBroadcast(
        app, 0, Intent(app, HandoverReceiver::class.java).setAction(action),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )

    /** Exact when allowed, else the best inexact one; process start and a reboot are the nets. */
    private fun alarm(app: Context, atElapsedMs: Long, action: String) {
        val alarms = app.getSystemService(AlarmManager::class.java) ?: return
        val target = pending(app, action)
        try {
            if (alarms.canScheduleExactAlarms()) {
                return alarms.setExactAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, atElapsedMs, target)
            }
        } catch (_: SecurityException) {
            // Access changed between checking and scheduling.
        }
        alarms.setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, atElapsedMs, target)
    }

    internal fun setUnfreezeAlarm(app: Context, record: HandoverRecord) =
        alarm(app, record.callElapsedMs + FREEZE_TIMEOUT_MS, HandoverReceiver.ACTION_UNFREEZE)

    /**
     * Ends this process about 2 s from now with a wake alarm behind it. Never a loop: only a change
     * made after work started restarts, and the next process finds nothing left to change.
     */
    private fun restart(app: Context) {
        runCatching { alarm(app, SystemClock.elapsedRealtime() + WAKE_DELAY_MS, HandoverReceiver.ACTION_WAKE) }
        Thread {
            SystemClock.sleep(RESTART_DELAY_MS)
            // A deliberate death must not count towards safe mode.
            runCatching { (app.applicationContext as? FolioApp)?.beforeRestart() }
            Process.killProcess(Process.myPid())
        }.start()
    }
}

/** The unfreeze alarm and the wake after a restart (the process start itself does that work). */
class HandoverReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != ACTION_UNFREEZE) return
        Handover.apply(HandoverEvent.Check)
        runCatching { HandoverSnapshot.sweep(context.applicationContext) }
        val record = Handover.record() ?: return
        // A call moved the deadline on: the alarm sets itself again.
        if (record.state == HandoverState.FROZEN) Handover.setUnfreezeAlarm(context.applicationContext, record)
    }

    companion object {
        const val ACTION_UNFREEZE = "com.folio.launcher.handover.UNFREEZE"
        const val ACTION_WAKE = "com.folio.launcher.handover.WAKE"
    }
}
