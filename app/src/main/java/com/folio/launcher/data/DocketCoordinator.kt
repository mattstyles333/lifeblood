package com.folio.launcher.data

import com.folio.launcher.quiet.quiet
import android.content.Context
import android.os.SystemClock
import com.folio.launcher.FolioApp
import com.folio.launcher.HomeViewModel
import com.folio.launcher.HomeViewModel.Companion.OPENCODE_TICK_MS
import com.folio.launcher.HomeViewModel.ExtraState
import com.folio.launcher.telemetry.Telemetry
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/**
 * Coordinates the peek docket and its OpenCode actions off [com.folio.launcher.HomeViewModel].
 */
internal class DocketCoordinator(
    private val app: FolioApp,
    private val scope: CoroutineScope,
    private val prefsStore: PrefsStore,
    private val extra: MutableStateFlow<ExtraState>,
    private val openCode: OpenCodeCoordinator,
    private val onSeenChanged: (Map<String, Long>) -> Unit,
) {
    /**
     * The peek's own read lock, never the board's (brief folio-7-fix note 1): at most one peek
     * fetch in flight, and the poll never waits on it. The client's GETs are quiet, so the two
     * readers share only the immutable base URL/auth and the concurrent directory cache.
     */
    private val peekLock = Mutex()

    private class CachedRead(val ticket: Long, val root: String, val expires: Long, val data: PeekData)
    private val previews = mutableMapOf<String, CachedRead>()

    /** Runs in the held card's scope. Share the docket lock, never its open/refresh path. */
    suspend fun peekOnce(openId: String, rootId: String): PeekData? = peekLock.withLock {
        val board = extra.value
        val pair = board.openCodePair ?: return null
        if (board.openCodeLink != OpenCodeLink.Ok || app.connectivity.network.value == Net.None ||
            board.peek != null
        ) return null
        val now = SystemClock.elapsedRealtime()
        previews.values.removeAll { it.ticket != board.openCodeTicket || it.expires <= now }
        previews[openId]?.takeIf { it.root == rootId }?.let { return it.data }
        val data = openCode.clientFor(pair.first, pair.second).peek(openId, rootId).data ?: return null
        if (extra.value.openCodePair != pair || extra.value.peek != null) return null
        if (!data.saidFailed && !data.asksFailed) {
            previews[openId] = CachedRead(board.openCodeTicket, rootId, SystemClock.elapsedRealtime() + 15_000L, data)
        }
        data
    }

    /**
     * What a session is asking, read now: never from a cache, so it began after the call. Null when it could not be
     * read whole.
     */
    suspend fun readAsks(openId: String, rootId: String): AsksRead = peekLock.withLock {
        val board = extra.value
        if (board.openCodeLink == OpenCodeLink.Unauthorized) return AsksRead(null, refused = true)
        val pair = board.openCodePair ?: return AsksRead(null)
        if (app.connectivity.network.value == Net.None) return AsksRead(null)
        val fetch = openCode.clientFor(pair.first, pair.second).peek(openId, rootId)
        val refused = fetch.link == OpenCodeLink.Unauthorized
        val data = fetch.data ?: return AsksRead(null, refused)
        if (extra.value.openCodePair != pair || data.asksFailed) AsksRead(null, refused) else AsksRead(data.asks)
    }

    /** Starts the open card's reads again, by hand, after they stopped. */
    fun rereadPeek() {
        val card = extra.value.peek ?: return
        peekJob?.cancel()
        extra.update { it.copy(peek = it.peek?.copy(stopped = false, loading = true)) }
        // A subagent's card is read after the board, and a refused password stopped the board poll: ask again.
        if (card.rootId != card.openId && extra.value.openCode == null &&
            extra.value.openCodeLink == OpenCodeLink.Unauthorized
        ) {
            extra.update { it.copy(openCodeLink = null) }
            openCode.pollNow()
        }
        peekJob = scope.launch { peekLoop() }
    }

    /** The loop is ending on a refused password with the card still up: the card must not promise a read. */
    private fun markPeekStopped() {
        extra.update { it.copy(peek = it.peek?.copy(stopped = true, loading = false)) }
    }

    /** The peek card's own read: cancelled when the card closes and when Opagent stops. */
    private var peekJob: Job? = null

    /**
     * The open card's one whole-tree totals read (brief ind-2b, spec 5): started with the card and
     * cancelled with it, so a slow tree never outlives the sheet it was read for.
     */
    private var peekTotalsJob: Job? = null

    /**
     * The answer on its way, if any (brief folio-8-fix note 3): one in flight for the whole app,
     * set synchronously at the press and cleared in the launched job's `finally`. No lock: a press
     * while it is set is refused instead of queued.
     */
    private var answerInFlight: AnswerTicket? = null

    /** Every card gets a new token, so an answer can only write back to the card it came from. */
    private var peekSerial = 0L

    /**
     * The finished run an open card was showing when it opened (brief sh-1f note 8): the card's own
     * token, the root and that run's finish. A card opened on a live or asking row has none, so a
     * finish it never showed can never be marked read through it.
     */
    private var peekSeen: PeekSeen? = null

    /** One card's finished run: which card, and the pair [markSeen] takes. */
    private data class PeekSeen(val token: Long, val rootId: String, val finishedMs: Long)

    /** Where one answer came from: its card instance, and the server it was built for. */
    private data class AnswerTicket(
        val token: Long,
        val openId: String,
        val rootId: String,
        val url: String,
        val password: String,
    )

    /**
     * The row and destination pairs that have buzzed, and when each was last on a board as
     * NeedsYou (elapsedRealtime). One that stops needing you is forgotten only after [BUZZ_GRACE_MS]
     * without a NeedsYou board (brief folio-7c): a flicker to Working and back must not buzz again.
     */
    private val buzzed = HashMap<Pair<String, String>, Long>()

    /**
     * Swipe-to-answer on a simple waiting ticket (called only after the 3 s Undo bar expires):
     * sends one validated form reply with the exact fingerprint shown, never retried. False means
     * nothing was started; [done] hears what became of one that was.
     */
    fun sendQuickAnswer(
        session: BoardSession,
        quick: QuickAnswer,
        decline: Boolean = false,
        done: (Delivery) -> Unit = {},
    ): Boolean {
        val pair = extra.value.openCodePair ?: return false
        if (answerInFlight != null) return false
        val answer = buildJsonObject {
            if (decline) {
                val boolVal = quick.declineBool ?: return false
                put(quick.fieldKey, boolVal)
            } else {
                when {
                    quick.primaryBool != null -> put(quick.fieldKey, quick.primaryBool)
                    quick.primaryText != null -> put(quick.fieldKey, quick.primaryText)
                    else -> return false
                }
            }
        }
        val ticket = AnswerTicket(-1L, session.openId, session.rootId, pair.first, pair.second)
        answerInFlight = ticket
        scope.launch {
            var delivery = Delivery.NotSent
            try {
                val latest = runCatching { prefsStore.data.first() }.getOrNull() ?: return@launch
                if (latest.openCodeUrl != pair.first || latest.openCodePassword != pair.second) return@launch
                val client = openCode.clientFor(pair.first, pair.second)
                // From here it may have left, whatever stops this.
                delivery = Delivery.Unknown
                val outcome = runCatching {
                    client.replyForm(session.openId, quick.askId, quick.fingerprint, answer)
                }.getOrDefault(AnswerOutcome.Unknown)
                delivery = delivery(outcome)
                if (outcome == AnswerOutcome.Unauthorized) {
                    openCode.noteUnauthorized()
                    return@launch
                }
                if (outcome is AnswerOutcome.Sent) FolioBuzz.tear(app)
                // Only the line about this same request: another send's doubt stays.
                if (outcome is AnswerOutcome.Sent) {
                    unseen.remove(LineKey(pair.first, session.rootId, session.openId, quick.askId))
                }
                if (uncertain(outcome)) {
                    holdUnseen(pair.first, session.rootId, PeekNotice(quick.askId, UNSURE, session.openId))
                }
                if (changes(outcome)) {
                    client.reprobeNextTick()
                    openCode.wake()
                }
            } finally {
                answerInFlight = null
                done(delivery)
            }
        }
        return true
    }

    private fun delivery(outcome: AnswerOutcome): Delivery = when {
        outcome is AnswerOutcome.Sent -> Delivery.Sent
        uncertain(outcome) -> Delivery.Unknown
        outcome == AnswerOutcome.Unreachable || outcome == AnswerOutcome.NotSet ||
            outcome == AnswerOutcome.ServerChanged -> Delivery.NotSent
        else -> Delivery.Refused
    }

    /** It may have arrived: no reply, or a 5xx, which a proxy can send after OpenCode already has the request. */
    private fun uncertain(outcome: AnswerOutcome): Boolean =
        outcome == AnswerOutcome.Unknown || (outcome is AnswerOutcome.Refused && outcome.status >= 500)

    /** One request's line: two sessions under one root never share it. */
    private data class LineKey(val url: String, val rootId: String, val sessionId: String, val askId: String)

    /** "Couldn't tell" lines the owner may not have seen: each docket opened on that root shows the oldest one. */
    private val unseen = LinkedHashMap<LineKey, PeekNotice>()

    /** The line the open card has drawn, so closing that card doesn't keep it for a second showing. */
    private var shownNotice: PeekNotice? = null

    /**
     * True when the screen calls [noticeShown]. Next's doesn't (it shares this class), so there a kept line counts as
     * shown once a card opens with it; without that it would come back on every opening.
     */
    var reportsDrawn = false

    /** The docket drew [notice] on the card [token]. */
    fun noticeShown(token: Long, notice: PeekNotice) {
        val card = extra.value.peek?.takeIf { it.token == token } ?: return
        shownNotice = notice
        val url = card.server?.url ?: extra.value.openCodePair?.first ?: return
        unseen.remove(LineKey(url, card.rootId, notice.sessionId, notice.askId))
    }

    /**
     * Keeps the card's "couldn't tell" line if it was never drawn, before the card goes or another line takes its
     * place: a session can leave the board right after its reply.
     */
    private fun keepUnshown() {
        val card = extra.value.peek ?: return
        val notice = card.notice?.takeIf { it.text == UNSURE && it != shownNotice } ?: return
        val url = card.server?.url ?: extra.value.openCodePair?.first ?: return
        unseen[LineKey(url, card.rootId, notice.sessionId, notice.askId)] = notice
    }

    /** Puts [notice] on the open card for that session, or keeps it for the next one opened. */
    private fun holdUnseen(url: String, rootId: String, notice: PeekNotice) {
        val card = extra.value.peek
        if (openCode.started && card != null && card.rootId == rootId) {
            keepUnshown()
            extra.update { it.copy(peek = it.peek?.copy(notice = notice)) }
        } else {
            unseen[LineKey(url, rootId, notice.sessionId, notice.askId)] = notice
        }
    }

    /**
     * The peek card's button: that session in the OpenCode app, or nothing when it isn't installed
     * (contract §4). Nothing here can throw into Home. Opening the session is reading it, so its
     * finished run is marked seen (brief sh-1, behaviour 8).
     */
    fun openSession(host: Context, sessionId: String) {
        OpenCodeApp.open(host, sessionId)
        extra.value.peek?.let { markPeekSeen(it.token) }
    }

    /**
     * A hold on a session (a rail mark or headline, a pass row, a board row): that session straight
     * in the OpenCode app, no docket. Opening it is reading it, so a finished run is marked seen
     * (brief sh-1, behaviour 8), as the docket's button does. With no OpenCode app to take it the
     * hold opens the docket instead, so it never does nothing.
     */
    fun openInOpenCode(host: Context, session: BoardSession) {
        if (!OpenCodeApp.open(host, session.openId)) {
            openPeek(session)
            return
        }
        session.finishedMs?.let { markSeen(session.rootId, it) }
    }

    /**
     * Marks one finished run read (brief sh-1, behaviour 8): the pair rootId + finishedMs, kept for
     * [SessionRules.SEEN_KEEP_MS] so the store can't grow, and a re-run that finishes again has a
     * new finishedMs and is unread again. Only ever a local note: nothing is sent to the server.
     */
    fun markSeen(rootId: String, finishedMs: Long) {
        if (rootId.isEmpty() || finishedMs <= 0L) return
        scope.launch {
            val now = System.currentTimeMillis()
            prefsStore.update { prefs ->
                // Already seen: the card re-reads every 5 s, and an unchanged blob isn't rewritten.
                if (prefs.openCodeSeen[rootId] == finishedMs) return@update prefs
                val kept = prefs.openCodeSeen
                    .filterValues { SessionRules.ageMs(now, it) < SessionRules.SEEN_KEEP_MS }
                prefs.copy(openCodeSeen = kept + (rootId to finishedMs))
            }
            // The saved rail follows the map at once, not only on the next Ok poll's rewrite: a
            // cold start draws its first frame from disk before prefs load. Unconditional because
            // the callback is a no-op when the stored rail already matches (the "already seen" path
            // included, which heals a rail saved before this ran).
            onSeenChanged(prefsStore.data.first().openCodeSeen)
        }
    }

    /**
     * Marks the run the open card showed as read (brief sh-1f notes 8 and 9): the pair captured at
     * the tap, and only for the card that captured it — never the root's latest finish.
     */
    private fun markPeekSeen(token: Long) {
        val seen = peekSeen ?: return
        if (seen.token != token) return
        markSeen(seen.rootId, seen.finishedMs)
    }

    /**
     * A tap on the rail (brief folio-7): the peek card for that row's session, not the app. The card
     * is drawn from the row at once and filled by [peekLoop]; opening it while another is open
     * replaces it (and cancels the read for the one before).
     */
    fun openPeek(session: BoardSession): Long {
        peekJob?.cancel()
        peekJob = null
        peekTotalsJob?.cancel()
        peekTotalsJob = null
        val installed = runCatching {
            OpenCodeApp.installed(app.packageManager) != null
        }.getOrDefault(false)
        val token = ++peekSerial
        peekSeen = session.finishedMs?.let { PeekSeen(token, session.rootId, it) }
        if (session.stepLine != null) markPeekSeen(token)
        keepUnshown()
        val url = extra.value.openCodePair?.first
        val kept = unseen.keys.firstOrNull { it.url == url && it.rootId == session.rootId }?.let { unseen.remove(it) }
        shownNotice = kept.takeUnless { reportsDrawn }
        extra.update {
            it.copy(
                peek = SessionPeek(
                    openId = session.openId,
                    rootId = session.rootId,
                    title = session.title,
                    state = session.state,
                    sinceMs = session.sinceMs,
                    openInstalled = installed,
                    readAtMs = System.currentTimeMillis(),
                    token = token,
                    notice = kept,
                ),
            )
        }
        peekJob = scope.launch { peekLoop() }
        // The totals line is the running and finished docket's own (brief ind-2c note 1): a waiting
        // ticket never reads one.
        if (session.state != SessionState.NeedsYou) {
            peekTotalsJob = scope.launch { readPeekTotals(token, session) }
        }
        return token
    }

    /** The card's drag down, a tap outside it, Back, or Home: the read stops with it. */
    fun closePeek() {
        keepUnshown()
        peekJob?.cancel()
        peekJob = null
        peekTotalsJob?.cancel()
        peekTotalsJob = null
        peekSeen = null
        extra.update { if (it.peek == null) it else it.copy(peek = null) }
    }

    /**
     * The docket's one totals read (brief ind-2b, spec 5): the whole tree's tokens and cost from
     * [OpenCodeClient.sessionTotals], off the main thread and under the peek's own lock, written to
     * the card it was started for and no other. A null tree — no pair, a refused or lost read, a
     * list too long to sum — falls back to the row's own tokens and cost, and to no subagent count;
     * with neither, no line at all. Nothing here throws into Home.
     */
    private suspend fun readPeekTotals(token: Long, session: BoardSession) {
        val prefs = try {
            prefsStore.data.first()
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            return
        }
        val tree = if (prefs.openCodeUrl.isEmpty() || prefs.openCodePassword.isEmpty()) {
            null
        } else {
            try {
                // Not under `peekLock` (brief ind-2c note 3): a slow tree paginating its children
                // must never hold up the docket's own 5 s read. One extra quiet client, off main.
                openCode.clientFor(prefs.openCodeUrl, prefs.openCodePassword).sessionTotals(session.rootId)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                null
            }
        }
        // The fallback: the row's own pair, and no subagents part (only the tree read knows a tree).
        val totals = if (tree != null) {
            PeekTotals(session.rootId, tree.tokensTotal, tree.costUsd, session.runningChildren)
        } else {
            PeekTotals(session.rootId, session.tokensTotal, session.costUsd)
        }
        // All null: nothing to say, and the line stays away rather than reading "0 tokens".
        if (totals.tokensTotal == null && totals.costUsd == null) return
        extra.update {
            val peek = it.peek
            if (peek == null || peek.token != token) it else it.copy(peek = peek.copy(totals = totals))
        }
    }

    /**
     * Send on the peek card's question (briefs folio-8 and folio-8-fix): the pure builder decides,
     * and only a valid form goes out — as one POST, only if the same form id and the fingerprint of
     * what was shown still match the server's read. Nothing here throws into Home, nothing is ever
     * retried, and a press while another answer is in flight is refused, not queued.
     */
    fun sendFormAnswer(
        askId: String,
        fingerprint: String,
        inputs: Map<Int, FieldInput>,
        done: (Delivery) -> Unit = {},
    ): Boolean {
        val peek = extra.value.peek ?: return false
        if (answerInFlight != null) {
            noticeStillSending(askId)
            return false
        }
        if (peek.sendingId.isNotEmpty() || peek.awaitingRefresh) return false
        val ask = peek.asks.firstOrNull { it.id == askId && it.kind == PeekAskKind.Question && it.display().answerable } ?: return false
        val answer = (PeekAnswer.build(ask.fields, inputs) as? PeekAnswerResult.Ready)?.answer ?: return false
        return startAnswer(ask, fingerprint, done = done) { client -> client.replyForm(ask.sessionId, ask.id, fingerprint, answer) }
    }

    /** Deny or approve a permission once (never "always"): one POST, only if id and fingerprint match. */
    fun answerPermission(
        askId: String,
        fingerprint: String,
        approve: Boolean,
        done: (Delivery) -> Unit = {},
    ): Boolean {
        val peek = extra.value.peek ?: return false
        if (answerInFlight != null) {
            noticeStillSending(askId)
            return false
        }
        if (peek.sendingId.isNotEmpty() || peek.awaitingRefresh) return false
        val ask = peek.asks.firstOrNull { it.id == askId && it.kind == PeekAskKind.Permission } ?: return false
        // Deny needs only the request id; approve also needs the whole request shown (note 5).
        val usable = ask.display().let { if (approve) it.approvable else it.answerable }
        if (!usable) return false
        return startAnswer(ask, fingerprint, done = done) { client -> client.replyPermission(ask.sessionId, ask.id, fingerprint, approve) }
    }

    /** Follow-up prompt from the docket: one POST `/prompt`, never retried. */
    fun sendFollowUp(sessionId: String, text: String, done: (Delivery) -> Unit = {}): Boolean {
        val prompt = text.trim()
        if (prompt.isEmpty()) return false
        val peek = extra.value.peek ?: return false
        if (peek.openId != sessionId) return false
        if (answerInFlight != null) {
            noticeStillSending(HomeViewModel.FOLLOWUP_ACTION_ID)
            return false
        }
        if (peek.sendingId.isNotEmpty() || peek.awaitingRefresh) return false
        val syntheticAsk = PeekAsk(kind = PeekAskKind.Question, title = "", id = HomeViewModel.FOLLOWUP_ACTION_ID, sessionId = sessionId)
        return startAnswer(
            syntheticAsk,
            "",
            kindOverride = "followup",
            sentLabel = "Sent.",
            goneLabel = "Session is no longer active.",
            done = done,
        ) { client ->
            client.sendFollowUp(sessionId, prompt)
        }
    }

    private fun startAnswer(
        ask: PeekAsk,
        fingerprint: String,
        kindOverride: String? = null,
        sentLabel: String = "Sent.",
        goneLabel: String = "Already answered.",
        done: (Delivery) -> Unit = {},
        call: suspend (OpenCodeClient) -> AnswerOutcome,
    ): Boolean {
        val peek = extra.value.peek ?: return false
        val server = peek.server ?: return false
        val kind = kindOverride ?: if (ask.kind == PeekAskKind.Permission) "permission" else "form"
        if (answerInFlight != null) {
            noticeStillSending(ask.id)
            return false
        }
        val ticket = AnswerTicket(peek.token, peek.openId, peek.rootId, server.url, server.password)
        answerInFlight = ticket
        shownNotice = null
        extra.update { state ->
            val card = state.peek ?: return@update state
            state.copy(peek = card.copy(sendingId = ask.id, notice = null))
        }
        scope.launch {
            var delivery = Delivery.Unknown
            var reported = false
            try {
                val latest = try {
                    prefsStore.data.first()
                } catch (e: CancellationException) {
                    throw e
                } catch (e: Exception) {
                    null
                }
                val sameServer = latest != null && latest.openCodeUrl == ticket.url &&
                    latest.openCodePassword == ticket.password
                val outcome = if (!sameServer) {
                    AnswerOutcome.ServerChanged
                } else {
                    try {
                        call(openCode.clientFor(ticket.url, ticket.password))
                    } catch (e: CancellationException) {
                        throw e
                    } catch (e: Exception) {
                        AnswerOutcome.Unknown
                    }
                }
                delivery = delivery(outcome)
                // Before the card changes, so that a caller's own gate is shut when it does.
                reported = true
                done(delivery)
                try {
                    applyAnswer(ticket, ask, fingerprint, kind, outcome, sentLabel, goneLabel)
                } catch (e: CancellationException) {
                    throw e
                } catch (e: Exception) {
                    answerUnknown(ticket, ask, fingerprint, kind)
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                answerUnknown(ticket, ask, fingerprint, kind)
            } finally {
                answerInFlight = null
                clearSendingId(ticket)
                if (!reported) done(delivery)
            }
        }
        return true
    }

    /** The last-resort outcome: "couldn't tell", itself unable to throw out of the launched job. */
    private suspend fun answerUnknown(ticket: AnswerTicket, ask: PeekAsk, fingerprint: String, kind: String) {
        try {
            applyAnswer(ticket, ask, fingerprint, kind, AnswerOutcome.Unknown)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            // Nothing more can be said; the card's finally clears its in-flight mark.
        }
    }

    /** Clears the card's in-flight mark when the card the ticket came from is still the open one. */
    private fun clearSendingId(ticket: AnswerTicket) {
        extra.update { state ->
            val card = state.peek
            if (card == null || card.token != ticket.token) {
                state
            } else {
                state.copy(peek = card.copy(sendingId = ""))
            }
        }
    }

    /** What the answer attempt said, what the board does next, and the one telemetry event it sends. */
    private suspend fun applyAnswer(
        ticket: AnswerTicket,
        ask: PeekAsk,
        fingerprint: String,
        kind: String,
        outcome: AnswerOutcome,
        sentLabel: String = "Sent.",
        goneLabel: String = "Already answered.",
    ) {
        // Telemetry records the attempt whatever happens to it below: names and codes only. A
        // server change and "not set" sent nothing, so they say nothing.
        if (outcome != AnswerOutcome.NotSet && outcome != AnswerOutcome.ServerChanged) {
            val result = when (outcome) {
                is AnswerOutcome.Sent -> "sent"
                is AnswerOutcome.Gone, is AnswerOutcome.NotFound, is AnswerOutcome.Changed -> "gone"
                is AnswerOutcome.Refused -> "refused"
                AnswerOutcome.Unauthorized -> "refused"
                AnswerOutcome.Unknown, AnswerOutcome.Unreachable -> "unknown"
                AnswerOutcome.NotSet, AnswerOutcome.ServerChanged -> "unknown"
            }
            val status = when (outcome) {
                is AnswerOutcome.Sent -> outcome.status
                is AnswerOutcome.Gone -> outcome.status
                is AnswerOutcome.NotFound -> outcome.status
                is AnswerOutcome.Refused -> outcome.status
                AnswerOutcome.Unauthorized -> 401
                else -> null
            }
            // Never let telemetry (or its endpoint) take the answer's bookkeeping down with it.
            runCatching {
                Telemetry.event(
                    "opencode.answer",
                    buildMap {
                        put("kind", kind)
                        put("result", result)
                        if (status != null) put("http_status", status.toString())
                    },
                )
            }
        }
        val latest = try {
            prefsStore.data.first()
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            null
        }
        val sameServer = latest != null && ticket.url.isNotEmpty() &&
            latest.openCodeUrl == ticket.url && latest.openCodePassword == ticket.password
        val sameCard = extra.value.peek?.let { it.token == ticket.token && it.openId == ticket.openId } == true
        if (outcome == AnswerOutcome.ServerChanged) {
            // Nothing was sent: say so once on the card the press came from, and leave the board be.
            if (sameCard) {
                extra.update { state ->
                    val card = state.peek ?: return@update state
                    if (card.token != ticket.token) return@update state
                    state.copy(peek = card.copy(notice = PeekNotice(ask.id, SERVER_CHANGED)))
                }
            }
            return
        }
        if (outcome == AnswerOutcome.Unauthorized) {
            // A 401 may close or change only the card the press came from; another card's is
            // dropped (telemetry only). A moved server's card is closed without stopping the new one.
            if (sameCard) {
                if (sameServer) openCode.noteUnauthorized() else closePeek()
            }
            return
        }
        if (outcome == AnswerOutcome.NotSet) {
            if (sameCard) closePeek()
            return
        }
        val text = if (uncertain(outcome)) UNSURE else when (outcome) {
            is AnswerOutcome.Sent -> sentLabel
            is AnswerOutcome.Gone -> goneLabel
            is AnswerOutcome.Changed -> "That changed. Look again."
            is AnswerOutcome.NotFound -> "Didn't go through: OpenCode no longer has that. Check there."
            is AnswerOutcome.Refused -> "OpenCode refused that (${outcome.status})."
            AnswerOutcome.Unknown -> UNSURE
            AnswerOutcome.Unreachable -> "OpenCode isn't answering."
            AnswerOutcome.Unauthorized, AnswerOutcome.NotSet, AnswerOutcome.ServerChanged -> ""
        }
        // Anything that changed the asks (or may have) makes the board re-probe on its next tick.
        if (sameServer && changes(outcome)) {
            openCode.clientFor(ticket.url, ticket.password).reprobeNextTick()
            openCode.wake()
        }
        // Only the card instance the press came from is written to, and only its own server; a
        // card closed and reopened (or a paste in between) is a different one, and is left alone,
        // except for "couldn't tell", which the owner has to see before pressing again.
        if (sameServer && uncertain(outcome) && (!sameCard || !openCode.started)) {
            holdUnseen(ticket.url, ticket.rootId, PeekNotice(ask.id, text, ask.sessionId))
        }
        if (sameCard && sameServer) {
            if (text.isNotEmpty()) keepUnshown()
            extra.update { state ->
                val card = state.peek ?: return@update state
                if (card.token != ticket.token) return@update state
                state.copy(
                    peek = card.copy(
                        sendingId = "",
                        notice = if (text.isEmpty()) card.notice else PeekNotice(ask.id, text, ask.sessionId),
                        // An uncertain outcome leaves no control live until the card re-reads.
                        awaitingRefresh = card.awaitingRefresh || uncertain(outcome),
                    ),
                )
            }
            if (changes(outcome)) refreshPeek()
        }
    }

    /** A press while another answer is in flight says so on the open card, and sends nothing. */
    private fun noticeStillSending(askId: String) {
        extra.update { state ->
            val card = state.peek ?: return@update state
            state.copy(peek = card.copy(notice = PeekNotice(askId, STILL_SENDING)))
        }
    }

    /** True when the ask may have changed on the server: the card re-reads and the board re-probes. */
    private fun changes(outcome: AnswerOutcome): Boolean = when (outcome) {
        is AnswerOutcome.Sent, is AnswerOutcome.Gone, is AnswerOutcome.Changed, is AnswerOutcome.NotFound -> true
        AnswerOutcome.Unknown -> true
        else -> uncertain(outcome)
    }

    /**
     * The card's read: at once, then every 5 s while it is open, cancelled on close and on stop.
     * It takes the same lock as the board, so the client is never touched by two reads at once.
     */
    private suspend fun peekLoop() {
        while (true) {
            if (app.connectivity.network.value == Net.None) {
                extra.update { state ->
                    val peek = state.peek ?: return@update state
                    if (!peek.loading && peek.failed) state else state.copy(peek = peek.copy(loading = false, failed = true))
                }
                app.connectivity.network.first { it != Net.None }
                if (extra.value.peek == null || extra.value.openCodeLink == OpenCodeLink.Unauthorized) return markPeekStopped()
                continue
            }
            refreshPeek()
            // The card closed, or the link was refused: this read's job is done.
            if (extra.value.peek == null || extra.value.openCodeLink == OpenCodeLink.Unauthorized) return markPeekStopped()
            val waiting = extra.value.peek?.takeIf { it.awaitingBoard }
            if (waiting == null) {
                delay(OPENCODE_TICK_MS)
            } else {
                // Read as soon as the board is there.
                extra.first {
                    it.openCode != null || it.peek?.token != waiting.token || it.openCodeLink == OpenCodeLink.Unauthorized
                }
            }
        }
    }

    /** One peek read, applied only if the card is still the one it was for. Nothing throws into Home. */
    private suspend fun refreshPeek() {
        val opened = extra.value.peek ?: return
        // A restored cross-session card has no live ask binding yet.
        val unbound = opened.rootId != opened.openId && extra.value.openCode == null
        if (unbound != opened.awaitingBoard) {
            extra.update {
                val peek = it.peek
                if (peek == null || peek.token != opened.token) it else it.copy(peek = peek.copy(awaitingBoard = unbound))
            }
        }
        if (unbound) return
        val prefs = try {
            prefsStore.data.first()
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            return
        }
        if (prefs.openCodeUrl.isEmpty() || prefs.openCodePassword.isEmpty()) {
            closePeek()
            return
        }
        val fetch = try {
            peekLock.withLock {
                openCode.clientFor(prefs.openCodeUrl, prefs.openCodePassword).peek(opened.openId, opened.rootId)
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            PeekFetch(OpenCodeLink.Unreachable, null)
        }
        // A paste while the read was on its way has its own card: this answer is another server's
        // (the poll's guard at openCodeTick). Drop it without touching the link or the board.
        val latest = try {
            prefsStore.data.first()
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            return
        }
        if (latest.openCodeUrl != prefs.openCodeUrl || latest.openCodePassword != prefs.openCodePassword) return
        val current = extra.value.peek ?: return
        if (current.token != opened.token) return
        // 404 on the session: it is gone, so the card closes instead of retrying every 5 s.
        if (fetch.gone) {
            closePeek()
            return
        }
        when (fetch.link) {
            OpenCodeLink.Ok -> {
                val data = fetch.data ?: return
                // The saved password reads again: the refusal is over.
                if (extra.value.openCodeLink == OpenCodeLink.Unauthorized) {
                    extra.update { it.copy(openCodeLink = null) }
                    openCode.pollNow()
                }
                extra.update {
                    val peek = it.peek
                    if (peek == null || peek.token != opened.token) {
                        it
                    } else {
                        it.copy(
                            peek = peek.copy(
                                project = data.project,
                                said = data.said,
                                saidSignal = data.saidSignal,
                                saidFailed = data.saidFailed,
                                asks = data.asks,
                                asksFailed = data.asksFailed,
                                readAtMs = System.currentTimeMillis(),
                                loading = false,
                                failed = false,
                                forbidden = fetch.forbidden,
                                // Only a read where both the forms and the permissions landed
                                // clears an uncertain outcome (folio-8b note 7).
                                awaitingRefresh = if (data.asksFailed) peek.awaitingRefresh else false,
                                // The server this card's data came from, for the press's ticket.
                                server = PeekServer(prefs.openCodeUrl, prefs.openCodePassword),
                            ),
                        )
                    }
                }
                // Brief sh-1f note 9: only a read that shows the run's reply marks it read.
                if (!data.saidFailed) markPeekSeen(opened.token)
            }
            // As the poll handles it: a refused password stops the reads until it is pasted again.
            OpenCodeLink.Unauthorized -> {
                openCode.noteUnauthorized()
                return
            }
            OpenCodeLink.NotSet -> closePeek()
            else -> extra.update {
                val peek = it.peek
                if (peek == null || peek.token != opened.token) it
                else it.copy(peek = peek.copy(loading = false, failed = true, forbidden = fetch.forbidden))
            }
        }
    }

    /**
     * The card's header follows the board while it is open (a row answered at the desk moves on, and
     * its asks are no longer drawn). Close a card if its row or ask destination has moved.
     */
    fun syncPeekHeader(board: SessionBoard) {
        val current = extra.value.peek ?: return
        val row = board.all.firstOrNull { it.rootId == current.rootId && it.openId == current.openId }
        if (row == null) {
            closePeek()
            return
        }
        extra.update {
            val peek = it.peek
            if (peek == null || peek.token != current.token) {
                it
            } else {
                it.copy(
                    peek = peek.copy(
                        rootId = row.rootId,
                        title = row.title,
                        state = row.state,
                        sinceMs = row.sinceMs,
                    ),
                )
            }
        }
    }

    /**
     * Brief folio-7, behaviour 1, with folio-7c's grace: a board row whose (row id, open id) pair
     * hasn't buzzed in this process, buzzes once. One buzz per board update at most, never for
     * Working/Failed/Done, never while Opagent is stopped. A row that stops needing you is
     * forgotten only after [BUZZ_GRACE_MS] of board updates without a NeedsYou row for it, so a
     * short flicker to Working and back does not buzz again, while a session answered at the desk
     * that asks again a minute later does.
     */
    fun noteBuzz(board: SessionBoard) {
        if (!openCode.started) return
        val now = SystemClock.elapsedRealtime()
        val wallNow = System.currentTimeMillis()
        val held = extra.value.passHeld
        val needingRows = board.sessions.filter { it.state == SessionState.NeedsYou }
        val needing = needingRows.map { it.rootId to it.openId }
        val fresh = needingRows.firstOrNull { row ->
            val key = row.rootId to row.openId
            if (key in buzzed) return@firstOrNull false
            // While the pass is held under the focus clip, only a RUSH ticket (15m+) breaks through.
            if (!held) true
            else row.waitingSinceMs?.let { wallNow - it >= HomeViewModel.RUSH_WAIT_MS } == true
        }?.let { it.rootId to it.openId }
        // Still waiting: its memory is kept fresh, so the grace counts from its last NeedsYou board.
        for (id in needing) if (id in buzzed) buzzed[id] = now
        // Absent from every NeedsYou row for the whole grace: forgotten, so it can buzz again.
        buzzed.entries.removeAll { (id, seenAt) -> id !in needing && now - seenAt > BUZZ_GRACE_MS }
        if (fresh == null) return
        buzzed[fresh] = now
        if (!quiet(app)) FolioBuzz.play(app)
    }

    /** Cancels the peek card's own read (the OpenCode coordinator's 401 and clear hooks). */
    fun cancelPeekJob() {
        peekJob?.cancel()
        peekJob = null
    }

    /** Cancels the open card's one totals read (the OpenCode coordinator's 401 and clear hooks). */
    fun cancelPeekTotalsJob() {
        peekTotalsJob?.cancel()
        peekTotalsJob = null
    }

    companion object {
        /** Brief folio-7c: a buzzed row id is forgotten only after this long off the NeedsYou rows. */
        private const val BUZZ_GRACE_MS = 60_000L

        /** A press while one answer is already on its way, refused rather than queued (folio-8-fix note 3). */
        private const val STILL_SENDING = "Still sending the last one."
        /** The kept line: a send that may or may not have arrived. */
        const val UNSURE = "Couldn't tell if that was sent. Check in OpenCode."
        private const val SERVER_CHANGED = "OpenCode's address changed. Open the card again."
    }
}
