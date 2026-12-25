package com.folio.launcher.next.pages

import android.app.Activity
import android.content.Context
import android.os.SystemClock
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import android.view.accessibility.AccessibilityManager
import com.folio.launcher.HomeViewModel
import com.folio.launcher.data.BoardSession
import com.folio.launcher.data.Delivery
import com.folio.launcher.data.FieldInput
import com.folio.launcher.data.HomeLink
import com.folio.launcher.data.HomeUiState
import com.folio.launcher.data.PeekAsk
import com.folio.launcher.data.PeekAskKind
import com.folio.launcher.data.PeekFieldType
import com.folio.launcher.data.PeekFingerprint
import com.folio.launcher.data.SessionState
import com.folio.launcher.home.stableOrder
import com.folio.launcher.next.Bridge
import com.folio.launcher.next.Slice
import com.folio.launcher.next.wireJson
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.filterNot
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.launch
import kotlinx.serialization.Serializable
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull

// The Sessions page and the docket. Nothing here talks to OpenCode: every read and POST is HomeViewModel's, through the
// docket coordinator, with its fingerprints and its one-answer-at-a-time rule. Nothing of a session is logged.
// The slices and commands are tabled in the build plan under Contract A.

private const val PEEKED = 31
/** A press was not passed on: the docket offers it again. */
private const val REFUSED = 32

private const val HOLD_MS = 800L
/** The docket ignores presses that began this soon after it opened. */
private const val EARLY_MS = 350L
private const val UNDO_MS = 3_000L
/** A release is given this long to turn out to be a press on Undo before a quick answer goes. */
private const val SETTLE_MS = 100L
/** A key's command arrives within this of the key. */
private const val KEY_MS = 1_000L
private const val RECHECK_MS = 5_000L
private const val TICK_MS = 30_000L

/** The finger on the interface, historical samples included. Main thread writes. */
private object Press {
    val down = MutableStateFlow(false)
    var began = 0L
    var ended = 0L
    var slipped = false
    private var x = 0f
    private var y = 0f

    /** [left] is called once per press, when a sample first leaves the slop round the down point. */
    fun see(e: MotionEvent, slop: Float, left: () -> Unit) {
        fun sample(atX: Float, atY: Float) {
            val dx = atX - x
            val dy = atY - y
            if (!slipped && dx * dx + dy * dy > slop * slop) {
                slipped = true
                left()
            }
        }
        when (e.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                x = e.x
                y = e.y
                began = e.eventTime
                ended = 0L
                slipped = false
                down.value = true
            }
            MotionEvent.ACTION_MOVE -> {
                for (i in 0 until e.historySize) sample(e.getHistoricalX(i), e.getHistoricalY(i))
                sample(e.x, e.y)
            }
            MotionEvent.ACTION_POINTER_DOWN -> slipped = true
            MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                sample(e.x, e.y)
                if (e.actionMasked == MotionEvent.ACTION_CANCEL) slipped = true
                ended = e.eventTime
                down.value = false
            }
        }
    }

    fun heldFully(now: Long) = began > 0L && !slipped && (if (ended > 0L) ended else now) - began >= HOLD_MS
}

/** When a key that presses a button last went down. Main thread only. */
private var keyAt = 0L

internal fun seeKey(e: KeyEvent) {
    val presses = e.keyCode == KeyEvent.KEYCODE_ENTER || e.keyCode == KeyEvent.KEYCODE_NUMPAD_ENTER ||
        e.keyCode == KeyEvent.KEYCODE_DPAD_CENTER || e.keyCode == KeyEvent.KEYCODE_SPACE
    if (presses && e.action == KeyEvent.ACTION_DOWN && e.repeatCount == 0) keyAt = e.eventTime
}

/** Every touch on the interface, from the window's dispatch, before Blood merges the moves of a frame. */
internal fun seeTouch(context: Context, e: MotionEvent, slipped: () -> Unit) =
    Press.see(e, ViewConfiguration.get(context).scaledTouchSlop.toFloat(), slipped)

private data class Undo(val open: String, val label: String)

/** The Undo row, and what the page says became of the last quick answer. */
private data class Bar(val undo: Undo? = null, val told: String = "", val failed: String = "") {
    /** A failure outlives the answers queued after it, until the page is left. */
    fun said() = listOf(failed, told).filter { it.isNotEmpty() }.distinct().joinToString("\n")
}

private val bar = MutableStateFlow(Bar())

/** The interface says the Sessions page is in front with nothing over it: the only place Undo can be seen. */
private var seen = false

/** One typed reply and what became of it, kept past its docket. In memory only, never logged. */
private data class Reply(val n: Long, val words: String, val state: String)

private val replies = MutableStateFlow<Map<String, Reply>>(emptyMap())
private var replyCount = 0L

/**
 * A request whose answer may or may not have arrived. No button answers it again until a read begun after that result
 * still shows it open, unchanged. `state` is "checking", "failed" (the last read) or "gone".
 */
private data class Doubt(val open: String, val root: String, val ask: String, val print: String, val state: String)

private val doubts = MutableStateFlow<Map<String, Doubt>>(emptyMap())

private fun doubtOf(all: Map<String, Doubt>, open: String, ask: String, print: String) =
    all["$open/$ask"]?.takeIf { it.print == print }

private fun doubt(open: String, root: String, ask: String, print: String, result: Delivery) {
    if (result == Delivery.Unknown) doubts.value += "$open/$ask" to Doubt(open, root, ask, print, "checking")
}

/** Counts docket presses, so that the same failure twice is still news to the interface. */
private val presses = MutableStateFlow(0L)

/** The docket and request last sent to the interface, and when that began: presses count from then. */
@Volatile
private var shownKey = ""

@Volatile
private var shownAt = 0L

@Serializable
private data class Row(
    val n: Long, val open: String, val root: String, val title: String, val project: String, val line: String,
    val since: String, val unread: Boolean, val failed: Boolean,
    val ask: String, val print: String, val quick: String, val decline: String,
)

@Serializable
private data class Board(
    val link: String, val held: Boolean, val waiting: List<Row>, val running: List<Row>,
    val finished: List<Row>, val undo: String, val undoLabel: String, val told: String,
)

@Serializable
private data class Option(val value: String, val label: String)

@Serializable
private data class Field(
    val title: String, val detail: String, val type: String, val required: Boolean, val custom: Boolean,
    val options: List<Option>,
)

@Serializable
private data class Ask(
    val id: String, val kind: String, val title: String, val print: String, val resources: String,
    val message: String, val cut: Boolean, val answerable: Boolean, val approvable: Boolean, val fields: List<Field>,
)

@Serializable
private data class Docket(
    val open: String = "", val title: String = "", val project: String = "", val state: String = "",
    val loading: Boolean = false, val failed: Boolean = false, val said: String = "", val notice: String = "",
    val busy: Boolean = false, val installed: Boolean = false, val asks: List<Ask> = emptyList(),
    val asksFailed: Boolean = false, val presses: Long = 0, val replyN: Long = 0, val replyState: String = "",
    val replyWords: String = "",
    /** "" or why the request up has no buttons: "checking" or "failed". */
    val check: String = "",
)

@Serializable
private data class Peeked(val open: String, val said: String, val ask: String, val failed: Boolean)

private fun age(now: Long, since: Long): String {
    val minutes = ((now - since) / 60_000L).coerceAtLeast(0L)
    return when {
        minutes < 1L -> "now"
        minutes < 60L -> "$minutes min"
        else -> "${minutes / 60L} h ${minutes % 60L} min"
    }
}

/** One number for each session, for as long as the app runs: what a press on its row says. Main thread only. */
private val numbers = HashMap<String, Long>()

private fun row(b: BoardSession, now: Long, doubted: Map<String, Doubt>): Row {
    val doubt = b.quickAnswer?.let { doubtOf(doubted, b.openId, it.askId, it.fingerprint) }
    val quick = b.quickAnswer.takeIf { doubt == null }
    val line = if (doubt != null) {
        if (doubt.state == "failed") "Couldn't check your answer yet. Open it to see." else "Checking your answer…"
    } else when (b.state) {
        SessionState.NeedsYou -> b.stepLine ?: b.askHeadline ?: "Asking…"
        SessionState.Working -> b.nowLine ?: "Working"
        else -> b.saidLine.orEmpty()
    }
    val since = when (b.state) {
        SessionState.NeedsYou -> b.waitingSinceMs
        SessionState.Working -> b.startedMs ?: b.sinceMs
        else -> b.finishedMs ?: b.sinceMs
    }
    return Row(
        numbers.getOrPut(b.openId + "/" + b.rootId) { numbers.size + 1L }, b.openId, b.rootId, b.title, b.project.orEmpty(), line, since?.let { age(now, it) }.orEmpty(), b.unread,
        b.state == SessionState.Failed, quick?.askId.orEmpty(), quick?.fingerprint.orEmpty(),
        quick?.primaryLabel.orEmpty(), quick?.declineLabel.orEmpty(),
    )
}

/** Rows keep the places they had; see [stableOrder]. */
private class Places(private val newAtTop: Boolean) {
    private var order = emptyList<String>()
    fun of(rows: List<BoardSession>): List<BoardSession> {
        val byId = rows.associateBy { it.rootId }
        order = stableOrder(order, byId.keys.toList(), newAtTop)
        return order.mapNotNull(byId::get)
    }
}

private inline fun <reified T : Any> json(code: Int, values: kotlinx.coroutines.flow.Flow<T>): Slice<T> =
    Slice(code, values) { wireJson.encodeToString(it).toByteArray() }

/** Both slices stand still while a finger is down, so nothing moves or changes under it. */
internal fun sessionSlices(model: HomeViewModel): Array<Slice<*>> {
    val waiting = Places(newAtTop = false)
    val running = Places(newAtTop = false)
    val finished = Places(newAtTop = true)
    val ticks = flow {
        while (true) {
            emit(System.currentTimeMillis())
            delay(TICK_MS)
        }
    }
    val answered = combine(bar, doubts) { shown, doubted -> shown to doubted }
    val board = combine(model.state, answered, Press.down, ticks) { s, more, down, _ -> Triple(s, more, down) }
        .filterNot { it.third }
        .map { (s, more, _) ->
            val (shown, doubted) = more
            val now = System.currentTimeMillis()
            // A board that is not being read keeps the ages it had when it was.
            val at = if (s.homeLink == HomeLink.Live || s.openCodeReadAtMs <= 0L) now else s.openCodeReadAtMs
            Board(
                link = link(s),
                held = s.passHeld,
                waiting = waiting.of(s.sessionGroups.waiting).map { row(it, at, doubted) },
                running = running.of(s.sessionGroups.running).map { row(it, at, doubted) },
                finished = finished.of(s.sessionGroups.finished).map { row(it, at, doubted) },
                undo = shown.undo?.open.orEmpty(),
                undoLabel = shown.undo?.label.orEmpty(),
                told = shown.said(),
            )
        }
    val news = combine(replies, presses, doubts) { sent, count, doubted -> Triple(sent, count, doubted) }
    val docket = combine(model.state, Press.down, news) { s, down, more -> Triple(s, down, more) }
        .filterNot { it.second }
        .map { (s, _, more) ->
            val (sent, count, doubted) = more
            // A session dropped from a live board takes its words with it.
            if (s.homeLink == HomeLink.Live && !s.boardPreRead) {
                val g = s.sessionGroups
                val there = (g.waiting + g.running + g.finished).mapTo(HashSet()) { it.openId }
                if (replies.value.keys.any { it !in there }) replies.value = replies.value.filterKeys { it in there }
            }
            val d = docket(s)
            val reply = sent[d.open]
            val first = d.asks.firstOrNull()
            val check = first?.let { doubtOf(doubted, d.open, it.id, it.print)?.state }
                ?.let { if (it == "failed") it else "checking" }.orEmpty()
            // Buttons that come back after a check start the clock again.
            val key = listOf(d.open, first?.id.orEmpty(), first?.print.orEmpty(), check.isEmpty()).joinToString("\u0000")
            if (key != shownKey) {
                shownAt = SystemClock.uptimeMillis()
                shownKey = key
            }
            d.copy(
                presses = count, replyN = reply?.n ?: 0L, replyState = reply?.state.orEmpty(),
                replyWords = reply?.words.orEmpty(), check = check,
            )
        }
    return arrayOf(json(Bridge.SESSIONS, board), json(Bridge.PEEK, docket))
}

private fun link(s: HomeUiState) = when (s.homeLink) {
    HomeLink.NotSet -> "not_set"
    HomeLink.Live -> if (s.boardPreRead) "stale" else "live"
    is HomeLink.Offline -> "offline"
    is HomeLink.NotAnswering -> "not_answering"
    HomeLink.Refused -> "refused"
}

private fun docket(s: HomeUiState): Docket {
    val p = s.peek ?: return Docket()
    return Docket(
        open = p.openId,
        title = p.title,
        project = p.project,
        state = p.state.name.lowercase(),
        loading = p.loading,
        failed = p.failed,
        said = p.said,
        notice = p.notice?.text.orEmpty(),
        busy = p.sendingId.isNotEmpty() || p.awaitingRefresh,
        installed = p.openInstalled,
        asks = p.asks.map(::ask),
        asksFailed = p.asksFailed,
    )
}

private fun ask(a: PeekAsk): Ask {
    val d = a.display()
    return Ask(
        id = d.id,
        kind = if (d.kind == PeekAskKind.Permission) "permission" else "question",
        title = d.title,
        print = PeekFingerprint.of(d),
        resources = d.resources.text,
        message = d.message.text,
        cut = d.resources.more || d.message.more || d.fields.any { it.description.more },
        answerable = d.answerable,
        approvable = d.approvable,
        fields = d.fields.map { view ->
            val f = view.field
            Field(
                f.title, view.description.text,
                when (f.type) {
                    PeekFieldType.Boolean -> "bool"
                    PeekFieldType.Multiselect -> "multi"
                    PeekFieldType.Text -> "text"
                },
                f.required != false, f.custom, f.options.map { Option(it.value, it.label) },
            )
        },
    )
}

/** The page's commands. Main thread only. Each is one press, carried out at most once and never retried. */
internal class SessionCommands(
    private val activity: Activity,
    private val view: View,
    private val model: HomeViewModel,
    private val scope: CoroutineScope,
    private val post: (Int, ByteArray) -> Unit,
) {
    private var openedAt = 0L
    private var pending: Job? = null
    private var peeking: Job? = null
    /** The quick answer that has left, until the next one is queued. */
    private var gone: Gone? = null
    /** The session whose docket this page last opened. */
    private var opened = ""

    private class Gone(val label: String, val title: String) {
        var result: Delivery? = null
        var late = false

        fun said(): String {
            val early = if (late) "Too late to undo. " else ""
            return when (result) {
                null -> "$early“$label” is on its way."
                Delivery.Sent -> "${early}Sent: “$label”."
                Delivery.NotSent, Delivery.Refused -> "Not sent: “$label” to $title. Open the session to answer."
                Delivery.Unknown -> "${early}Couldn't tell if “$label” to $title was sent. Check in OpenCode."
            }
        }
    }

    init {
        Press.down.value = false
        scope.launch {
            while (true) {
                doubts.first { all -> all.values.any { it.state != "gone" } }
                // Only while on screen, as every read of OpenCode is.
                if (view.isShown && view.windowVisibility == View.VISIBLE) {
                    for ((key, d) in doubts.value) if (d.state != "gone") recheck(key, d)
                }
                delay(RECHECK_MS)
            }
        }
    }

    private val reader: Boolean
        get() = (activity.getSystemService(Context.ACCESSIBILITY_SERVICE) as AccessibilityManager).isTouchExplorationEnabled

    private suspend fun recheck(key: String, d: Doubt) {
        val asks = model.readAsks(d.open, d.root)
        // Another uncertain result since this read began needs a read of its own.
        if (doubts.value[key] !== d) return
        if (asks == null) {
            if (d.state != "failed") doubts.value += key to d.copy(state = "failed")
            return
        }
        val still = asks.firstOrNull { it.id == d.ask }
        if (still == null) doubts.value += key to d.copy(state = "gone") else doubts.value -= key
    }

    /** One docket answer: refused while the last one to this request is in doubt. */
    private inline fun answer(c: JsonObject, meant: Boolean, send: (String, String, (Delivery) -> Unit) -> Boolean) {
        val open = c.text("open")
        val ask = c.text("ask")
        val print = c.text("print")
        val root = model.state.value.peek?.rootId.orEmpty()
        pass(meant && mature(open) && current(c) && doubtOf(doubts.value, open, ask, print) == null) {
            send(ask, print) { result -> doubt(open, root, ask, print, result) }
        }
    }

    fun run(c: JsonObject) {
        val open = c.text("open")
        when (c.text("do")) {
            "s_open" -> find(open, c.text("root"))?.let {
                opened = it.openId
                openedAt = SystemClock.uptimeMillis()
                model.openPeek(it)
            }
            // A tap beside a docket that has only just risen is the tap that opened it.
            "s_close" -> model.closePeek()
            "s_peek" -> peek(open, c.text("root"))
            "s_peek_end" -> peeking?.cancel()
            "s_hold" -> {
                if (!model.state.value.passHeld) drop("Asks are held for later.")
                model.togglePassHeld()
            }
            "s_opencode" -> if (mature(open)) model.openSession(activity, open)
            "s_quick" -> quick(c)
            "s_undo" -> undoQuick()
            "s_seen" -> {
                seen = c.text("by") == "1"
                // What was said has been seen; what happens while away is said on the way back.
                if (!seen) bar.value = bar.value.copy(told = "", failed = "")
            }
            "s_answer" -> answer(c, true) { ask, print, done -> model.sendFormAnswer(ask, print, inputs(c), done) }
            "s_deny" -> answer(c, true) { ask, print, done -> model.answerPermission(ask, print, false, done) }
            "s_approve" -> {
                // A screen reader, keyboard or switch can't hold; it is asked twice instead. A finger must have held,
                // still, all 800 ms.
                val meant = if (c.text("by") == "reader") reader || untouched() || keyed() else Press.heldFully(SystemClock.uptimeMillis())
                answer(c, meant) { ask, print, done -> model.answerPermission(ask, print, true, done) }
            }
            "s_send" -> reply(open, c.text("text").trim())
        }
    }

    /**
     * The docket on screen is this one, and the press began after it and its request had settled. A key is timed by
     * when it went down. A screen reader's press, or a switch's before any touch, is timed by when it arrives.
     */
    private fun mature(open: String): Boolean {
        if (model.state.value.peek?.openId != open) return false
        val from = maxOf(openedAt, shownAt) + EARLY_MS
        val now = SystemClock.uptimeMillis()
        return when {
            reader || untouched() -> now >= from
            keyed() -> keyAt >= from
            else -> Press.began >= from
        }
    }

    /** The request the press was drawn for is still the one the docket shows. */
    private fun current(c: JsonObject): Boolean {
        val d = model.state.value.peek?.asks?.firstOrNull()?.display() ?: return false
        return d.id == c.text("ask") && PeekFingerprint.of(d) == c.text("print")
    }

    /** No finger has come down since the docket opened, so this press was a key or a switch. */
    private fun untouched() = !Press.down.value && Press.began < openedAt

    /** The last thing pressed was a key, just now. */
    private fun keyed() = !Press.down.value && keyAt > Press.began && SystemClock.uptimeMillis() - keyAt < KEY_MS

    private inline fun pass(allowed: Boolean, act: () -> Boolean) {
        presses.value += 1
        if (!allowed || !act()) post(REFUSED, ByteArray(0))
    }

    private fun reply(open: String, words: String) {
        val peek = model.state.value.peek
        // A session that waits on something that could not be read is not offered a reply.
        val asking = peek != null && (peek.asks.isNotEmpty() || (peek.state == SessionState.NeedsYou && peek.asksFailed))
        pass(mature(open) && !asking) {
            val before = replies.value[open]
            val n = ++replyCount
            replies.value += open to Reply(n, words, "sending")
            val started = model.sendFollowUp(open, words) { result ->
                if (replies.value[open]?.n == n) {
                    val state = when (result) {
                        Delivery.Sent -> "sent"
                        Delivery.NotSent -> "failed"
                        Delivery.Refused -> "refused"
                        Delivery.Unknown -> "unknown"
                    }
                    replies.value += open to Reply(n, words, state)
                }
            }
            if (!started) replies.value = if (before == null) replies.value - open else replies.value + (open to before)
            started
        }
    }

    private fun find(open: String, root: String): BoardSession? {
        val g = model.state.value.sessionGroups
        return (g.waiting + g.running + g.finished).firstOrNull { it.openId == open && it.rootId == root }
    }

    private fun peek(open: String, root: String) {
        peeking?.cancel()
        peeking = scope.launch {
            val data = model.peekOnce(open, root)
            val answer = Peeked(
                open,
                data?.said.orEmpty(),
                data?.asks?.firstOrNull()?.display()?.let { it.title.ifEmpty { it.fields.firstOrNull()?.field?.title.orEmpty() } }.orEmpty(),
                data == null || data.saidFailed,
            )
            post(PEEKED, wireJson.encodeToString(answer).toByteArray())
        }
    }

    private fun quick(c: JsonObject) {
        if (pending?.isActive == true) return tell("Not sent: one answer at a time.")
        val session = find(c.text("open"), c.text("root"))
        val quick = session?.quickAnswer
        // Only the question the row showed.
        if (session == null || quick == null || quick.askId != c.text("ask") || quick.fingerprint != c.text("print")) {
            return tell("Not sent: that question changed.")
        }
        if (doubtOf(doubts.value, session.openId, quick.askId, quick.fingerprint) != null) {
            return tell("Not sent: still checking your last answer to that.")
        }
        val decline = c.text("by") == "decline"
        val label = (if (decline) quick.declineLabel else quick.primaryLabel) ?: return
        gone = null
        val row = Undo(session.openId, label)
        show(row)
        pending = scope.launch {
            try {
                var waited = 0L
                // Never under a finger, and not right after one: it may be on its way to Undo.
                while (waited < UNDO_MS || Press.down.value || SystemClock.uptimeMillis() - Press.ended < SETTLE_MS) {
                    delay(SETTLE_MS)
                    waited += SETTLE_MS
                    // Out of sight there is no Undo to press, so leaving at any moment drops it.
                    if (!seen || model.state.value.peek != null || !view.isShown || view.windowVisibility != View.VISIBLE) {
                        show(told = "Not sent: “$label”. You left Sessions before it went.")
                        return@launch
                    }
                }
                val going = Gone(label, session.title)
                gone = going
                show()
                val started = model.sendQuickAnswer(session, quick, decline) { result ->
                    going.result = result
                    doubt(session.openId, session.rootId, quick.askId, quick.fingerprint, result)
                    report(going)
                }
                if (!started) {
                    gone = null
                    tell("Not sent: “$label”. Another answer was still going.")
                }
            } finally {
                // Every other end has taken the row away already: this one died with its screen.
                if (bar.value.undo === row) show(told = "Not sent: “$label”. Opagent closed before it went.")
            }
        }
    }

    /** Only an answer that has not gone is undone; one that has is said to have. */
    private fun undoQuick() {
        val waiting = pending
        if (waiting?.isActive == true && gone == null) {
            waiting.cancel()
            show()
            return
        }
        gone?.let {
            it.late = true
            report(it)
        }
    }

    private fun show(undo: Undo? = null, told: String = "") {
        bar.value = bar.value.copy(undo = undo, told = told)
    }

    /** A failure is said even when another answer has been queued since; the rest only about the latest. */
    private fun report(going: Gone) {
        val failed = going.result != null && going.result != Delivery.Sent
        if (failed) {
            bar.value = bar.value.copy(failed = going.said(), told = if (gone === going) "" else bar.value.told)
        } else if (gone === going) {
            tell(going.said())
        }
    }

    /** Takes back a quick answer that is still waiting, and says why. */
    private fun drop(why: String) {
        val waiting = pending
        val label = bar.value.undo?.label ?: return
        if (waiting?.isActive != true) return
        waiting.cancel()
        show(told = "Not sent: “$label”. $why")
    }

    /** The screen is going: a docket this page opened goes with it, or it would count as being left open. */
    fun destroyed() {
        if (opened.isNotEmpty() && model.state.value.peek?.openId == opened) model.closePeek()
    }

    private fun tell(words: String) {
        bar.value = bar.value.copy(told = words)
    }

    private fun inputs(c: JsonObject): Map<Int, FieldInput> = (c["inputs"] as? JsonArray).orEmpty()
        .mapNotNull { it as? JsonObject }
        .associate { o ->
            val flag = (o["flag"] as? JsonPrimitive)?.intOrNull
            ((o["i"] as? JsonPrimitive)?.intOrNull ?: -1) to FieldInput(
                text = o.text("text"),
                picked = (o["picked"] as? JsonArray).orEmpty().mapNotNull { (it as? JsonPrimitive)?.contentOrNull },
                flag = when (flag) {
                    1 -> true
                    0 -> false
                    else -> null
                },
            )
        }

    private fun JsonObject.text(name: String) = (this[name] as? JsonPrimitive)?.contentOrNull.orEmpty()
}
