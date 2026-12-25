package com.folio.launcher.next.pages

import android.app.Activity
import android.content.Context
import android.os.SystemClock
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import android.view.accessibility.AccessibilityManager
import com.folio.launcher.HomeViewModel
import com.folio.launcher.data.BoardSession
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

/** Every touch on the interface, from the window's dispatch, before Blood merges the moves of a frame. */
internal fun seeTouch(context: Context, e: MotionEvent, slipped: () -> Unit) =
    Press.see(e, ViewConfiguration.get(context).scaledTouchSlop.toFloat(), slipped)

private data class Undo(val open: String, val label: String)

private val undo = MutableStateFlow<Undo?>(null)

@Serializable
private data class Row(
    val n: Long, val open: String, val root: String, val title: String, val project: String, val line: String,
    val since: String, val unread: Boolean, val failed: Boolean,
    val ask: String, val print: String, val quick: String, val decline: String,
)

@Serializable
private data class Board(
    val link: String, val held: Boolean, val waiting: List<Row>, val running: List<Row>,
    val finished: List<Row>, val undo: String, val undoLabel: String,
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

private fun row(b: BoardSession, now: Long): Row {
    val quick = b.quickAnswer
    val line = when (b.state) {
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
    val board = combine(model.state, undo, Press.down, ticks) { s, pending, down, _ -> Triple(s, pending, down) }
        .filterNot { it.third }
        .map { (s, pending, _) ->
            val now = System.currentTimeMillis()
            // A board that is not being read keeps the ages it had when it was.
            val at = if (s.homeLink == HomeLink.Live || s.openCodeReadAtMs <= 0L) now else s.openCodeReadAtMs
            Board(
                link = link(s),
                held = s.passHeld,
                waiting = waiting.of(s.sessionGroups.waiting).map { row(it, at) },
                running = running.of(s.sessionGroups.running).map { row(it, at) },
                finished = finished.of(s.sessionGroups.finished).map { row(it, at) },
                undo = pending?.open.orEmpty(),
                undoLabel = pending?.label.orEmpty(),
            )
        }
    val docket = combine(model.state, Press.down) { s, down -> s to down }
        .filterNot { it.second }
        .map { docket(it.first) }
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

    init {
        Press.down.value = false
    }

    private val reader: Boolean
        get() = (activity.getSystemService(Context.ACCESSIBILITY_SERVICE) as AccessibilityManager).isTouchExplorationEnabled

    fun run(c: JsonObject) {
        val open = c.text("open")
        when (c.text("do")) {
            "s_open" -> find(open, c.text("root"))?.let {
                openedAt = SystemClock.uptimeMillis()
                model.openPeek(it)
            }
            // A tap beside a docket that has only just risen is the tap that opened it.
            "s_close" -> model.closePeek()
            "s_peek" -> peek(open, c.text("root"))
            "s_peek_end" -> peeking?.cancel()
            "s_hold" -> model.togglePassHeld()
            "s_opencode" -> if (mature(open)) model.openSession(activity, open)
            "s_quick" -> quick(c)
            "s_undo" -> {
                pending?.cancel()
                undo.value = null
            }
            "s_answer" -> pass(mature(open)) { model.sendFormAnswer(c.text("ask"), c.text("print"), inputs(c)) }
            "s_deny" -> pass(mature(open)) { model.answerPermission(c.text("ask"), c.text("print"), approve = false) }
            "s_approve" -> {
                // A screen reader, keyboard or switch can't hold; it is asked twice instead. A finger must have held,
                // still, all 800 ms.
                val meant = if (c.text("by") == "reader") reader || untouched() else Press.heldFully(SystemClock.uptimeMillis())
                pass(meant && mature(open)) { model.answerPermission(c.text("ask"), c.text("print"), approve = true) }
            }
            "s_send" -> pass(mature(open)) { model.sendFollowUp(open, c.text("text")) }
        }
    }

    /** The docket on screen is this one, and the press began after it had settled. */
    private fun mature(open: String) = model.state.value.peek?.openId == open &&
        (reader || Press.began >= openedAt + EARLY_MS ||
            (untouched() && SystemClock.uptimeMillis() >= openedAt + EARLY_MS))

    /** No finger has come down since the docket opened, so this press was a key or a switch. */
    private fun untouched() = !Press.down.value && Press.began < openedAt

    private inline fun pass(allowed: Boolean, act: () -> Boolean) {
        if (!allowed || !act()) post(REFUSED, ByteArray(0))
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
        if (pending?.isActive == true) return
        val session = find(c.text("open"), c.text("root")) ?: return
        val quick = session.quickAnswer ?: return
        // Only the question the row showed.
        if (quick.askId != c.text("ask") || quick.fingerprint != c.text("print")) return
        val decline = c.text("by") == "decline"
        val label = if (decline) quick.declineLabel ?: return else quick.primaryLabel
        undo.value = Undo(session.openId, label)
        pending = scope.launch {
            try {
                // Out of sight there is no Undo to press, so leaving at any moment drops it.
                repeat((UNDO_MS / 100L).toInt()) {
                    delay(100L)
                    if (!view.isShown || view.windowVisibility != View.VISIBLE) return@launch
                }
                model.sendQuickAnswer(session, quick, decline)
            } finally {
                undo.value = null
            }
        }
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
