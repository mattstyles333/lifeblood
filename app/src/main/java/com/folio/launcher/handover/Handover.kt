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
import java.util.concurrent.atomic.AtomicBoolean
import java.io.File
import java.time.Instant
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeoutOrNull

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
    private const val KEY_MANIFEST = "manifest_epoch"
    private const val RESTART_DELAY_MS = 2_000L
    private const val WAKE_DELAY_MS = 3_000L

    /** The most a restart waits (awake time) for work that had started. */
    private const val RESTART_WORK_LIMIT_MS = 60_000L
    private const val RUNNING_POLL_MS = 200L

    /** A receiver holds its broadcast this long: under Android's 10 s for a foreground one. */
    private const val HOLD_MS = 8_000L
    private const val WAKE_AGAIN_MS = 10_000L
    private const val ALARM_MIN_MS = 60_000L

    /** Exists only around the very first save, so a death in it is told from a damaged file. */
    private const val FIRST_SAVE = "handover.first"

    private val lock = Any()

    /**
     * Lifeblood's way to ask Opagent whether it has handed over, set by the taker's client. Unset,
     * or an Opagent too old to answer, counts as not: no hub connect while Opagent is installed.
     */
    @Volatile
    var giverHanded: (suspend () -> Boolean)? = null

    /** Lifeblood's engine: one try to finish a move, for the wake alarm; `done` ends the hold. */
    @Volatile
    var onWake: ((done: () -> Unit) -> Unit)? = null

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

    /** ACTIVE is being saved, or is saved, and this process is about to end: no work in it. */
    @Volatile
    var restarting = false
        private set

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

    /** The gate: two volatile reads once the record is loaded. */
    fun mayWork(): Boolean = record()?.state == HandoverState.ACTIVE && !restarting

    /**
     * Runs [block] with the gate held open: no change of state can land inside it, so what it saves
     * and what it queues happen both or neither. False, and nothing ran, when the gate is closed.
     * Keep [block] short and never suspend in it.
     */
    fun ifWorking(block: () -> Unit): Boolean = synchronized(lock) {
        mayWork().also { if (it) block() }
    }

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
            val taker = takerInstalled()
            // Unreadable speaks either way; handed over only once Lifeblood is gone.
            val stuck = record == null || record.state == HandoverState.HANDED && !taker
            HandoverNotice.update(app, stuck, unreadable = record == null, takerInstalled = taker)
        }
    }

    /** The epoch whose manifest the giver last returned, 0 for none: only that one may be committed. */
    fun manifestEpoch(): Long = synchronized(lock) {
        val app = context?.takeIf(::exists) ?: return 0L
        prefs(app).getLong(KEY_MANIFEST, 0L)
    }

    /** Saved, so a death between the manifest and `commit` keeps it; false when it couldn't be. */
    fun saveManifestEpoch(epoch: Long): Boolean = synchronized(lock) {
        val app = context ?: return false
        // No file yet: nothing to forget, and a file without a state would read as damaged.
        if (!exists(app)) return epoch == 0L
        prefs(app).edit().putLong(KEY_MANIFEST, epoch).commit()
    }

    /** Just before the first thing that registers work. */
    fun started() {
        started = true
    }

    fun apply(event: HandoverEvent): HandoverOutcome = synchronized(lock) {
        val app = context ?: return HandoverOutcome.Refused(HandoverRefusal.UNREADABLE)
        // Nothing new begins in a process that is about to end.
        if (restarting && (event is HandoverEvent.Freeze || event is HandoverEvent.BeginReturn)) {
            return HandoverOutcome.Refused(HandoverRefusal.WRONG_STATE)
        }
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
            val restarts = started && next.state == HandoverState.ACTIVE && before?.state != HandoverState.ACTIVE
            // Before the save: the gate must not open for even a moment in this process.
            if (restarts) restarting = true
            if (!save(app, next)) {
                if (restarts) restarting = false
                return HandoverOutcome.Refused(HandoverRefusal.NOT_SAVED)
            }
            if (restarts) restart(app)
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
            restarting -> "Not now · restarting, try again in a moment"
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

    private fun firstSaveMark(app: Context) = File(app.noBackupFilesDir, FIRST_SAVE)

    private fun prefs(app: Context) = app.getSharedPreferences(FILE, Context.MODE_PRIVATE)

    private fun read(app: Context): HandoverRecord? {
        val initial = HandoverRecord(if (role == HandoverRole.GIVER) HandoverState.ACTIVE else HandoverState.NEW)
        if (!exists(app)) return initial
        val saved = prefs(app)
        val state = HandoverState.entries.find { it.name == saved.getString(KEY_STATE, null) }
            // A death inside the first save: it never returned, so nothing was answered or given away.
            // A later save keeps the file before it, which Android puts back itself.
            ?: return if (firstSaveMark(app).exists()) initial else null
        // A death after the first save and before its mark went: a later damaged file must not count.
        firstSaveMark(app).delete()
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
        val mark = firstSaveMark(app)
        if (!exists(app) && runCatching { mark.createNewFile() }.isFailure) return false
        val saved = prefs(app).edit()
            .putString(KEY_STATE, record.state.name)
            .putLong(KEY_EPOCH, record.epoch)
            .putLong(KEY_RELEASED, record.releasedEpoch)
            .putLong(KEY_CALL_ELAPSED, record.callElapsedMs)
            .putInt(KEY_CALL_BOOT, record.callBoot)
            .putString(KEY_MOVED, record.moved)
            .commit()
        if (saved) {
            mark.delete()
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

    internal fun setUnfreezeAlarm(app: Context, record: HandoverRecord) {
        val now = SystemClock.elapsedRealtime()
        // Never in the past (a timeout that could not be saved would wake the phone every few
        // seconds), never more than a timeout ahead (a time from before a reboot).
        val at = (record.callElapsedMs + FREEZE_TIMEOUT_MS).coerceIn(now + ALARM_MIN_MS, now + FREEZE_TIMEOUT_MS)
        alarm(app, at, HandoverReceiver.ACTION_UNFREEZE)
    }

    private fun wakeIn(app: Context, ms: Long) {
        runCatching { alarm(app, SystemClock.elapsedRealtime() + ms, HandoverReceiver.ACTION_WAKE) }
    }

    /**
     * Ends this process about 2 s from now with a wake alarm behind it, once work that had started is
     * over: the sync lock, the notes mutex and the receipts lock are held and no receipt is running.
     * After [RESTART_WORK_LIMIT_MS] it ends anyway, so a stuck call can't leave the gate shut for
     * good; a receipt still running is then reported `failed:interrupted` by a later sync and is
     * never run again. Never a loop: only a change made after work started restarts, and the next
     * process finds nothing left to change.
     */
    internal fun restart(app: Context) {
        wakeIn(app, WAKE_DELAY_MS)
        Thread {
            SystemClock.sleep(RESTART_DELAY_MS)
            val folio = app.applicationContext as? FolioApp
            // No hub in the bare home: no work locks to wait for.
            if (folio?.hubOrNull != null) {
                runCatching {
                    runBlocking {
                        withTimeoutOrNull(RESTART_WORK_LIMIT_MS) {
                            // Null: a lock was not free in time; ask again.
                            while (
                                holdingWorkLocks(folio) {
                                    while (folio.receipts.anyRunning()) delay(RUNNING_POLL_MS)
                                    end(folio) // with the locks still held
                                } == null
                            ) delay(RUNNING_POLL_MS)
                        }
                    }
                }
            }
            end(app)
        }.start()
    }

    private fun end(app: Context) {
        // A deliberate death must not count towards safe mode.
        runCatching { (app.applicationContext as? FolioApp)?.beforeRestart() }
        // The first wake may already have been used up by this process.
        wakeIn(app, WAKE_DELAY_MS)
        Process.killProcess(Process.myPid())
    }

    /**
     * An alarm reached the process that is about to end. The broadcast is held, so the phone stays
     * awake for the restart thread (its sleep and waits stop while suspended), and the alarm is set
     * again for whatever comes after this hold.
     */
    internal fun holdForRestart(app: Context, pending: BroadcastReceiver.PendingResult) {
        wakeIn(app, WAKE_AGAIN_MS)
        Handler(Looper.getMainLooper()).postDelayed({ pending.finish() }, HOLD_MS)
    }

    /** The broadcast is held until [work] is done, at most as long as Android lets it be. */
    internal fun holdFor(pending: BroadcastReceiver.PendingResult, work: (done: () -> Unit) -> Unit) {
        val ended = AtomicBoolean()
        val end = { if (ended.compareAndSet(false, true)) pending.finish() }
        Handler(Looper.getMainLooper()).postDelayed(end, HOLD_MS)
        work(end)
    }
}

/** The unfreeze alarm and the wake after a restart (the process start itself does that work). */
class HandoverReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val app = context.applicationContext
        if (intent.action == ACTION_UNFREEZE && !Handover.restarting) {
            Handover.apply(HandoverEvent.Check)
            runCatching { HandoverSnapshot.sweep(app) }
            val record = Handover.record()
            // A call moved the deadline on, or the timeout could not be saved: set it again.
            if (record?.state == HandoverState.FROZEN) Handover.setUnfreezeAlarm(app, record)
        }
        // Also when the timeout just applied is what started the restart.
        if (Handover.restarting) {
            Handover.holdForRestart(app, goAsync())
        } else if (intent.action == ACTION_WAKE) {
            Handover.onWake?.let { Handover.holdFor(goAsync(), it) }
        }
    }

    companion object {
        const val ACTION_UNFREEZE = "com.folio.launcher.handover.UNFREEZE"
        const val ACTION_WAKE = "com.folio.launcher.handover.WAKE"
    }
}
