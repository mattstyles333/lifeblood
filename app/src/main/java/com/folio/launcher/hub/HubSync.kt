package com.folio.launcher.hub

import com.folio.launcher.handover.Handover
import com.folio.launcher.handover.HandoverRole
import android.content.Context
import android.os.Build
import android.os.SystemClock
import java.time.Instant
import com.folio.launcher.BuildConfig
import com.folio.launcher.data.Connectivity
import com.folio.launcher.data.Net
import com.folio.launcher.data.PrefsStore
import com.folio.launcher.phone.Tidbit
import com.folio.launcher.phone.TidbitKind
import com.folio.launcher.phone.TidbitRules
import com.folio.launcher.phone.TidbitState
import com.folio.launcher.phone.TidbitsStore
import com.folio.launcher.phone.wire
import com.folio.launcher.push.PushSetup
import com.folio.launcher.telemetry.Telemetry
import java.util.UUID
import java.util.concurrent.atomic.AtomicLong
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.async
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonPrimitive

/** The newest Settings › Hub connect attempt: only the newest may save (Disconnect aborts). */
internal object HubAttempt {
    private val newest = AtomicLong(0)

    fun begin(): Long = newest.incrementAndGet()

    fun abort() {
        newest.incrementAndGet()
    }

    fun isCurrent(attempt: Long): Boolean = newest.get() == attempt
}

/**
 * The hub link (contract v1): one sync at a time, background WorkManager scheduling, connect,
 * disconnect and the Settings status. The address and device token are read from Prefs and are
 * sent only in the Authorization header of a request to that address; nothing here logs, stores
 * elsewhere or returns them. Lines and events are applied before optional parts.
 */
internal class HubSync(
    context: Context,
    private val prefsStore: PrefsStore,
    private val tidbitsStore: TidbitsStore,
    private val connectivity: Connectivity,
    private val eventsStore: HubEventsStore,
    private val clearFeed: () -> Unit,
    private val parts: List<HubSyncPart>,
    private val clearConfig: () -> Unit,
    private val healthSource: suspend (Boolean) -> JsonObject?,
    private val tick: (String, Long) -> Unit,
    private val push: PushSetup,
    private val placeSource: () -> String? = { null },
    private val placeChangedAtMs: () -> Long = { 0L },
    private val client: HubClient = HubClient(),
    private val nowMs: () -> Long = { System.currentTimeMillis() },
) {
    private val app: Context = context.applicationContext
    private val stateStore = HubStateStore(app)
    private val snapshot = HubSnapshot(app, { background ->
        val needsBackground = background || !foreground
        healthSource(needsBackground)?.takeIf { needsBackground || foreground }
    }, placeSource, placeChangedAtMs)
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    /** Held by one sync, connect or disconnect at a time; the hand-over takes it to stop work. */
    internal val syncLock = Mutex()

    /** For the hand-over, under [syncLock]: the sync state is on disk. */
    internal fun flushState(timeoutMs: Long): Boolean = stateStore.flush(timeoutMs)

    /** Keep a cards read and its pending-event overlay together across ack and hub changes. */
    suspend fun readFeed(read: suspend () -> Unit) = syncLock.withLock { if (Handover.mayWork()) read() }

    /** Keep config edits and their cache writes serial with sync, reconnect and disconnect. */
    suspend fun editConfig(edit: suspend () -> ConfigResult): ConfigResult =
        syncLock.withLock {
            if (!Handover.mayWork()) {
                Handover.say()
                ConfigResult.Failed
            } else if (configured) edit() else ConfigResult.Failed
        }

    /** Only read by parts under syncLock. Scope receipts without storing the hub address. */
    var destinationKey: String = ""
        private set
    var requestStartMs: Long = 0
        private set

    /** Last hub server time anchored to elapsedRealtime, for approval expiry when available. */
    @Volatile
    private var serverTimeAnchorMs: Long? = null
    @Volatile
    private var serverTimeElapsedMs: Long = 0L
    private val statusLock = Any()

    @Volatile
    private var configured = false

    /** True between Opagent's onStart and onStop: shown events and fine-only location need it. */
    @Volatile
    private var foreground = false
    internal val inForeground get() = foreground

    @Volatile
    private var lastForegroundAtMs = 0L

    /** The place in the last snapshot the hub accepted; unknown after a process start or a hub change. */
    @Volatile
    private var syncedPlace: Pair<String?, Boolean> = null to false

    /** Bumped on Disconnect: an in-flight sync started before it applies nothing afterwards. */
    @Volatile
    private var generation = 0L

    /**
     * Set from a Disconnect until a Connect saves a pair: the write of the emptied pair. A sync waits for it and runs
     * nothing if it failed; once it is on disk the saved pair decides.
     */
    @Volatile
    private var forgetting: Deferred<Boolean>? = null

    /** What the visible home renderer last drew, replayed once Prefs finish loading on a cold start. */
    @Volatile
    private var lastDrawnIds: List<String> = emptyList()

    @Volatile
    private var lastQuoteDrawn = false

    private val quoteTick = MutableStateFlow(0L)
    private var quoteTickerJob: Job? = null

    private val loaded = stateStore.read()

    private val _status = MutableStateFlow(
        HubStatus(
            configured = false,
            lastSyncAtMs = loaded.lastSyncAtMs,
            linesCount = loaded.linesCount,
            result = HubResult.fromWire(loaded.lastResult),
            httpCode = loaded.lastHttpCode,
        ),
    )
    val status: StateFlow<HubStatus> = _status.asStateFlow()

    /**
     * The live agent quote's id, for the quote slot renderer to key its shown report on. It
     * re-evaluates on every store change and at each line start/expiry while in front, so a quote
     * replaced by one with the same text and author still gets its own `shown`.
     */
    val quoteId: StateFlow<String?> = combine(tidbitsStore.state, quoteTick) { snap, _ ->
        liveQuoteOf(snap.current, nowMs())?.id
    }.stateIn(scope, SharingStarted.Eagerly, liveQuoteOf(tidbitsStore.state.value.current, nowMs())?.id)

    /** Starts following Prefs: schedules the periodic sync whenever both address and token are saved. */
    fun start() {
        if (BuildConfig.TRIAL) return
        scope.launch {
            var lastOn: Boolean? = null
            prefsStore.data.collect { prefs ->
                val on = prefs.hubAddress.isNotEmpty() && prefs.hubToken.isNotEmpty()
                if (lastOn == on) return@collect
                val atStart = lastOn == null
                lastOn = on
                configured = on
                updateStatus { it.copy(configured = on) }
                if (on) {
                    HubScheduler.configure(app)
                    // Cold start: the renderer and onStart can beat the first Prefs read; replay
                    // what was drawn and the foreground sync now that the hub is known to be set.
                    if (foreground) {
                        startQuoteTicker()
                        replayShown()
                        maybeEnqueueForeground()
                    }
                } else {
                    stopQuoteTicker()
                    HubScheduler.cancel(app)
                    if (atStart) finishDisconnect()
                }
            }
        }
    }

    fun placeEvent(type: String, data: JsonObject) = phoneEvent(type, data)

    /** Queues one phone event (place or contract v2.3 event) and asks for a sync at once. */
    fun phoneEvent(type: String, data: JsonObject) {
        if (!configured) return
        val now = nowMs()
        eventsStore.enqueue(HubProtocol.phoneEvent(UUID.randomUUID().toString(), now, type, data))
        quoteTick.value = now
        // A press, a text and a missed call go at once; the rest come in bursts and share one sync.
        if (type in URGENT_EVENTS) HubScheduler.enqueueNow(app, 0L, "place") else HubScheduler.enqueueEvents(app)
    }

    /**
     * Whether a sync for queued phone events has something to say: not when nothing is queued, nor when
     * only place and line events are and the phone is back at the place the hub already has.
     */
    fun eventsNeedSync(): Boolean {
        val pending = eventsStore.pending(Int.MAX_VALUE)
        if (pending.isEmpty()) return false
        val (place, known) = syncedPlace
        if (!known || place != placeSource()) return true
        return pending.any { (it["type"] as? JsonPrimitive)?.content !in setOf("place", "line_state") }
    }

    /** When Opagent comes to the front: one expedited sync, at most once every two minutes. */
    fun onForeground() {
        foreground = true
        if (!configured) return
        startQuoteTicker()
        maybeEnqueueForeground()
    }

    private fun maybeEnqueueForeground() {
        val now = nowMs()
        val delta = now - lastForegroundAtMs
        val gap = if (eventsStore.count() > 0) FOREGROUND_GAP_MS else IDLE_FOREGROUND_GAP_MS
        if (delta in 0 until gap) return
        lastForegroundAtMs = now
        HubScheduler.enqueueNow(app, 0L, "unlock")
    }

    /** Opagent left the screen: no line counts as shown and location needs the background permission. */
    fun onBackground() {
        foreground = false
        stopQuoteTicker()
    }

    /** Wakes [quoteId] at the next line start or expiry while in front (cheap; no polling when idle). */
    private fun startQuoteTicker() {
        if (quoteTickerJob?.isActive == true) return
        quoteTickerJob = scope.launch {
            while (true) {
                // Capture the snapshot first and take the deadline from that same snapshot, so a
                // sync replacing the store in between can never leave an old deadline waiting.
                val snap = tidbitsStore.state.value
                val now = nowMs()
                quoteTick.value = now
                val next = nextTrailingTransition(snap.current, now)
                val wait = if (next != null) (next - now).coerceIn(MIN_TICK_MS, MAX_TICK_MS) else MAX_TICK_MS
                // A store change (a new quote with an earlier start) wakes the ticker to reschedule.
                withTimeoutOrNull(wait) {
                    tidbitsStore.state.first { it != snap }
                }
            }
        }
    }

    private fun stopQuoteTicker() {
        quoteTickerJob?.cancel()
        quoteTickerJob = null
    }

    private fun nextTrailingTransition(tidbits: List<Tidbit>, now: Long): Long? =
        tidbits.asSequence()
            .filter { it.kind == TidbitKind.Quote }
            .flatMap { listOfNotNull(it.startsAtMs, it.expiresAtMs).asSequence() }
            .filter { it > now }
            .minOrNull()

    /** The hub's current time from the last sync anchor, or null before any sync reply. */
    internal fun serverNow(): Instant? {
        val anchor = serverTimeAnchorMs ?: return null
        val elapsed = (SystemClock.elapsedRealtime() - serverTimeElapsedMs).coerceAtLeast(0L)
        return Instant.ofEpochMilli(anchor).plusMillis(elapsed)
    }

    private fun recordServerTime(root: JsonObject) {
        val raw = (root["server_time"] as? JsonPrimitive)?.takeIf { it.isString }?.content ?: return
        val instant = runCatching { Instant.parse(raw) }.getOrNull() ?: return
        serverTimeAnchorMs = instant.toEpochMilli()
        serverTimeElapsedMs = SystemClock.elapsedRealtime()
    }

    /** Settings › Hub: Sync now (foreground only while Opagent is actually in front). */
    fun syncNow() {
        if (!Handover.mayWork()) return Handover.say()
        scope.launch { sync("manual", background = false) }
    }

    /** Settings › Hub: what the form opens with. */
    suspend fun saved(): HubSaved {
        val prefs = prefsStore.data.first()
        return HubSaved(prefs.hubAddress, prefs.hubToken.isNotEmpty())
    }

    /**
     * Settings › Hub: Connect. Checks /health (no token), then one sync with the typed values
     * before anything is saved; only a 200 saves address + token + a stable device id and starts
     * the background sync. Every failure saves nothing.
     */
    suspend fun connect(address: String, token: String): HubConnectResult {
        if (BuildConfig.TRIAL) return HubConnectResult.Cancelled
        if (!Handover.mayWork()) return HubConnectResult.Refused(Handover.refusal())
        val attempt = HubAttempt.begin()
        val url = HubProtocol.parseAddress(address) ?: return HubConnectResult.BadAddress
        val saved = prefsStore.data.first()
        // Never both: without a pair of its own, Opagent leaves the hub to Lifeblood.
        if (Handover.role == HandoverRole.GIVER && Handover.takerInstalled() &&
            (saved.hubAddress.isEmpty() || saved.hubToken.isEmpty())
        ) {
            return HubConnectResult.Refused("Lifeblood is installed · connect the hub there, or uninstall it first.")
        }
        // The same rule from Lifeblood's side: the hub is free only once Opagent has handed over.
        if (Handover.role == HandoverRole.TAKER && Handover.giverInstalled() && Handover.giverHanded?.invoke() != true) {
            return HubConnectResult.Refused("Opagent is still in charge · bring it over first, or uninstall it.")
        }
        val typed = token.trim()
        val secret = when {
            typed.isNotEmpty() -> typed
            url == saved.hubAddress -> saved.hubToken
            else -> ""
        }
        if (secret.isEmpty()) return HubConnectResult.MissingToken
        if (!HubAttempt.isCurrent(attempt)) return HubConnectResult.Cancelled

        when (val health = client.health(url)) {
            HubHealth.Ok -> Unit
            HubHealth.NotHub -> return HubConnectResult.NotHub
            is HubHealth.Status -> return HubConnectResult.Status(health.code)
            HubHealth.Unreachable -> {
                if (noNetwork()) return HubConnectResult.NoNetwork
                return HubConnectResult.Unreachable(hostOf(url))
            }
        }
        if (!HubAttempt.isCurrent(attempt)) return HubConnectResult.Cancelled

        // A different hub must never receive the old hub's queued events or versions: the request
        // goes out empty, and the old files are cleared only once the new hub accepted it. The
        // whole sync and the Prefs write hold the sync Mutex, so a queued sync can never send the
        // new hub's state to the old address or overwrite it between the two.
        val fresh = url != saved.hubAddress
        val deviceId = saved.hubDeviceId.ifEmpty { UUID.randomUUID().toString() }
        var ackNeeded = false
        val result = syncLock.withLock {
            if (!HubAttempt.isCurrent(attempt)) return@withLock HubConnectResult.Cancelled
            if (!Handover.mayWork()) return@withLock HubConnectResult.Refused(Handover.refusal())
            val outcome = performSync(
                address = url,
                token = secret,
                deviceIdParam = deviceId,
                trigger = "manual",
                background = false,
                fresh = fresh,
                expectedGeneration = generation,
                connectAttempt = attempt,
            )
            if (!HubAttempt.isCurrent(attempt)) return@withLock HubConnectResult.Cancelled
            when (outcome) {
                is HubSyncOutcome.Ok -> {
                    generation++
                    forgetting = null
                    configured = true
                    updateStatus { it.copy(configured = true) }
                    lastForegroundAtMs = nowMs()
                    HubScheduler.configure(app)
                    ackNeeded = parts.any { it.takeAckRequest() }
                    val lines = "${outcome.linesCount} ${if (outcome.linesCount == 1) "line" else "lines"}"
                    HubConnectResult.Connected(lines)
                }
                HubSyncOutcome.Refused -> HubConnectResult.RefusedToken
                HubSyncOutcome.NoNetwork -> HubConnectResult.NoNetwork
                HubSyncOutcome.Unreachable -> HubConnectResult.Unreachable(hostOf(url))
                HubSyncOutcome.Failed -> HubConnectResult.SaveFailed
                is HubSyncOutcome.Http -> HubConnectResult.Status(outcome.code)
                HubSyncOutcome.NotConfigured -> HubConnectResult.Cancelled
            }
        }
        if (ackNeeded) HubScheduler.enqueueWake(app, "ack")
        return result
    }

    /**
     * Settings › Hub: Disconnect — stops the background sync and forgets the pair and hub state.
     * The emptied pair is written at once, so that a process death can't undo it. The file clear
     * waits for any sync in flight (the same Mutex), so a late reply can never restore the old
     * hub's state afterwards.
     */
    fun disconnect() {
        if (!Handover.mayWork()) return Handover.say()
        HubAttempt.abort()
        // Before the generation: a sync that reads the new one also sees this.
        val mine = scope.async { forgetPair() }
        forgetting = mine
        generation++
        configured = false
        syncedPlace = null to false
        lastForegroundAtMs = 0L
        stopQuoteTicker()
        HubScheduler.cancel(app)
        updateStatus { HubStatus(configured = false) }
        // Not once a Connect has saved a pair again, or a later Disconnect has taken over.
        // Nor behind a freeze that got the lock first: that keeps what it copied, and the next start in
        // charge finishes this.
        scope.launch { syncLock.withLock { if (forgetting === mine && Handover.mayWork()) forget() } }
    }

    /** False: a Disconnect still isn't on disk, so a restart now could bring the hub back. */
    suspend fun disconnectStored(): Boolean {
        val write = forgetting ?: return true
        if (write.await()) return true
        // The retry waits for a Connect in hand: one that saved a pair has cleared the flag, and its pair stays.
        return syncLock.withLock {
            val now = forgetting
            now == null || now.await() || forgetPair()
        }
    }

    private suspend fun forgetPair(): Boolean = try {
        // The mark goes in the same write, so that a Disconnect cut short is finished at the next start.
        prefsStore.update { it.copy(hubAddress = "", hubToken = "", hubForgetOwed = true) }
        true
    } catch (e: CancellationException) {
        throw e
    } catch (_: Exception) {
        false
    }

    /** Only under syncLock. The sync state and the mark go last: they show that the rest may still be there. */
    private suspend fun forget() {
        clearFeed()
        eventsStore.clear()
        clearConfig()
        val pushGone = runCatching { push.clear() }.isSuccess
        forgetPair()
        if (pushGone) {
            stateStore.clear()
            try {
                prefsStore.update { it.copy(hubForgetOwed = false) }
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                // Still marked: the next start goes over it again.
            }
        }
        updateStatus { HubStatus(configured = false) }
    }

    /** At process start with no pair saved: a Disconnect the last process didn't live to finish. */
    private fun finishDisconnect() {
        scope.launch {
            syncLock.withLock {
                // Not while another app is in charge, or an import is still arriving.
                if (!Handover.mayWork()) return@withLock
                val prefs = runCatching { prefsStore.data.first() }.getOrNull() ?: return@withLock
                val paired = prefs.hubAddress.isNotEmpty() && prefs.hubToken.isNotEmpty()
                if (!paired && (prefs.hubForgetOwed || stateStore.read().lastSyncAtMs != null)) forget()
            }
        }
    }

    /**
     * A home line was tapped or dismissed: queue its `line_state` event (and a `routine_check` for
     * the routine day when a `check:` line was tapped), and ask for a sync 10 seconds from now.
     */
    fun onLineState(lineId: String, state: TidbitState, line: Tidbit?, atMs: Long) {
        if (!Handover.mayWork()) return Handover.say()
        val action = line?.action
        if (state == TidbitState.Tapped && action != null && action.startsWith("check:")) {
            val itemId = action.removePrefix("check:")
            if (itemId.isNotEmpty()) tick(itemId, atMs)
        }
        if (!configured) return
        eventsStore.enqueue(HubProtocol.lineStateEvent(UUID.randomUUID().toString(), atMs, lineId, state.wire))
        HubScheduler.enqueueNow(app, EVENT_SYNC_DELAY_MS, "unlock")
    }

    fun recordWake(atMs: Long) = queueEvent(HubProtocol.wakeEvent(UUID.randomUUID().toString(), atMs))

    fun recordCheck(item: String, date: String, done: Boolean, atMs: Long) =
        queueEvent(HubProtocol.routineCheckEvent(UUID.randomUUID().toString(), atMs, item, date, done))

    fun recordCard(id: String, state: String) =
        queueEvent(HubProtocol.cardStateEvent(UUID.randomUUID().toString(), nowMs(), id, state))

    private fun queueEvent(event: JsonObject) {
        // A cold Done broadcast can arrive before the first Prefs emission.
        if (!configured && stateStore.read().lastSyncAtMs == null) return
        eventsStore.enqueue(event)
        HubScheduler.enqueueNow(app, EVENT_SYNC_DELAY_MS, "unlock")
    }

    /**
     * The home's visible line renderer drew these line ids (the rows within its font-scale limit)
     * while Opagent is in front: queues one `line_state: shown` per line id, once. Lines received
     * in Settings, on another page, while locked or in the background wait until drawn; a cold
     * start before Prefs load replays the last drawn set when Prefs arrive.
     */
    fun onLinesDrawn(lineIds: List<String>, now: Long = nowMs()) {
        lastDrawnIds = lineIds
        if (!configured || !foreground) return
        for (id in lineIds) {
            eventsStore.shownOnce(id, now)
        }
    }

    fun onLinesHidden() {
        lastDrawnIds = emptyList()
    }

    /** The home drew the quote slot: reports the live agent quote's id shown, once, if there is one. */
    fun onQuoteDrawn(now: Long = nowMs()) {
        lastQuoteDrawn = true
        if (!configured || !foreground) return
        recordQuoteShown(now)
    }

    fun onQuoteHidden() {
        lastQuoteDrawn = false
    }

    private fun replayShown(now: Long = nowMs()) {
        for (id in lastDrawnIds) eventsStore.shownOnce(id, now)
        if (lastQuoteDrawn) recordQuoteShown(now)
    }

    private fun recordQuoteShown(now: Long) {
        val quote = liveQuoteOf(tidbitsStore.state.value.current, now) ?: return
        eventsStore.shownOnce(quote.id, now)
    }

    private fun liveQuoteOf(tidbits: List<Tidbit>, now: Long): Tidbit? = runCatching {
        TidbitRules.quote(TidbitRules.live(tidbits, now, placeSource()))
    }.getOrNull()

    /** One sync at a time, from the worker, Sync now or Connect. Prefs are read under the Mutex. */
    suspend fun sync(trigger: String, background: Boolean): HubSyncOutcome {
        if (BuildConfig.TRIAL) return HubSyncOutcome.NotConfigured
        val outcome = syncLock.withLock {
            val pushAsked = HubScheduler.onSyncStarted()
            // Read before the pair: a Disconnect from here on makes this sync stale.
            val since = generation
            if (forgetting?.await() == false) return@withLock HubSyncOutcome.NotConfigured
            val prefs = runCatching { prefsStore.data.first() }.getOrNull()
                ?: return@withLock HubSyncOutcome.NotConfigured
            if (prefs.hubAddress.isEmpty() || prefs.hubToken.isEmpty()) {
                return@withLock HubSyncOutcome.NotConfigured
            }
            performSync(
                address = prefs.hubAddress,
                token = prefs.hubToken,
                deviceIdParam = prefs.hubDeviceId,
                trigger = trigger,
                background = background,
                fresh = false,
                expectedGeneration = since,
                pushAsked = pushAsked,
            )
        }
        // The lock is released: a `do` item that ran or resolved (or acks over budget) asks for one
        // more ack sync; it never cancels a running one.
        val ackNeeded = outcome is HubSyncOutcome.Ok && parts.any { it.takeAckRequest() }
        HubScheduler.onSyncFinished(app)
        if (ackNeeded) HubScheduler.enqueueWake(app, "ack")
        if (outcome is HubSyncOutcome.Ok) com.folio.launcher.notebook.NotesOutbox.flush(app)
        return outcome
    }

    private suspend fun performSync(
        address: String,
        token: String,
        deviceIdParam: String,
        trigger: String,
        background: Boolean,
        fresh: Boolean,
        expectedGeneration: Long,
        connectAttempt: Long? = null,
        pushAsked: Boolean = false,
    ): HubSyncOutcome {
        // Handed over or being copied: nothing is sent and nothing applied.
        if (!Handover.mayWork()) return HubSyncOutcome.NotConfigured
        if (noNetwork()) {
            recordFailure(HubResult.NoNetwork, null, trigger)
            return HubSyncOutcome.NoNetwork
        }
        updateStatus { it.copy(syncing = true) }
        return try {
            val now = nowMs()
            val state = if (fresh) HubState() else stateStore.read()
            val events = if (fresh) emptyList() else eventsStore.pending(MAX_EVENTS_PER_SYNC)
            // Location needs the background permission whenever Opagent is not actually in front.
            val locationBackground = background || !foreground
            val deviceId = deviceIdParam.ifEmpty { UUID.randomUUID().toString() }
            val model = runCatching { Build.MODEL }.getOrNull()
            val version = runCatching { BuildConfig.VERSION_NAME }.getOrDefault("")
            destinationKey = HubProtocol.destinationKey(address)
            // An ack sync may omit the snapshot: the hub carries `capabilities` forward.
            // A push or a press asks for where the phone is now; other syncs may reuse a recent fix.
            val freshFix = pushAsked || trigger == "push" || trigger == "manual"
            val currentSnapshot =
                if (trigger == "ack") null else snapshot.build(trigger, locationBackground, now, freshFix)
            val fields = withContext(Dispatchers.IO) {
                buildMap<String, JsonElement> {
                    parts.eachPart { putAll(it.requestFields(fresh)) }
                }
            }
            // Push token only when it changed since the hub last accepted it; a new hub's first
            // sync sends none (the old hub's token belongs to the old project).
            // After a return the hub holds the other app's token and our cached versions are stale.
            val returning = Handover.returnPending()
            if (returning) push.forgetSent()
            val pushToken = if (fresh) null else push.tokenToSend()
            fun buildRequest(snapshotToSend: JsonObject?, eventsToSend: List<JsonObject>): JsonObject =
                HubProtocol.syncRequest(
                    deviceId = deviceId,
                    appVersion = version,
                    model = model,
                    sentAtMs = now,
                    linesVersion = state.linesVersion.takeIf { it.isNotEmpty() && !returning },
                    fields = fields,
                    snapshot = snapshotToSend,
                    events = eventsToSend,
                    pushToken = pushToken,
                )
            var sentEvents = events
            var sentSnapshot = currentSnapshot
            // The 256 KB request limit counts acks and events as well as the snapshot: drop the
            // snapshot first, then keep only the oldest events that fit (the rest stay queued).
            var requestBytes = HubProtocol.encodeRequestIfFits(buildRequest(currentSnapshot, sentEvents))
            if (requestBytes == null) {
                if (sentSnapshot != null) {
                    sentSnapshot = null
                    requestBytes = HubProtocol.encodeRequestIfFits(buildRequest(null, sentEvents))
                }
                while (requestBytes == null && sentEvents.isNotEmpty()) {
                    var count = sentEvents.size * 3 / 4
                    if (count >= sentEvents.size) count = sentEvents.size - 1
                    sentEvents = events.take(count.coerceAtLeast(0))
                    requestBytes = HubProtocol.encodeRequestIfFits(buildRequest(null, sentEvents))
                }
            }
            val finalBytes = requestBytes ?: HubProtocol.encodeRequest(buildRequest(null, sentEvents))
            // Disconnected while the request was being made: nothing is sent.
            if (expectedGeneration != generation) return HubSyncOutcome.NotConfigured
            requestStartMs = SystemClock.elapsedRealtime()
            val reply = client.sync(address, token, finalBytes)
            when (reply) {
                is HubPost.Ok -> {
                    // Disconnected (or a new hub connected) while this sync was in flight: apply nothing.
                    if (expectedGeneration != generation || (connectAttempt != null && !HubAttempt.isCurrent(connectAttempt))) {
                        return HubSyncOutcome.NotConfigured
                    }
                    val parsed = HubProtocol.parseSyncResponse(reply.body)
                    if (parsed == null) {
                        recordFailure(HubResult.Http, 200, trigger)
                        return HubSyncOutcome.Failed
                    }
                    recordServerTime(parsed.raw)
                    // The `moved` rule: the return's hub time is on disk before anything is applied.
                    if (Handover.returnPending()) {
                        val time = (parsed.raw["server_time"] as? JsonPrimitive)?.content
                            ?.let { runCatching { Instant.parse(it) }.getOrNull() }
                        if (time == null || !Handover.saveReturnTime(time)) {
                            recordFailure(HubResult.Http, 200, trigger)
                            return HubSyncOutcome.Failed
                        }
                    }
                    val outcome = applyResponse(parsed, sentEvents, now, trigger, fresh, pushToken)
                    sentSnapshot?.let {
                        syncedPlace = (it["place"] as? JsonPrimitive)?.content to true
                    }
                    if (connectAttempt != null) {
                        if (!HubAttempt.isCurrent(connectAttempt)) return HubSyncOutcome.NotConfigured
                        try {
                            if (fresh) withContext(Dispatchers.IO) { clearConfig() }
                            // Asked again inside the write: a Disconnect's own write must not be followed by this one.
                            // Not cancellable, so that a saved pair always clears the flag a retry reads.
                            withContext(NonCancellable) {
                                prefsStore.update {
                                    if (!HubAttempt.isCurrent(connectAttempt)) return@update it
                                    it.copy(
                                        hubAddress = address, hubToken = token, hubDeviceId = deviceId,
                                        hubForgetOwed = false,
                                    )
                                }
                                if (HubAttempt.isCurrent(connectAttempt)) forgetting = null
                            }
                        } catch (e: CancellationException) {
                            throw e
                        } catch (e: Exception) {
                            return HubSyncOutcome.Failed
                        }
                    }
                    withContext(Dispatchers.IO) {
                        parts.eachPart { if (generation == expectedGeneration) it.apply(parsed.raw, fresh) }
                    }
                    outcome
                }
                HubPost.Unauthorized -> {
                    recordFailure(HubResult.Refused, 401, trigger)
                    HubSyncOutcome.Refused
                }
                is HubPost.Status -> {
                    recordFailure(HubResult.Http, reply.code, trigger)
                    HubSyncOutcome.Http(reply.code)
                }
                HubPost.Unreachable -> {
                    recordFailure(HubResult.Unreachable, null, trigger)
                    HubSyncOutcome.Unreachable
                }
            }
        } finally {
            updateStatus { it.copy(syncing = false) }
        }
    }

    private suspend fun applyResponse(
        response: HubResponse,
        sentEvents: List<JsonObject>,
        now: Long,
        trigger: String,
        fresh: Boolean,
        sentPushToken: String?,
    ): HubSyncOutcome {
        val sentIds = sentEvents.mapNotNull { obj ->
            (obj["id"] as? JsonPrimitive)?.takeIf { it.isString }?.content
        }.toSet()
        // Only a 200 removes the events sent; anything queued meanwhile stays. A new hub's first
        // accepted sync drops the old hub's queue and shown ids.
        if (fresh) {
            clearFeed()
            eventsStore.clear()
        } else if (sentIds.isNotEmpty()) {
            withContext(Dispatchers.IO) {
                try {
                    parts.forEach { it.beforeAck(response.raw, sentEvents) }
                    eventsStore.acknowledge(sentIds)
                } catch (e: Exception) {
                    currentCoroutineContext().ensureActive()
                    Telemetry.warn("hub.cache", attrs = mapOf("error" to e.javaClass.simpleName))
                }
            }
        }

        if (sentPushToken != null) push.markAccepted(sentPushToken)
        runCatching { push.applyFromSync(HubProtocol.parsePush(response.raw), fresh) }
            .onFailure { Telemetry.warn("hub.push", attrs = mapOf("error" to it.javaClass.simpleName)) }

        var newLinesVersion: String? = null
        response.lines?.let { block ->
            val accepted = ArrayList<Tidbit>()
            for (item in block.items) {
                val tidbit = TidbitRules.accept(item, now, hubLine = true).tidbit ?: continue
                accepted += tidbit
            }
            tidbitsStore.replace(accepted, now, limit = TidbitsStore.MAX_STORED_LINES)
            newLinesVersion = block.version
        }

        val live = TidbitRules.live(tidbitsStore.state.value.current, now, placeSource())
        val linesCount = live.size
        stateStore.update {
            it.copy(
                linesVersion = newLinesVersion ?: if (fresh) "" else it.linesVersion,
                lastSyncAtMs = now,
                linesCount = linesCount,
                lastResult = HubResult.Ok.wire,
                lastHttpCode = 200,
            )
        }
        updateStatus {
            it.copy(lastSyncAtMs = now, linesCount = linesCount, result = HubResult.Ok, httpCode = 200)
        }
        note(
            trigger = trigger,
            result = HubResult.Ok,
            httpCode = 200,
            lines = linesCount,
            sent = sentEvents.size,
            accepted = response.acceptedEvents,
        )
        return HubSyncOutcome.Ok(linesCount, sentEvents.size, response.acceptedEvents)
    }

    private fun recordFailure(result: HubResult, httpCode: Int?, trigger: String) {
        stateStore.update {
            it.copy(lastResult = result.wire, lastHttpCode = httpCode)
        }
        updateStatus { it.copy(result = result, httpCode = httpCode) }
        note(trigger = trigger, result = result, httpCode = httpCode, lines = null, sent = null, accepted = null)
    }

    private fun noNetwork(): Boolean {
        if (connectivity.network.value != Net.None) return false
        connectivity.refresh()
        return connectivity.network.value == Net.None
    }

    private fun hostOf(url: String): String =
        runCatching { java.net.URI(url).host }.getOrNull()?.takeIf { it.isNotBlank() } ?: url

    private fun updateStatus(transform: (HubStatus) -> HubStatus) {
        synchronized(statusLock) { _status.value = transform(_status.value) }
    }

    /** `hub.sync`: a result name, status codes and counts only — never the address, token or content. */
    private fun note(
        trigger: String,
        result: HubResult,
        httpCode: Int?,
        lines: Int?,
        sent: Int?,
        accepted: Int?,
    ) {
        val attrs = buildMap<String, Any> {
            put("trigger", trigger)
            put("result", result.wire)
            httpCode?.let { put("http_status", it) }
            lines?.let { put("lines", it) }
            sent?.let { put("events_sent", it) }
            accepted?.let { put("events_accepted", it) }
        }
        if (result == HubResult.Ok) {
            Telemetry.event("hub.sync", attrs)
        } else {
            Telemetry.warn("hub.sync", null, attrs)
        }
    }

    private companion object {
        const val FOREGROUND_GAP_MS = 2L * 60 * 1000
        const val IDLE_FOREGROUND_GAP_MS = 5L * 60 * 1000
        val URGENT_EVENTS = setOf("place_set", "sms", "call_missed")
        const val EVENT_SYNC_DELAY_MS = 10_000L
        const val MAX_EVENTS_PER_SYNC = 200
        const val MIN_TICK_MS = 250L
        const val MAX_TICK_MS = 60_000L
    }
}
