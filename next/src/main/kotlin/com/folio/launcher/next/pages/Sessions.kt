package com.folio.launcher.next.pages

import android.app.Activity
import android.content.Context
import android.os.SystemClock
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import android.view.accessibility.AccessibilityManager
import com.folio.launcher.BuildConfig
import com.folio.launcher.HomeViewModel
import com.folio.launcher.data.BoardSession
import com.folio.launcher.data.Delivery
import com.folio.launcher.data.DocketCoordinator
import com.folio.launcher.data.FieldInput
import com.folio.launcher.data.HomeLink
import com.folio.launcher.data.HomeUiState
import com.folio.launcher.data.OpenCodeApp
import com.folio.launcher.data.PeekAsk
import com.folio.launcher.data.PeekAskKind
import com.folio.launcher.data.PeekFieldType
import com.folio.launcher.data.PeekFingerprint
import com.folio.launcher.data.SessionRules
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
import kotlinx.coroutines.flow.update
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

/** When a key that presses a button last went down, and the one that is still down. Main thread only. */
private var keyAt = 0L
private var keyDown = 0

private fun presses(code: Int) = code == KeyEvent.KEYCODE_ENTER || code == KeyEvent.KEYCODE_NUMPAD_ENTER ||
    code == KeyEvent.KEYCODE_DPAD_CENTER || code == KeyEvent.KEYCODE_SPACE || code == KeyEvent.KEYCODE_BUTTON_A

/**
 * True for a key event the interface must not get: a repeat of a held key, or another pressing key while one is down.
 * So every press it counts began after the last was let go. A text field keeps its repeats. Safe to ask twice.
 */
internal fun swallowKey(e: KeyEvent, typing: Boolean): Boolean {
    if (!presses(e.keyCode)) return false
    if (typing) {
        if (e.action == KeyEvent.ACTION_UP && keyDown == e.keyCode) keyDown = 0
        return false
    }
    if (e.action == KeyEvent.ACTION_DOWN) {
        if (e.repeatCount > 0 || (keyDown != 0 && keyDown != e.keyCode)) return true
        keyDown = e.keyCode
        keyAt = e.eventTime
    } else if (e.action == KeyEvent.ACTION_UP) {
        if (keyDown != 0 && keyDown != e.keyCode) return true
        keyDown = 0
    }
    return false
}

/** An up can be lost with the window's focus. */
internal fun forgetKeys() {
    keyDown = 0
}

/** Every touch on the interface, from the window's dispatch, before Blood merges the moves of a frame. */
internal fun seeTouch(context: Context, e: MotionEvent, slipped: () -> Unit) =
    Press.see(e, ViewConfiguration.get(context).scaledTouchSlop.toFloat(), slipped)

private data class Undo(val open: String, val label: String)

/**
 * What went wrong with an answer to one request. One that may or may not have arrived ([unknown]) stays until a newer
 * read settles it or the docket says it; any other until the page is left.
 */
private data class Failure(
    val open: String, val ask: String, val print: String,
    /** [words] names the session, for the top of the page; [own] is for its row, under the title. */
    val words: String, val own: String, val unknown: Boolean,
) {
    val key get() = "$open\u0000$ask\u0000$print"
}

/** The Undo row, what the page says became of the last quick answer, and each request's own failure. */
private data class Bar(
    val undo: Undo? = null, val told: String = "", val failed: Map<String, Failure> = emptyMap(),
    /** "Show N earlier" was pressed, this visit. */
    val earlier: Boolean = false,
)

private val bar = MutableStateFlow(Bar())

private fun fail(f: Failure) = bar.update { it.copy(failed = it.failed + (f.key to f)) }

/** Takes away the failures [which] picks. */
private fun unfail(which: (Failure) -> Boolean) = bar.update { it.copy(failed = it.failed.filterValues { f -> !which(f) }) }

/** The unknown line about this request has been answered for: by a read, or by the docket saying it. */
private fun settled(open: String, ask: String, print: String) =
    unfail { it.unknown && it.open == open && it.ask == ask && it.print == print }

/** A session off the board keeps only what may or may not have arrived. */
private fun <T> Map<String, T>.stillThere(there: Set<String>, unknown: (T) -> T?): Map<String, T> =
    mapNotNull { (open, had) -> (if (open in there) had else unknown(had))?.let { open to it } }.toMap()

/** The sessions that have a row now; a failure about any other is said at the top. */
private var listed = emptySet<String>()

/** The interface says the Sessions page is in front with nothing over it: the only place Undo can be seen. */
private var seen = false

/**
 * The last reply to a session, or the last answer to one of its requests, and what became of it: kept past its docket,
 * in memory only, never logged. [n] orders them. The publisher and the main thread both write, so only with `update`.
 */
private data class Outcome(val n: Long, val state: String, val words: String = "", val ask: String = "", val print: String = "")

/** Oldest first: the last reply, and before it up to two of unknown fate (and any still on their way). */
private val replies = MutableStateFlow<Map<String, List<Outcome>>>(emptyMap())
private val answers = MutableStateFlow<Map<String, Outcome>>(emptyMap())
private var sends = 0L

/** The last of [answers] for each session, kept after its row has left. Main thread only. */
private val answered = HashMap<String, Outcome>()

/** Why a session asked for by its id is not on the board. */
internal fun notFound(state: HomeUiState) =
    if (state.homeLink == HomeLink.Live && !state.boardPreRead) "That session is no longer listed."
    else "Couldn't find that session. The list hasn't been read just now."

/** Where the count of answers stands now, for [answeredSince]. */
internal fun answerMark() = sends

/** Whether the owner answered [open] here after [mark], and it was not turned back. */
internal fun answeredSince(open: String, mark: Long) =
    answered[open]?.let { it.n > mark && (it.state == "sending" || it.state == "sent" || it.state == "unknown") } == true

/** Whether the OpenCode app is there to open a session in, as the docket's button asks. */
private val appThere = MutableStateFlow(false)

/** "sending" never replaces its own result, and nothing replaces a later one. */
private fun MutableStateFlow<Map<String, Outcome>>.note(open: String, outcome: Outcome) {
    val had = answered[open]?.n ?: 0L
    if (had < outcome.n || (had == outcome.n && outcome.state != "sending")) answered[open] = outcome
    update { all ->
        val last = all[open]?.n ?: 0L
        if (last < outcome.n || (last == outcome.n && outcome.state != "sending")) all + (open to outcome) else all
    }
}

/** As [note], but a later reply doesn't make an unknown one forgotten. */
private fun noteReply(open: String, outcome: Outcome) = replies.update { all ->
    val list = all[open].orEmpty()
    if (outcome.state == "sending" && list.any { it.n == outcome.n }) return@update all
    val merged = (list.filter { it.n != outcome.n } + outcome).sortedBy { it.n }
    val older = merged.dropLast(1)
    val kept = older.filter { it.state == "sending" } + older.filter { it.state == "unknown" }.takeLast(2)
    all + (open to kept.sortedBy { it.n } + merged.last())
}

/** The owner closed an earlier line. The latest reply is never taken. */
private fun forgetReply(open: String, n: Long) = replies.update { all ->
    val list = all[open] ?: return@update all
    all + (open to list.filter { it.n != n || it === list.last() })
}

private fun state(result: Delivery) = when (result) {
    Delivery.Sent -> "sent"
    Delivery.NotSent -> "failed"
    Delivery.Refused -> "refused"
    Delivery.Unknown -> "unknown"
}

/**
 * A request whose answer may or may not have arrived. No button answers it again until a read begun after that result
 * still shows it open, unchanged. `state` is "checking", "failed" (the last read), "refused" (the password) or
 * "gone". [url] is the server's address.
 */
private data class Doubt(
    val open: String, val root: String, val ask: String, val print: String, val state: String,
    val title: String, val url: String,
)

private val doubts = MutableStateFlow<Map<String, Doubt>>(emptyMap())

private fun doubtOf(all: Map<String, Doubt>, open: String, ask: String, print: String) =
    all["$open/$ask"]?.takeIf { it.print == print }

private fun doubt(d: Doubt, result: Delivery) {
    if (result == Delivery.Unknown) doubts.value += "${d.open}/${d.ask}" to d
}

/** Counts docket presses, so that the same failure twice is still news to the interface. */
private val presses = MutableStateFlow(0L)

/** The docket and request last sent to the interface, and when that began: presses count from then. */
@Volatile
private var shownKey = ""

/** The last answer the docket said was sent, by its count: it is not said again as an earlier request's. */
private var saidSent = 0L

@Volatile
private var shownAt = 0L

@Serializable
private data class Row(
    val n: Long, val open: String, val root: String, val title: String, val project: String, val line: String,
    val since: String, val unread: Boolean, val failed: Boolean,
    val ask: String, val print: String, val quick: String, val decline: String,
    /** What went wrong with an answer to this session, "" for nothing. */
    val note: String,
    /** The oldest ask, once it has waited [HomeViewModel.RUSH_WAIT_MS]. */
    val rush: Boolean,
)

@Serializable
private data class Board(
    val link: String, val held: Boolean, val waiting: List<Row>, val running: List<Row>,
    val finished: List<Row>, val undo: String, val undoLabel: String, val told: String,
    /** "Last seen 4m ago" while OpenCode can't be read, else "". */
    val seen: String,
    /** Finished more than a day ago and folded away. */
    val earlier: Int,
    /** A line at the top may or may not have arrived: command `s_clear` takes it down. */
    val clear: Boolean,
    /** The OpenCode app is installed. */
    val app: Boolean,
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
private data class Earlier(val n: Long, val words: String)

@Serializable
private data class Docket(
    val open: String = "", val title: String = "", val project: String = "", val state: String = "",
    val loading: Boolean = false, val read: String = "", val said: String = "",
    val busy: Boolean = false, val installed: Boolean = false, val asks: List<Ask> = emptyList(),
    val asksFailed: Boolean = false, val presses: Long = 0, val replyN: Long = 0, val replyState: String = "",
    val replyWords: String = "",
    /** "" or why the request up has no buttons: "checking", "failed" or "gone". */
    val check: String = "",
    /** The last answer to the request up, or to any when none is up; [past] is one to another request. */
    val answer: String = "", val past: String = "",
    val earlier: List<Earlier> = emptyList(),
    /** The link was refused the password (401). */
    val refused: Boolean = false,
    /** The last read got a 403. */
    val forbidden: Boolean = false,
    /** An earlier send from here may not have arrived, and no line above says so. */
    val kept: Boolean = false,
)

@Serializable
private data class Peeked(val open: String, val said: String, val ask: String, val failed: Boolean)

private fun age(now: Long, since: Long): String {
    val minutes = ((now - since) / 60_000L).coerceAtLeast(0L)
    return when {
        minutes < 1L -> "now"
        else -> duration(minutes.toInt())
    }
}

/** One number for each session, for as long as the app runs: what a press on its row says. Main thread only. */
private val numbers = HashMap<String, Long>()

private fun row(
    b: BoardSession, now: Long, doubted: Map<String, Doubt>, failed: Collection<Failure>, rush: String = "",
): Row {
    val doubt = b.quickAnswer?.let { doubtOf(doubted, b.openId, it.askId, it.fingerprint) }
    val quick = b.quickAnswer.takeIf { doubt == null }
    val line = if (doubt != null) {
        if (doubt.state == "failed" || doubt.state == "refused") "Couldn't check your answer yet. Open it to see." else "Checking your answer…"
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
        failed.filter { it.open == b.openId }.joinToString("\n") { it.own },
        b.openId == rush,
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
    val answered = combine(bar, doubts, appThere) { shown, doubted, app -> Triple(shown, doubted, app) }
    val board = combine(model.state, answered, Press.down, ticks) { s, more, down, _ -> Triple(s, more, down) }
        .filterNot { it.third }
        .map { (s, more, _) ->
            val (shown, doubted, app) = more
            val now = System.currentTimeMillis()
            // A board that is not being read keeps the ages it had when it was.
            val at = if (s.homeLink == HomeLink.Live || s.openCodeReadAtMs <= 0L) now else s.openCodeReadAtMs
            val g = s.sessionGroups
            // Held asks have no rows drawn.
            val drawn = (if (s.passHeld) emptyList() else g.waiting) + g.running + g.finished
            val there = drawn.mapTo(HashSet()) { it.openId }
            val failed = shown.failed.values
            // A line with no row to stand on is said at the top; one with a row only there.
            listed = there
            val loose = failed.filter { it.open !in there }
            // As Opagent's page: only the single oldest waiting ask earns RUSH.
            val rush = if (s.passHeld) null else g.waiting.filter { it.waitingSinceMs != null }
                .minByOrNull { it.waitingSinceMs!! }
                ?.takeIf { at - it.waitingSinceMs!! >= HomeViewModel.RUSH_WAIT_MS }
            val results = finished.of(g.finished)
            // Older than a day is folded, unless something is still to be said about it.
            val folded = if (shown.earlier) emptyList() else results.filter { b ->
                SessionRules.ageMs(at, b.finishedMs ?: b.sinceMs) > SessionRules.PASS_WINDOW_MS &&
                    failed.none { it.open == b.openId }
            }
            val seen = when (s.homeLink) {
                is HomeLink.Offline, is HomeLink.NotAnswering ->
                    if (s.openCodeReadAtMs <= 0L) "" else {
                        val since = age(now, s.openCodeReadAtMs)
                        if (since == "now") "Last seen just now" else "Last seen $since ago"
                    }
                else -> ""
            }
            Board(
                link = link(s),
                held = s.passHeld,
                waiting = waiting.of(s.sessionGroups.waiting)
                    .map { row(it, at, doubted, failed, rush?.openId.orEmpty()) },
                running = running.of(s.sessionGroups.running).map { row(it, at, doubted, failed) },
                finished = (results - folded.toSet()).map { row(it, at, doubted, failed) },
                undo = shown.undo?.open.orEmpty(),
                undoLabel = shown.undo?.label.orEmpty(),
                told = (loose.map { it.words } + shown.told).filter { it.isNotEmpty() }.distinct().joinToString("\n"),
                seen = seen,
                earlier = folded.size,
                clear = loose.any { it.unknown },
                app = app,
            )
        }
    val news = combine(replies, answers, presses, doubts) { sent, told, count, doubted -> News(sent, told, count, doubted) }
    val docket = combine(model.state, Press.down, news) { s, down, more -> Triple(s, down, more) }
        .filterNot { it.second }
        .map { (s, _, more) ->
            val (sent, told, count, doubted) = more
            // A session dropped from a live board takes its words with it, but for those of unknown fate.
            if (s.homeLink == HomeLink.Live && !s.boardPreRead) {
                val g = s.sessionGroups
                val there = (g.waiting + g.running + g.finished).mapTo(HashSet()) { it.openId }
                replies.update { all -> all.stillThere(there) { list -> list.filter { it.state == "unknown" }.ifEmpty { null } } }
                answers.update { all -> all.stillThere(there) { last -> last.takeIf { it.state == "unknown" } } }
            }
            val d = docket(s)
            val mine = sent[d.open].orEmpty()
            val reply = mine.lastOrNull()
            val first = d.asks.firstOrNull()
            val doubt = first?.let { doubtOf(doubted, d.open, it.id, it.print)?.state }.orEmpty()
            // A new password is in: the old refusal goes without waiting for the recheck.
            val check = if (doubt == "refused" && s.homeLink != HomeLink.Refused) "checking" else doubt
            val answer = told[d.open]
            // The docket is up and says this one: the page need not.
            if (answer?.state == "unknown") settled(d.open, answer.ask, answer.print)
            val same = first == null || (answer?.ask == first.id && answer.print == first.print)
            // Buttons that come back after a check start the clock again.
            val key = listOf(d.open, first?.id.orEmpty(), first?.print.orEmpty(), check.isEmpty()).joinToString("\u0000")
            if (key != shownKey) {
                shownAt = SystemClock.uptimeMillis()
                shownKey = key
            }
            if (same && answer?.state == "sent") saidSent = answer.n
            d.copy(
                presses = count, replyN = reply?.n ?: 0L, replyState = reply?.state.orEmpty(),
                replyWords = reply?.words.orEmpty(), check = check,
                answer = if (same) answer?.state.orEmpty() else "",
                past = if (same || (answer?.state == "sent" && answer.n == saidSent)) "" else answer?.state.orEmpty(),
                earlier = mine.dropLast(1).filter { it.state == "unknown" }.map { Earlier(it.n, it.words) },
                // The daily app's kept line, for a send this screen has no record of.
                kept = s.peek?.notice?.text == DocketCoordinator.UNSURE && answer?.state != "unknown" &&
                    mine.none { it.state == "unknown" },
            )
        }
    return arrayOf(json(Bridge.SESSIONS, board), json(Bridge.PEEK, docket))
}

private data class News(
    val replies: Map<String, List<Outcome>>, val answers: Map<String, Outcome>, val presses: Long, val doubts: Map<String, Doubt>,
)

private fun link(s: HomeUiState) = when (s.homeLink) {
    HomeLink.NotSet -> "not_set"
    HomeLink.Live -> if (s.boardPreRead) "stale" else "live"
    is HomeLink.Offline -> "offline"
    is HomeLink.NotAnswering -> "not_answering"
    HomeLink.Refused -> "refused"
}

private fun docket(s: HomeUiState): Docket {
    val refused = s.homeLink == HomeLink.Refused
    val p = s.peek ?: return Docket(refused = refused)
    return Docket(
        open = p.openId,
        title = p.title,
        project = p.project,
        state = p.state.name.lowercase(),
        loading = p.loading,
        refused = refused,
        forbidden = p.forbidden,
        read = when {
            p.stopped || refused -> "stopped"
            p.awaitingBoard -> "waiting"
            p.loading -> "loading"
            // A card holds its server only once a read has worked.
            p.server == null -> "never"
            p.failed -> "failed"
            else -> "ok"
        },
        said = p.said,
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
    /** The docket this page last opened. */
    private var opened = 0L

    private class Gone(val label: String, val title: String, val open: String, val ask: String, val print: String) {
        var result: Delivery? = null
        var late = false

        fun said(titled: Boolean = true): String {
            val to = if (titled) " to $title" else ""
            val early = if (late) "Too late to undo. " else ""
            return when (result) {
                null -> "$early“$label” is on its way."
                Delivery.Sent -> "${early}Sent: “$label”."
                Delivery.NotSent -> "Not sent: “$label”$to. Open the session to answer."
                Delivery.Refused -> "$early“$label”$to didn't go through. Open the session to check."
                Delivery.Unknown -> "${early}Couldn't tell if “$label”$to was sent. Check in OpenCode."
            }
        }
    }

    init {
        Press.down.value = false
        scope.launch {
            while (true) {
                doubts.first { it.isNotEmpty() }
                for ((key, d) in doubts.value) {
                    if (ended(key, d) || d.state == "gone") continue
                    // No read is made with a refused password; the doubt stays for when one is accepted.
                    if (model.state.value.homeLink == HomeLink.Refused) {
                        if (d.state != "refused" && doubts.value[key] === d) doubts.value += key to d.copy(state = "refused")
                        continue
                    }
                    // Only while on screen, as every read of OpenCode is.
                    if (view.isShown && view.windowVisibility == View.VISIBLE) recheck(key, d)
                }
                delay(RECHECK_MS)
            }
        }
    }

    private val reader: Boolean
        get() = (activity.getSystemService(Context.ACCESSIBILITY_SERVICE) as AccessibilityManager).isTouchExplorationEnabled

    /** Drops a doubt there is nothing left to look for, saying why when the answer is still unknown. */
    private suspend fun ended(key: String, d: Doubt): Boolean {
        val url = model.openCodeAddress()
        val s = model.state.value
        val g = s.sessionGroups
        val rows = g.waiting + g.running + g.finished
        val why = when {
            url.isEmpty() -> "the OpenCode connection was removed"
            url != d.url -> "the OpenCode server changed"
            s.homeLink == HomeLink.Live && !s.boardPreRead && rows.none { it.openId == d.open } -> "it is no longer listed"
            else -> null
        }
        if (why != null) {
            doubts.value -= key
            if (d.state != "gone") {
                // Giving up on the check settles nothing: a line of unknown fate stays one.
                val words = "Couldn't check your answer to ${d.title}: $why."
                val own = "Couldn't check your answer: $why."
                val failure = Failure(d.open, d.ask, d.print, words, own, unknown = false)
                fail(failure.copy(unknown = bar.value.failed[failure.key]?.unknown == true))
            }
            return true
        }
        // Gone for good once neither the docket nor a row still offers it.
        val shown = s.peek?.let { p -> p.openId == d.open && p.asks.any { it.id == d.ask } } == true
        if (d.state == "gone" && !shown && rows.none { it.openId == d.open && it.quickAnswer?.askId == d.ask }) {
            doubts.value -= key
            return true
        }
        return false
    }

    private suspend fun recheck(key: String, d: Doubt) {
        val read = model.readAsks(d.open, d.root)
        val asks = read.asks
        // Another uncertain result since this read began needs a read of its own.
        if (doubts.value[key] !== d) return
        if (asks == null) {
            val state = if (read.refused) "refused" else "failed"
            if (d.state != state) doubts.value += key to d.copy(state = state)
            return
        }
        val still = asks.firstOrNull { it.id == d.ask }
        if (still == null) doubts.value += key to d.copy(state = "gone") else doubts.value -= key
        // The line was about the request as it was answered; this read has seen it since.
        settled(d.open, d.ask, d.print)
    }

    /** One docket answer: refused while the last one to this request is in doubt. */
    private inline fun answer(c: JsonObject, meant: Boolean, send: (String, String, (Delivery) -> Unit) -> Boolean) {
        val open = c.text("open")
        val ask = c.text("ask")
        val print = c.text("print")
        val peek = model.state.value.peek
        val doubted = Doubt(
            open, peek?.rootId.orEmpty(), ask, print, "checking", peek?.title.orEmpty(), peek?.server?.url.orEmpty(),
        )
        pass(meant && mature(open) && current(c) && doubtOf(doubts.value, open, ask, print) == null) {
            val n = ++sends
            val started = send(ask, print) { result ->
                // The doubt first: no slice may show this answer as unknown with its buttons live.
                doubt(doubted, result)
                answers.note(open, Outcome(n, state(result), ask = ask, print = print))
            }
            if (started) {
                unfail { !it.unknown && it.open == open && it.ask == ask && it.print == print }
                answers.note(open, Outcome(n, "sending", ask = ask, print = print))
            }
            started
        }
    }

    /** False for a command that is not Sessions'. */
    fun run(c: JsonObject): Boolean {
        val open = c.text("open")
        when (c.text("do")) {
            "s_open" -> find(open, c.text("root"))?.let(::open)
            // A tap beside a docket that has only just risen is the tap that opened it.
            "s_close" -> model.closePeek()
            "s_peek" -> peek(open, c.text("root"))
            "s_peek_end" -> peeking?.cancel()
            "s_hold" -> {
                if (!model.state.value.passHeld) drop("Asks are held for later.")
                model.togglePassHeld()
            }
            "s_opencode" -> if (mature(open)) model.openSession(activity, open)
            // A row slid up from its peek, or a screen reader's action on it: no docket is up.
            "s_app" -> openRow(open, c.text("root"))
            "s_quick" -> quick(c)
            "s_undo" -> undoQuick()
            "s_seen" -> {
                seen = c.text("by") == "1"
                // What was said has been seen; what happens while away is said on the way back.
                if (!seen) {
                    unfail { !it.unknown }
                    bar.update { it.copy(told = "", earlier = false) }
                }
            }
            "s_earlier" -> bar.update { it.copy(earlier = true) }
            "s_clear" -> unfail { it.unknown && it.open !in listed }
            "s_answer" -> answer(c, true) { ask, print, done -> model.sendFormAnswer(ask, print, inputs(c), done) }
            "s_deny" -> answer(c, true) { ask, print, done -> model.answerPermission(ask, print, false, done) }
            "s_approve" -> {
                // A screen reader, keyboard or switch can't hold; it is asked twice instead. A finger must have held,
                // still, all 800 ms.
                val meant = if (c.text("by") == "reader") reader || keyed() || untouched() else Press.heldFully(SystemClock.uptimeMillis())
                answer(c, meant) { ask, print, done -> model.answerPermission(ask, print, true, done) }
            }
            // Neither sends anything.
            "s_forget" -> c.text("text").toLongOrNull()?.let { forgetReply(open, it) }
            "s_reread" -> model.rereadPeek()
            // As Blood sent it: the box is emptied only when it still holds exactly this.
            "s_send" -> reply(open, c.text("text"))
            else -> return false
        }
        return true
    }

    /** Opens the docket's card: a row here, or "Needs you" on home. */
    fun open(session: BoardSession) {
        openedAt = SystemClock.uptimeMillis()
        opened = model.openPeek(session)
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
            reader -> now >= from
            keyed() -> keyAt >= from
            untouched() -> now >= from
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
        val taken = allowed && act()
        // Counted after, so the slice with this count already has the record.
        presses.value += 1
        if (!taken) post(REFUSED, ByteArray(0))
    }

    private fun reply(open: String, words: String) {
        val peek = model.state.value.peek
        // A session that waits on something that could not be read is not offered a reply.
        val asking = peek != null && (peek.asks.isNotEmpty() || (peek.state == SessionState.NeedsYou && peek.asksFailed))
        pass(mature(open) && !asking) {
            val n = ++sends
            val started = model.sendFollowUp(open, words) { noteReply(open, Outcome(n, state(it), words)) }
            // Only a reply that was taken replaces what is said about the one before.
            if (started) noteReply(open, Outcome(n, "sending", words))
            started
        }
    }

    private fun find(open: String, root: String): BoardSession? {
        val g = model.state.value.sessionGroups
        return (g.waiting + g.running + g.finished).firstOrNull { it.openId == open && it.rootId == root }
    }

    /** The row as drawn may have changed since: the session is still opened while it is listed under either id. */
    private fun openRow(open: String, root: String) {
        val s = model.state.value
        val g = s.sessionGroups
        val rows = g.waiting + g.running + g.finished
        val found = find(open, root) ?: rows.firstOrNull { it.openId == open }
            ?: rows.firstOrNull { it.rootId == root }
        if (found != null) return model.openInOpenCode(activity, found)
        val why = notFound(s)
        tell(why)
        // The line at the top is not among those Blood has said, so a screen reader is told here. Said on each press;
        // no microphone is open over a Sessions row.
        @Suppress("DEPRECATION")
        view.announceForAccessibility(why)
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
        // Said before the last one is let go of, so its result is still told.
        val last = answers.value[session.openId]
        if (last?.state == "sending" && last.ask == quick.askId && last.print == quick.fingerprint) {
            return tell("Still sending your last answer to that.")
        }
        gone = null
        val url = model.openCodeAddressRead()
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
                val going = Gone(label, session.title, session.openId, quick.askId, quick.fingerprint)
                gone = going
                show()
                val n = ++sends
                val answer = Outcome(n, "sending", ask = quick.askId, print = quick.fingerprint)
                val started = model.sendQuickAnswer(session, quick, decline) { result ->
                    going.result = result
                    doubt(
                        Doubt(session.openId, session.rootId, quick.askId, quick.fingerprint, "checking", session.title, url),
                        result,
                    )
                    answers.note(session.openId, answer.copy(state = state(result)))
                    report(going)
                }
                if (started) {
                    // One that failed at once is this send's own line, so only an older one goes.
                    if (going.result == null) unfail { it.open == going.open && it.ask == going.ask && it.print == going.print }
                    answers.note(session.openId, answer)
                }
                if (!started) {
                    gone = null
                    tell("Not sent: “$label”. Open the session to answer.")
                }
            } finally {
                // Every other end has taken the row away already: this one died with its screen.
                if (bar.value.undo === row) show(told = "Not sent: “$label”. ${BuildConfig.APP_NAME} closed before it went.")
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
        bar.update { it.copy(undo = undo, told = told) }
    }

    /** A failure is kept by its request, whatever has been queued since; the rest is said only about the latest. */
    private fun report(going: Gone) {
        val failed = going.result != null && going.result != Delivery.Sent
        if (failed) {
            val unknown = going.result == Delivery.Unknown
            fail(Failure(going.open, going.ask, going.print, going.said(), going.said(titled = false), unknown))
            if (gone === going) tell("")
        } else {
            if (going.result == Delivery.Sent) unfail { it.open == going.open && it.ask == going.ask && it.print == going.print }
            if (gone === going) tell(going.said())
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

    /** The app may have been installed or removed while away. */
    fun look() {
        appThere.value = OpenCodeApp.installed(activity.packageManager) != null
    }

    /** The screen is going: a docket this page opened goes with it, or it would count as being left open. */
    fun destroyed() {
        if (opened != 0L && model.state.value.peek?.token == opened) model.closePeek()
    }

    fun tell(words: String) {
        bar.update { it.copy(told = words) }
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
