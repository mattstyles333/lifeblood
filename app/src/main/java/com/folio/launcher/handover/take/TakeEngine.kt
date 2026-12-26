package com.folio.launcher.handover.take

import android.Manifest
import android.app.Activity
import android.app.AlarmManager
import android.app.Application
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.os.ParcelFileDescriptor
import android.os.SystemClock
import com.folio.launcher.FolioApp
import com.folio.launcher.handover.Handover
import com.folio.launcher.handover.HandoverEvent
import com.folio.launcher.handover.HandoverOutcome
import com.folio.launcher.handover.HandoverReceiver
import com.folio.launcher.handover.HandoverRefusal
import com.folio.launcher.handover.HandoverRole
import com.folio.launcher.handover.HandoverState
import com.folio.launcher.handover.holdingWorkLocks
import com.folio.launcher.handover.stopWork
import com.folio.launcher.telemetry.Telemetry
import java.io.File
import java.io.FileOutputStream
import java.security.MessageDigest
import java.security.SecureRandom
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.atomic.AtomicLong
import kotlin.coroutines.cancellation.CancellationException
import kotlin.coroutines.coroutineContext
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withTimeoutOrNull
import org.json.JSONObject

/** What the screens show on top of what is saved. */
internal data class TakeUi(
    val blocked: String = "",
    val share: Float = 0f,
    val stoppable: Boolean = false,
    /** Part ids being copied or done. */
    val parts: Map<String, String> = emptyMap(),
    val refused: String = "",
    /** A press is waiting on an answer; the screen says so and takes no second one. */
    val asking: Boolean = false,
    /** What a move that has arrived still waits for; "" while it isn't worth saying. */
    val waiting: String = "",
    /** Bumped when something saved for the screens changed. */
    val revision: Int = 0,
)

private class Failed(val why: String) : Exception()

/** Waits between tries to finish a move, the last one repeated: never busy. */
private val BACKOFF_MS = longArrayOf(3_000, 10_000, 30_000, 120_000, 600_000)
private const val WAKE_MS = 15L * 60 * 1000
private const val STALL_MS = 30_000L
private const val SPACE_MARGIN = 50L * 1024 * 1024
private const val MANIFEST_MAX = 4L * 1024 * 1024
private const val SYNC_LIMIT_MS = 60_000L
private const val RUNNING_LIMIT_MS = 60_000L
private const val RUNNING_POLL_MS = 200L

/** Tries to finish before the screen says what it waits for. */
private const val QUIET_TRIES = 2

/** Refusals that say nothing about the outcome of a `commit`. */
private val UNSURE = setOf("busy", "safe_mode", "version")

private enum class Commit { YES, NO, ASK_AGAIN }

/**
 * By the giver's state and epoch, never by `result` alone: the copy goes only when its state is known and
 * isn't handed to us. A freeze of ours that still stands is committed again.
 */
private fun commitOutcome(answer: GiverAnswer, epoch: Long): Commit {
    val state = HandoverState.entries.firstOrNull { it.name == answer.state }
    return when {
        state == HandoverState.HANDED && answer.epoch == epoch -> Commit.YES
        answer.refusal in UNSURE -> Commit.ASK_AGAIN
        state == HandoverState.ACTIVE || state == HandoverState.HANDED -> Commit.NO
        state == HandoverState.FROZEN && answer.epoch != epoch -> Commit.NO
        else -> Commit.ASK_AGAIN
    }
}

/**
 * Lifeblood's side of the hand-over: the import, finishing what a death left half done, and going back.
 * Only [Handover.apply] moves the state. Order of steps and deaths: `docs/hub.md`, "Lifeblood takes over".
 * Nothing of an item, its name or a connection is logged.
 */
internal class TakeEngine(private val app: FolioApp) {
    val store = TakeStore(app)
    val staging = Staging(app)
    val client = GiverClient(app)
    val ui = MutableStateFlow(TakeUi())
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val finishing = Mutex()
    private var import: Job? = null
    private var back: Job? = null
    private var finisher: Job? = null

    /** A refused placing whose removal couldn't be written down (a full phone). */
    @Volatile
    private var stuck: Journal? = null

    /** A removal failed twice in this process; the next start takes it up again. */
    @Volatile
    private var unremoved = false

    /** A copy that is gone whose end couldn't be saved (a full phone): the finisher writes it again. */
    @Volatile
    private var unabandoned = false

    /** The last press was "Start fresh": "Try again" repeats that, never an import. */
    @Volatile
    private var freshAsked = false

    /** The activity on screen, for dialogs and system pages. */
    @Volatile
    var activity: Activity? = null
        private set

    @Volatile
    var pauses = 0
        private set

    /**
     * First in `Application.onCreate`, before any store opens and before `hub.start()`: puts the staged
     * import in place, takes a refused one away, and drops an abandoned one. All local and repeatable.
     */
    fun prepare() {
        val record = Handover.record() ?: return
        var journal = staging.journal()
        when (record.state) {
            HandoverState.COPYING, HandoverState.COPIED, HandoverState.NEW -> {
                if (journal != null && journal.epoch != record.epoch) journal = null
                when {
                    journal?.stage == REMOVE -> remove(journal)
                    record.state == HandoverState.NEW -> drop()
                    // It may have been half way into place: take every name an import can have put.
                    record.state == HandoverState.COPYING && staging.journalUnreadable() ->
                        remove(Journal(record.epoch, REMOVE, staging.everything(), "files"))
                    journal == null -> if (record.state == HandoverState.COPYING) {
                        // Abandoned half way through the copy: nothing is in place yet.
                        store.oweUnfreeze(record.epoch)
                        store.show("failed")
                        drop()
                        abandon(record.epoch)
                    }
                    record.state == HandoverState.COPYING -> place(journal)
                }
            }
            HandoverState.ACTIVE -> drop()
            else -> Unit
        }
    }

    private fun drop() {
        staging.clear()
        staging.forget()
    }

    private fun place(journal: Journal) {
        try {
            if (journal.stage == STAGED) {
                staging.place(journal.items)
                staging.write(Journal(journal.epoch, PLACED, journal.items))
            }
            Handover.apply(HandoverEvent.CopyDone(journal.epoch))
            staging.clear()
        } catch (e: Exception) {
            Telemetry.warn("handover.place", attrs = mapOf("error" to e.javaClass.simpleName))
            // A store may be open by now: the removal is for a fresh process.
            refuse(Journal(journal.epoch, REMOVE, journal.items, "files"))
        }
    }

    private fun refuse(gone: Journal) {
        if (runCatching { staging.write(gone) }.isSuccess) {
            stuck = null
            restartProcess()
        } else {
            stuck = gone
        }
    }

    /** Never once [HandoverState.ACTIVE]: [prepare] and the finisher ask only before it. */
    private fun remove(journal: Journal) {
        // Once more at once: after this start the stores are open.
        val removed = runCatching { staging.remove(journal.items) }.recoverCatching { staging.remove(journal.items) }
        removed.exceptionOrNull()?.let { e ->
            // The journal stays: the next start tries again, and the state stays where it is.
            unremoved = true
            Telemetry.warn("handover.remove", attrs = mapOf("error" to e.javaClass.simpleName))
            return
        }
        staging.clear()
        store.oweUnfreeze(journal.epoch)
        store.show("failed", journal.why)
        if (abandon(journal.epoch)) staging.forget()
    }

    private fun abandon(epoch: Long): Boolean {
        val saved = Handover.apply(HandoverEvent.Abandon(epoch)) is HandoverOutcome.Done
        unabandoned = !saved
        return saved
    }

    /** At the end of `Application.onCreate`, safe mode too. */
    fun start() {
        app.registerActivityLifecycleCallbacks(object : Application.ActivityLifecycleCallbacks {
            override fun onActivityResumed(a: Activity) {
                activity = a
                ui.update { it.copy(revision = it.revision + 1) }
            }

            override fun onActivityPaused(a: Activity) {
                pauses++
                if (activity === a) activity = null
            }

            override fun onActivityCreated(a: Activity, savedInstanceState: Bundle?) = Unit
            override fun onActivityStarted(a: Activity) = Unit
            override fun onActivityStopped(a: Activity) = Unit
            override fun onActivitySaveInstanceState(a: Activity, outState: Bundle) = Unit
            override fun onActivityDestroyed(a: Activity) = Unit
        })
        Handover.giverHanded = {
            (client.call("state") as? GiverReply.Answer)?.answer?.state == HandoverState.HANDED.name
        }
        Handover.onWake = ::woken
        finish()
    }

    private fun pending(): Boolean = when (Handover.record()?.state) {
        HandoverState.COPIED, HandoverState.RETURNING -> true
        // Put in place, or refused, but that couldn't be saved.
        HandoverState.COPYING ->
            import?.isActive != true &&
                (unremoved || unabandoned || stuck != null || staging.journal()?.stage == PLACED)
        else -> false
    }

    /** The wake alarm, in a process that may have slept through its own waits: one try, now. */
    private fun woken(done: () -> Unit) {
        if (!pending()) return done()
        wake(true)
        scope.launch {
            try {
                finishing.withLock { runCatching { step() } }
            } finally {
                done()
            }
        }
        finish()
    }

    /** Takes up whatever is half done, with a notification and a wake alarm until it is. */
    fun finish() {
        if (finisher?.isActive == true) return
        finisher = scope.launch {
            var tries = 0
            while (true) {
                unfreezeOwed()
                if (!pending()) break
                TakeNotice.show(app, "Lifeblood is finishing a move")
                // Set before the try: a process ended during it is woken again.
                wake(true)
                val waiting = finishing.withLock { runCatching { step() }.getOrDefault("") }
                if (!pending()) break
                if (tries >= QUIET_TRIES || unremoved) ui.update { it.copy(waiting = waiting) }
                delay(BACKOFF_MS[tries.coerceAtMost(BACKOFF_MS.lastIndex)])
                tries++
            }
            ui.update { it.copy(waiting = "") }
            wake(false)
            TakeNotice.clear(app)
        }
    }

    private fun unfreezeOwed() {
        val epoch = store.unfreeze
        if (epoch <= 0L) return
        // Only its "ok" ends it, or no Opagent at all; a freeze also ends by itself after ten minutes.
        val reply = client.call("unfreeze", epoch)
        if (reply == GiverReply.Gone || reply is GiverReply.Answer && reply.answer.ok) store.oweUnfreeze(0L)
    }

    /** One try. What it still waits for, or "". */
    private suspend fun step(): String {
        val record = Handover.record() ?: return ""
        // Nothing more is done with a copy that is on its way out.
        if (unremoved && record.state != HandoverState.RETURNING) return "files"
        // The files are gone and only the end is unsaved, from a copy still under way or a finished one.
        if (unabandoned && (record.state == HandoverState.COPYING || record.state == HandoverState.COPIED)) {
            if (!abandon(record.epoch)) return "space"
            staging.forget()
            changed()
            return ""
        }
        when (record.state) {
            HandoverState.COPYING -> {
                val refused = stuck
                if (refused != null) {
                    refuse(refused)
                    return "space"
                }
                if (staging.journal()?.stage == PLACED) Handover.apply(HandoverEvent.CopyDone(record.epoch))
            }
            // A removal that couldn't finish is for the next start: never commit after deciding to remove.
            HandoverState.COPIED -> if (staging.journal()?.stage != REMOVE) return commit(record.epoch)
            HandoverState.RETURNING -> goBack(record.epoch)
            else -> Unit
        }
        return ""
    }

    /** The single point on the way in. Unsure is settled by `state()`; else it stays `COPIED`. */
    private fun commit(epoch: Long): String {
        var reply = client.call("commit", epoch)
        if (reply !is GiverReply.Answer && reply != GiverReply.Gone) reply = client.call("state")
        when (reply) {
            GiverReply.Gone -> activate(null, epoch)
            is GiverReply.Answer -> when (commitOutcome(reply.answer, epoch)) {
                Commit.YES -> activate(HandoverState.HANDED, epoch)
                Commit.NO ->
                    return takeAway(epoch, if (reply.answer.state == HandoverState.ACTIVE.name) "timeout" else "opagent")
                // Nothing removed.
                Commit.ASK_AGAIN -> return if (reply.answer.refusal == "safe_mode") "safe_mode" else "busy"
            }
            else -> return blockedBy(reply)
        }
        return ""
    }

    private fun activate(giver: HandoverState?, epoch: Long) {
        // Before the change: it restarts the process about two seconds later.
        store.tookOver(SimpleDateFormat("d MMMM", Locale.UK).format(Date()))
        store.show("done")
        app.pushOrNull?.oweEmptyToken()
        if (Handover.apply(HandoverEvent.GiverSeen(giver, epoch)) is HandoverOutcome.Done) {
            TakeNotice.clear(app)
            wake(false)
            drop()
        }
        changed()
    }

    /**
     * Refused: what was copied is removed by the next process, before its stores open. "space" when that
     * couldn't be written down: the next try asks and writes again.
     */
    private fun takeAway(epoch: Long, why: String): String {
        val items = staging.journal()?.items ?: staging.everything()
        if (runCatching { staging.write(Journal(epoch, REMOVE, items, why)) }.isFailure) return "space"
        restartProcess()
        return ""
    }

    private suspend fun goBack(epoch: Long) {
        val reply = client.call("state")
        if (reply == GiverReply.Gone) return returned(HandoverEvent.GiverSeen(null))
        val answer = (reply as? GiverReply.Answer)?.answer ?: return
        when {
            answer.state == HandoverState.ACTIVE.name -> returned(HandoverEvent.GiverSeen(HandoverState.ACTIVE))
            answer.state == HandoverState.HANDED.name && answer.epoch == epoch -> {
                // Work that began before the gate closed finishes first. Safe mode has none to wait for.
                if (app.hubOrNull != null && !idle()) return
                val released = (client.call("release", epoch) as? GiverReply.Answer)?.answer ?: return
                if (released.ok && released.state == HandoverState.ACTIVE.name) {
                    returned(HandoverEvent.Released(epoch))
                }
            }
        }
    }

    /** With the work locks held, no action still running, then everything stopped. False: not yet, asked again later. */
    private suspend fun idle(): Boolean = holdingWorkLocks(app) {
        val done = withTimeoutOrNull(RUNNING_LIMIT_MS) {
            while (app.receipts.anyRunning()) delay(RUNNING_POLL_MS)
            true
        } == true
        if (done) stopWork(app)
        done
    } == true

    private fun returned(event: HandoverEvent) {
        val gone = event is HandoverEvent.GiverSeen && event.state == null
        store.tookOver(if (gone) store.since else "")
        store.show(if (gone) "" else "returned")
        if (Handover.apply(event) is HandoverOutcome.Done) {
            TakeNotice.clear(app)
            wake(false)
        }
        changed()
    }

    fun changed() = ui.update { it.copy(revision = it.revision + 1) }

    /** The held press in Settings. */
    fun returnToOpagent() {
        if (back?.isActive == true) return
        ui.update { it.copy(asking = true) }
        back = scope.launch {
            finishing.withLock {
                try {
                    if (Handover.restarting) return@withLock Handover.say()
                    val record = Handover.record()
                    if (record?.state != HandoverState.ACTIVE) return@withLock dropped("state")
                    if (store.since.isEmpty()) return@withLock dropped("since")
                    ui.update { it.copy(refused = "") }
                    // One last sync; what still isn't sent stays here.
                    withTimeoutOrNull(SYNC_LIMIT_MS) {
                        runCatching { app.hubOrNull?.sync("manual", background = false) }
                    }
                    val reply = client.call("state")
                    val answer = (reply as? GiverReply.Answer)?.answer
                    val refused = when {
                        reply == GiverReply.Gone -> "gone"
                        reply == GiverReply.Disabled -> "disabled"
                        answer == null || answer.state == "UNREADABLE" -> "other"
                        answer.state != HandoverState.HANDED.name || answer.epoch != record.epoch -> "not_handed"
                        Handover.apply(HandoverEvent.BeginReturn(HandoverState.HANDED, answer.epoch))
                            !is HandoverOutcome.Done -> {
                            if (Handover.restarting) Handover.say()
                            "other"
                        }
                        else -> ""
                    }
                    if (refused.isNotEmpty()) ui.update { it.copy(refused = refused) } else stopWork(app)
                } catch (e: CancellationException) {
                    throw e
                } catch (e: Exception) {
                    Telemetry.warn("handover.press", attrs = mapOf("error" to e.javaClass.simpleName))
                    ui.update { it.copy(refused = "other") }
                }
            }
            finish()
        }.also(::answered)
    }

    /** However a press ends, its wait ends with it. */
    private fun answered(job: Job) {
        job.invokeOnCompletion { ui.update { it.copy(asking = false) } }
    }

    private fun dropped(code: String) {
        Telemetry.warn("handover.press.dropped", attrs = mapOf("code" to code))
    }

    private fun unexpected(e: Exception) {
        Telemetry.warn("handover.press", attrs = mapOf("error" to e.javaClass.simpleName))
        blocked("busy")
    }

    /** "Bring everything over", and "Try again". */
    fun bring() {
        if (import?.isActive == true) return
        freshAsked = false
        ui.update { it.copy(asking = true) }
        // Stopped or ended: a freeze that is still owed an end gets it.
        import = scope.launch { finishing.withLock { runImport() } }.also { job ->
            answered(job)
            job.invokeOnCompletion { finish() }
        }
    }

    fun stop() {
        if (!ui.value.stoppable) return
        import?.cancel()
    }

    fun retry() {
        if (freshAsked) startFresh() else bring()
    }

    fun startFresh() {
        if (import?.isActive == true) return
        freshAsked = true
        ui.update { it.copy(asking = true) }
        import = scope.launch {
            finishing.withLock {
                try {
                    runFresh()
                } catch (e: CancellationException) {
                    throw e
                } catch (e: Exception) {
                    unexpected(e)
                }
            }
        }.also(::answered)
    }

    private suspend fun runFresh() {
        if (Handover.record()?.state != HandoverState.NEW) return dropped("state")
        val reply = client.call("state")
        val giver = (reply as? GiverReply.Answer)?.let { a ->
            HandoverState.entries.firstOrNull { it.name == a.answer.state }
        }
        // Installed but no answer, or an unreadable record: it may have handed over.
        if (reply == GiverReply.Disabled) return blocked("disabled")
        if (reply == GiverReply.Dead || reply is GiverReply.Answer && giver == null) return blocked("busy")
        val done = Handover.apply(HandoverEvent.StartFresh(lifebloodEmpty(app), giver))
        when {
            done is HandoverOutcome.Done -> {
                store.show("")
                ui.update { it.copy(blocked = "") }
            }
            done == HandoverOutcome.Refused(HandoverRefusal.HANDED) -> blocked("handed")
            done == HandoverOutcome.Refused(HandoverRefusal.NOT_EMPTY) -> blocked("has_data")
            else -> blocked("busy")
        }
        changed()
    }

    /** From "blocked" or "failed" to "welcome". */
    fun back() {
        store.show("")
        ui.update { it.copy(blocked = "", revision = it.revision + 1) }
    }

    private fun blocked(why: String) = ui.update { it.copy(blocked = why) }

    private fun blockedBy(reply: GiverReply): String = when (reply) {
        GiverReply.Gone -> "missing"
        GiverReply.Old -> "old"
        GiverReply.Wrong -> "wrong"
        GiverReply.Disabled -> "disabled"
        GiverReply.Dead -> "busy"
        is GiverReply.Answer -> when {
            reply.answer.state == HandoverState.HANDED.name -> "handed"
            reply.answer.reasons.isNotEmpty() -> reply.answer.reasons.first()
            reply.answer.state == "UNREADABLE" || !reply.answer.ok -> "busy"
            else -> ""
        }
    }

    /**
     * Android's own dialog for notifications, so that an unfinished move can say so. Nothing depends on it:
     * refused, the import goes on.
     */
    private suspend fun askNotifications() {
        if (Build.VERSION.SDK_INT < 33) return
        val manager = app.getSystemService(NotificationManager::class.java) ?: return
        if (manager.areNotificationsEnabled()) return
        val on = activity ?: return
        val before = pauses
        on.runOnUiThread { on.requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), REQUEST_DIALOG) }
        delay(700)
        if (pauses != before) withTimeoutOrNull(120_000) { while (activity == null) delay(200) }
    }

    private suspend fun runImport() {
        if (Handover.role != HandoverRole.TAKER) return dropped("role")
        if (Handover.record()?.state != HandoverState.NEW) return dropped("state")
        val epoch = SecureRandom().nextLong().ushr(1).coerceAtLeast(1L)
        try {
            // The pressed screen stays, saying it is asking, until there is an answer.
            ui.update { it.copy(share = 0f, parts = emptyMap(), stoppable = false) }
            // An earlier import's freeze may still stand.
            unfreezeOwed()
            if (!lifebloodEmpty(app)) return blocked("has_data")
            val why = blockedBy(client.call("state"))
            if (why.isNotEmpty()) return blocked(why)
            askNotifications()
            drop()
            // Saved before the freeze, so a death after it knows which one to end.
            if (Handover.apply(HandoverEvent.BeginCopy(epoch, empty = true)) !is HandoverOutcome.Done) {
                return blocked("busy")
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            return unexpected(e)
        }
        var staged = false
        try {
            store.show("")
            ui.update { it.copy(blocked = "", stoppable = true, asking = false) }
            changed()
            TakeNotice.show(app, "Lifeblood is bringing everything over")
            val items = copy(epoch)
            // Still frozen for us, or what was copied may already be stale.
            val now = (client.call("state", epoch) as? GiverReply.Answer)?.answer ?: throw Failed("opagent")
            if (now.state != HandoverState.FROZEN.name || now.epoch != epoch) throw Failed("timeout")
            coroutineContext.ensureActive()
            ui.update { it.copy(stoppable = false) }
            staging.write(Journal(epoch, STAGED, items))
            staged = true
            restartProcess()
        } catch (e: CancellationException) {
            throw e
        } catch (e: Failed) {
            store.show("failed", e.why)
        } catch (e: Refused) {
            blocked(e.why)
        } catch (e: Exception) {
            Telemetry.warn("handover.copy", attrs = mapOf("error" to e.javaClass.simpleName))
            store.show("failed", if (e.message?.contains("ENOSPC") == true) "space" else "")
        } finally {
            if (!staged) {
                // Every other end: nothing of it stays, and Opagent is told to go back to work.
                drop()
                store.oweUnfreeze(epoch)
                abandon(epoch)
                TakeNotice.clear(app)
                ui.update { it.copy(stoppable = false) }
                changed()
            }
        }
    }

    private class Refused(val why: String) : Exception()

    /** Freeze, then every item into staging, checked and synced. The names it got. */
    private suspend fun copy(epoch: Long): List<String> {
        val reply = client.call("freeze", epoch)
        val answer = (reply as? GiverReply.Answer)?.answer ?: throw Failed("opagent")
        if (!answer.ok) {
            // A handed-over Opagent may list other reasons first.
            val handed = answer.state == HandoverState.HANDED.name || answer.refusal.equals("handed", ignoreCase = true)
            val why = answer.reasons.firstOrNull() ?: answer.refusal
            when {
                handed -> throw Refused("handed")
                why == "space" -> throw Failed("space")
                why in REASONS -> throw Refused(why)
                else -> throw Failed("opagent")
            }
        }
        val manifest = staging.file("manifest.json")
        if (answer.manifestSize !in 1..MANIFEST_MAX) throw Failed("files")
        fetch(epoch, "manifest.json", manifest, answer.manifestSize, answer.manifestSha256, AtomicLong()) {}
        val entries = runCatching {
            val json = JSONObject(manifest.readText())
            check(json.getInt("v") == 1)
            val items = json.getJSONArray("items")
            (0 until items.length()).map {
                val item = items.getJSONObject(it)
                Triple(item.getString("name"), item.getLong("size"), item.getString("sha256"))
            }
        }.getOrNull() ?: throw Failed("files")
        // One bad name refuses them all.
        val names = entries.map { it.first }
        if (names.any { !knownItem(it) } || names.toSet().size != names.size) throw Failed("files")
        if (entries.any { it.second < 0 }) throw Failed("files")
        val total = entries.sumOf { it.second }
        if (total + SPACE_MARGIN > staging.usableSpace()) throw Failed("space")

        val copied = AtomicLong()
        val left = entries.groupingBy { partOf(it.first) }.eachCount().toMutableMap()
        ui.update { state -> state.copy(parts = PARTS.filterNot { it in left }.associateWith { "done" }) }
        for ((name, size, sha) in entries) {
            coroutineContext.ensureActive()
            val part = partOf(name)
            ui.update { it.copy(parts = it.parts + (part to "copying")) }
            fetch(epoch, name, staging.file(name), size, sha, copied) {
                val share = if (total > 0) (copied.get() * 100 / total) / 100f else 0f
                ui.update { it.copy(share = share) }
            }
            val remaining = (left[part] ?: 1) - 1
            left[part] = remaining
            if (remaining == 0) ui.update { it.copy(parts = it.parts + (part to "done")) }
        }
        return names
    }

    /** One item: a copy that stands still for half a minute is closed. */
    private suspend fun fetch(
        epoch: Long,
        name: String,
        to: File,
        size: Long,
        sha256: String,
        copied: AtomicLong,
        moved: () -> Unit,
    ) {
        val source = client.open(epoch, name) ?: throw Failed("opagent")
        var last = SystemClock.elapsedRealtime()
        val watch = scope.launch {
            while (SystemClock.elapsedRealtime() - last < STALL_MS) delay(1_000)
            runCatching { source.close() }
        }
        try {
            to.parentFile?.mkdirs()
            val digest = MessageDigest.getInstance("SHA-256")
            var got = 0L
            ParcelFileDescriptor.AutoCloseInputStream(source).let { stream ->
                stream.use { input ->
                    FileOutputStream(to).use { out ->
                        val buffer = ByteArray(64 * 1024)
                        while (true) {
                            coroutineContext.ensureActive()
                            val read = input.read(buffer)
                            if (read < 0) break
                            got += read
                            if (got > size) throw Failed("files")
                            digest.update(buffer, 0, read)
                            out.write(buffer, 0, read)
                            last = SystemClock.elapsedRealtime()
                            copied.addAndGet(read.toLong())
                            moved()
                        }
                        out.fd.sync()
                    }
                }
            }
            val hex = digest.digest().joinToString("") { "%02x".format(it) }
            if (got != size || !hex.equals(sha256, ignoreCase = true)) throw Failed("files")
        } finally {
            watch.cancel()
        }
    }

    private fun wake(on: Boolean) {
        runCatching {
            val alarms = app.getSystemService(AlarmManager::class.java) ?: return
            val target = PendingIntent.getBroadcast(
                app, 1, Intent(app, HandoverReceiver::class.java).setAction(HandoverReceiver.ACTION_WAKE),
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
            )
            if (on) {
                alarms.setAndAllowWhileIdle(
                    AlarmManager.ELAPSED_REALTIME_WAKEUP, SystemClock.elapsedRealtime() + WAKE_MS, target,
                )
            } else {
                alarms.cancel(target)
            }
        }
    }

    /** A fresh process for work that needs every store closed; `Handover` owns how a restart is done. */
    private fun restartProcess() {
        Handover.restart(app)
    }

    companion object {
        const val REQUEST_DIALOG = 90
        val PARTS = listOf("settings", "pictures", "notes", "gym")
        private val REASONS = setOf(
            "recording", "approval_waiting", "action_running", "silent_on", "safe_mode", "busy",
        )
    }
}
