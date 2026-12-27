package com.folio.launcher.home

import com.folio.launcher.quiet.quiet
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.AnimationVector1D
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.VisibilityThreshold
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.awaitLongPressOrCancellation
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.changedToUp
import androidx.compose.runtime.collectAsState
import androidx.compose.ui.platform.LocalView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.folio.launcher.data.PeekData
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyItemScope
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.State
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.layout
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.onClick
import androidx.compose.ui.semantics.onLongClick
import androidx.compose.ui.semantics.role
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.folio.launcher.HomeViewModel
import com.folio.launcher.data.AskKind
import com.folio.launcher.data.BoardSession
import com.folio.launcher.data.FolioBuzz
import com.folio.launcher.data.HomeLink
import com.folio.launcher.data.MotionSpeed
import com.folio.launcher.data.OpenCodeLink
import com.folio.launcher.data.QuickAnswer
import com.folio.launcher.data.SessionGroups
import com.folio.launcher.data.SessionRules
import com.folio.launcher.data.SessionState
import com.folio.launcher.ui.FrostMute
import com.folio.launcher.ui.PassAskStyle
import com.folio.launcher.ui.PassCapsStyle
import com.folio.launcher.ui.PassCountStyle
import com.folio.launcher.ui.PassFail
import com.folio.launcher.ui.PassOrange
import com.folio.launcher.ui.PassRun
import com.folio.launcher.ui.PassTimerStyle
import com.folio.launcher.ui.PassTitleStyle
import com.folio.launcher.ui.PrintInk
import com.folio.launcher.ui.PrintMute
import com.folio.launcher.ui.QuoteStyle
import com.folio.launcher.ui.FrostCorner
import com.folio.launcher.ui.FrostGlass
import java.time.Instant
import java.time.format.DateTimeFormatter
import java.time.LocalDate
import java.time.ZoneId
import kotlin.math.abs
import kotlin.math.roundToInt
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.first

/** How long a read may be old before the pass is drawn as yesterday's news. */
// Longer than the quiet poll's 20 s tick, so an idle read is never taken for a resume.
internal const val PASS_STALE_MS = 30_000L

/** A known to-do's fill growing to its new share: 400 ms, eased out (brief ind-2). */
private const val FILL_RISE_MS = 400

/**
 * The ticket's perforation. Made once: a two-line ticket's face is redrawn every frame while the
 * edge breathes, and a dashed effect built in the draw lambda would be an allocation per frame.
 */
private val TicketPerforation = PathEffect.dashPathEffect(floatArrayOf(6f, 5f))

/**
 * The whole home's one ticker (brief sh-2a): once a second while Opagent is started and a waiting or
 * a running row is on show, otherwise once a minute. It is a [State] so nothing but the timer and
 * "last seen" texts reads it — the rows themselves never recompose on a tick. [link] restarts it
 * when the link changes, so a cue that appears reads the clock as of that moment (brief folio-off-3).
 */
@Composable
fun rememberPassClock(live: Boolean, link: Any? = Unit): State<Long> {
    val clock = remember { mutableLongStateOf(System.currentTimeMillis()) }
    LaunchedEffect(live, link) {
        while (true) {
            clock.longValue = System.currentTimeMillis()
            delay(if (live) 1_000L else 60_000L)
        }
    }
    return clock
}

internal const val LivePassRow = "live-session"

@Composable
private fun orderedRows(rows: List<BoardSession>, visible: Boolean, newAtTop: Boolean): List<BoardSession> {
    if (!visible) return rows
    val previous = remember { mutableListOf<String>() }
    val byId = rows.associateBy { it.rootId }
    val order = stableOrder(previous, byId.keys.toList(), newAtTop)
    SideEffect {
        previous.clear()
        previous.addAll(order)
    }
    return order.map(byId::getValue)
}

private fun LazyItemScope.rowMotion(enabled: Boolean, speed: MotionSpeed): Modifier =
    if (!enabled) Modifier.animateItem(null, null, null)
    else Modifier.animateItem(
        fadeInSpec = tween((150 * speed.scale).roundToInt()),
        placementSpec = spring(stiffness = Spring.StiffnessMediumLow, visibilityThreshold = IntOffset.VisibilityThreshold),
        fadeOutSpec = tween((120 * speed.scale).roundToInt()),
    )

private class PassAnchor {
    var groups: Map<String, Int> = emptyMap()
}

/** LazyColumn follows the first key by default. Don't follow a ticket into another group. */
@Composable
private fun keepReadingPosition(
    state: LazyListState,
    visible: Boolean,
    rows: List<List<String>>,
    firstIndices: List<Int>,
) {
    if (!visible) return
    val anchor = remember(state) { PassAnchor() }
    SideEffect {
        val previous = anchor.groups
        val current = buildMap {
            rows.forEachIndexed { group, sessions ->
                sessions.forEach { put(it, group) }
            }
        }
        anchor.groups = current
        if (previous == current || state.isScrollInProgress) return@SideEffect
        val items = state.layoutInfo.visibleItemsInfo
        val first = items.firstOrNull()?.key as? String ?: return@SideEffect
        if (first !in previous || first !in current || previous[first] == current[first]) return@SideEffect
        for (item in items.drop(1)) {
            val key = item.key as? String ?: continue
            val group = current[key] ?: continue
            if (group != previous[key]) continue
            val index = rows[group].indexOf(key)
            state.requestScrollToItem(firstIndices[group] + index, -item.offset)
            return@SideEffect
        }
        state.requestScrollToItem(state.firstVisibleItemIndex, state.firstVisibleItemScrollOffset)
    }
}

/** One list between the clock and playback. The header and focus clip scroll with the rows. */
@Composable
fun SessionsHome(
    groups: SessionGroups,
    link: OpenCodeLink,
    homeLink: HomeLink,
    readAtMs: Long,
    clock: State<Long>,
    quote: String,
    listState: LazyListState,
    onOpen: (BoardSession) -> Unit,
    onOpenSettings: () -> Unit,
    modifier: Modifier = Modifier,
    paused: Boolean = false,
    /** Page 1 is the settled page (brief b5): no motion and no "Service." moment while off screen. */
    visible: Boolean = true,
    preRead: Boolean = false,
    motionSpeed: MotionSpeed = MotionSpeed.Normal,
    passHeld: Boolean = false,
    serviceDay: Int = -1,
    onToggleHold: () -> Unit = {},
    onServicePlayed: () -> Unit = {},
    onQuickAnswer: (BoardSession, QuickAnswer, Boolean) -> Unit = { _, _, _ -> },
    peekOnce: suspend (String, String) -> PeekData?,
    /** TalkBack's Open in OpenCode shortcut. */
    onHold: ((BoardSession) -> Unit)? = null,
) {
    val context = LocalContext.current
    val stale = homeLink is HomeLink.Offline || homeLink is HomeLink.NotAnswering
    val refused = link == OpenCodeLink.Unauthorized
    val hasRows = groups.waiting.isNotEmpty() || groups.running.isNotEmpty() || groups.finished.isNotEmpty()
    val frozen = stale || preRead
    val rowClock: State<Long> = if (frozen && readAtMs > 0L) remember(readAtMs) { mutableLongStateOf(readAtMs) } else clock
    val showHeader = stale || refused || hasRows || passHeld
    val sizes = rememberPassSizes()
    val unique = remember(groups) {
        val seen = mutableSetOf<String>()
        fun uniqueRows(rows: List<BoardSession>) = rows.distinctBy { it.rootId }.filter { seen.add(it.rootId) }
        groups.copy(
            waiting = uniqueRows(groups.waiting),
            running = uniqueRows(groups.running),
            finished = uniqueRows(groups.finished),
        )
    }
    val orderedWaiting = orderedRows(unique.waiting, visible, newAtTop = false)
    val running = orderedRows(unique.running, visible, newAtTop = false)
    val finished = orderedRows(unique.finished, visible, newAtTop = true)

    // Queued swipe-to-answer with a 3 s Undo window before any POST leaves the phone.
    var pendingQuick by remember { mutableStateOf<PendingQuickAnswer?>(null) }
    val quickAnswerNow = rememberUpdatedState(onQuickAnswer)
    val motionAllowed = rememberPassMotionAllowed()
    val motionOn = visible && !motionAllowed.still && !frozen && !paused
    val pending = pendingQuick
    val visibleWaiting = if (passHeld) emptyList() else orderedWaiting.filterNot { it.openId == pending?.session?.openId }
    val tickets = rememberPassTickets(visibleWaiting, readAtMs, lines = 2, still = !motionOn, speed = motionSpeed)
    val departures = tickets.departing.filterNot { ghost ->
        orderedWaiting.any { it.rootId == ghost.session.rootId }
    }.associateBy { it.session.rootId }
    val waiting = if (passHeld) emptyList() else orderedWaiting.toMutableList().apply {
        for (ghost in departures.values) add(ghost.index.coerceAtMost(size), ghost.session)
    }
    LaunchedEffect(pendingQuick) {
        val pending = pendingQuick ?: return@LaunchedEffect
        // A swipe can start on a sliver at either edge. Give Undo its full three seconds
        // only after the list has measured the replacement and exposed the whole action.
        val slot = waiting.indexOfFirst { it.openId == pending.session.openId }
        val headerCount = if (showHeader) 1 else 0
        val undoIndex = headerCount + when {
            passHeld && groups.waiting.isNotEmpty() -> 1
            else -> slot.coerceAtLeast(0)
        }
        val viewport = listState.layoutInfo
        val ticket = viewport.visibleItemsInfo.firstOrNull { it.key == "undo" || it.key == pending.session.rootId }
        if (ticket == null || ticket.offset < viewport.viewportStartOffset ||
            ticket.offset + ticket.size > viewport.viewportEndOffset
        ) {
            listState.scrollToItem(undoIndex)
        }
        snapshotFlow {
            val info = listState.layoutInfo
            info.visibleItemsInfo.any {
                it.contentType == "undo" && it.offset >= info.viewportStartOffset &&
                    it.offset + it.size <= info.viewportEndOffset
            }
        }.first { it }
        delay(QUICK_UNDO_MS)
        pendingQuick = null
        quickAnswerNow.value(pending.session, pending.quick, pending.decline)
    }

    // Once-a-day "Service." quiet moment on first clear from live work to zero.
    val hasLive = groups.waiting.isNotEmpty() || groups.running.isNotEmpty()
    var hadLive by remember { mutableStateOf(false) }
    var showService by remember { mutableStateOf(false) }
    val servicePlayedNow = rememberUpdatedState(onServicePlayed)
    LaunchedEffect(hasLive, link, frozen, serviceDay, visible) {
        if (!visible) {
            // The pass page is not the settled page: no "Service." moment starts or plays here.
            hadLive = false
            showService = false
            return@LaunchedEffect
        }
        if (hasLive && link == OpenCodeLink.Ok && !frozen) {
            hadLive = true
        } else if (hadLive && !hasLive && link == OpenCodeLink.Ok && !frozen) {
            hadLive = false
            val today = LocalDate.now(ZoneId.systemDefault()).toEpochDay().toInt()
            if (serviceDay != today) {
                servicePlayedNow.value()
                if (!quiet(context)) FolioBuzz.serviceClear(context)
                showService = true
            }
        }
    }

    // Recording the service day changes the trigger keys; keep the timeout independent.
    if (showService) LaunchedEffect(hasLive) {
        if (!hasLive) delay(SERVICE_MOMENT_MS)
        showService = false
    }
    // Rush order: only the single oldest waiting ticket past 15 min earns RUSH.
    val rushOpenId by remember(visibleWaiting, rowClock, readAtMs) {
        derivedStateOf {
            val oldest = visibleWaiting.filter { it.waitingSinceMs != null }.minByOrNull { it.waitingSinceMs!! }
            val since = oldest?.waitingSinceMs ?: return@derivedStateOf null
            oldest.openId.takeIf { passAgeMs(rowClock.value, readAtMs, since) >= HomeViewModel.RUSH_WAIT_MS }
        }
    }
    var expanded by remember(visible) { mutableStateOf(false) }
    val minute by remember(rowClock) { derivedStateOf { rowClock.value / 60_000L } }
    val recent = remember(finished, minute, frozen, readAtMs) {
        val now = if (frozen) readAtMs else maxOf(readAtMs, minute * 60_000L)
        finished.filter {
            SessionRules.ageMs(now, it.finishedMs ?: it.sinceMs) <= SessionRules.PASS_WINDOW_MS
        }
    }
    val earlier = finished.size - recent.size
    val liveVisible by remember(listState) {
        derivedStateOf { listState.layoutInfo.visibleItemsInfo.any { it.contentType == LivePassRow } }
    }
    val view = LocalView.current
    val lifecycle by LocalLifecycleOwner.current.lifecycle.currentStateFlow.collectAsState()
    val holder = remember(view) { RowPeek(view) }
    val preview = holder.takeIf { visible && !paused && lifecycle == Lifecycle.State.RESUMED }
    val motion = rememberPassMotion(
        live = liveVisible && motionOn,
        speed = motionSpeed,
    )
    val pendingHere = pending != null && waiting.any { it.openId == pending.session.openId }
    val service = showService && !hasLive
    val results = if (expanded) finished else recent
    val held = passHeld && orderedWaiting.isNotEmpty()
    val separateUndo = pending != null && !pendingHere
    val runningGap = running.isNotEmpty() && orderedWaiting.isNotEmpty()
    val finishedGap = finished.isNotEmpty() && hasLive
    val waitingStart = listOf(showHeader, held, separateUndo).count { it }
    val runningStart = waitingStart + waiting.size + (if (runningGap) 1 else 0)
    val finishedStart = runningStart + running.size + (if (finishedGap) 1 else 0)
    val waitingKeys = waiting.map { row ->
        when {
            row.openId == pending?.session?.openId -> "undo"
            row.rootId in departures -> "ghost:${row.rootId}"
            else -> row.rootId
        }
    }
    keepReadingPosition(
        listState, visible,
        listOf(waitingKeys, running.map { it.rootId }, results.map { it.rootId }),
        listOf(waitingStart, runningStart, finishedStart),
    )
    Box(modifier.fillMaxWidth().clipToBounds()) {
        LazyColumn(state = listState, modifier = Modifier.fillMaxSize().alpha(if (service) 0.15f else 1f)) {
            if (showHeader) item("header") {
                PassHeader(unique, hasRows, stale, refused, homeLink, readAtMs, clock, sizes,
                    onOpenSettings, motionOn, motionSpeed, passHeld, onToggleHold)
            }
            if (held) item("held") {
                HoldClipRow(orderedWaiting.size, sizes, onToggleHold)
            }
            if (pending != null && separateUndo) item("undo", contentType = "undo") {
                UndoAnswer(pending) { pendingQuick = null }
            }
            itemsIndexed(waiting, key = { index, _ -> waitingKeys[index] },
                contentType = { _, row ->
                    when {
                        row.openId == pending?.session?.openId -> "undo"
                        row.rootId in departures -> "tear"
                        else -> LivePassRow
                    }
                },
            ) { index, row ->
                PlateRow(index, waiting.size, stale, rowMotion(motionOn, motionSpeed)) {
                    val ghost = departures[row.rootId]
                    if (pending != null && pending.session.openId == row.openId) {
                        UndoAnswer(pending) { pendingQuick = null }
                    } else if (ghost != null) {
                        Box(Modifier.fillMaxWidth().height(sizes.row.dp).clearAndSetSemantics {}) {
                            TicketFace(row, readAtMs, rowClock, motion = null, tear = ghost.tear)
                        }
                    } else {
                        WaitingTicket(
                            row, readAtMs, rowClock, onOpen, motion, motionSpeed,
                            stampAt = if (row.rootId in tickets.stamps) tickets.stampAt else 0L,
                            sizes = sizes, rush = row.openId == rushOpenId,
                            swipeEnabled = !frozen && pending == null,
                            onSwipeQuick = { session, quick, decline ->
                                pendingQuick = PendingQuickAnswer(session, quick, decline)
                            },
                            onHold = onHold,
                            preview = preview,
                        )
                    }
                }
            }
            if (runningGap) item("running-gap") { GroupGap() }
            itemsIndexed(running, key = { _, row -> row.rootId },
                contentType = { _, _ -> LivePassRow },
            ) { index, row ->
                PlateRow(index, running.size, stale, rowMotion(motionOn, motionSpeed)) {
                    RunningRow(row, readAtMs, rowClock, onOpen, motion, index, sizes, onHold, preview)
                }
            }
            if (finishedGap) item("finished-gap") { GroupGap() }
            itemsIndexed(results, key = { _, row -> row.rootId }) { index, row ->
                PlateRow(index, results.size, stale, rowMotion(motionOn, motionSpeed)) {
                    FinishedRow(row, readAtMs, rowClock, onOpen, sizes, onHold, preview)
                }
            }
            if (earlier > 0 && !expanded) item("earlier") {
                if (recent.isNotEmpty()) GroupGap()
                QuietButton("Show $earlier earlier", onClick = { expanded = true })
            }
            if (!hasRows && link == OpenCodeLink.Ok) item("empty") { EmptyPass(quote, sizes) }
        }
        if (service) ServiceClearBanner(sizes)
    }
    if (preview != null) SessionPeekCard(preview, peekOnce, motionSpeed, motionAllowed.still)
}

@Composable
private fun GroupGap() = Spacer(Modifier.height(8.dp))

/** Round only the outer corners, so lazy rows still share one glass plate. */
@Composable
private fun PlateRow(index: Int, count: Int, stale: Boolean, modifier: Modifier, content: @Composable () -> Unit) {
    val top = if (index == 0) FrostCorner else 0.dp
    val bottom = if (index == count - 1) FrostCorner else 0.dp
    val shape = RoundedCornerShape(top, top, bottom, bottom)
    Box(modifier.fillMaxWidth().alpha(if (stale) 0.6f else 1f).clip(shape).background(FrostGlass)) {
        content()
    }
}

@Composable
private fun UndoAnswer(pending: PendingQuickAnswer, undo: () -> Unit) {
    // Keep the original ticket's footprint even if only its last few pixels were on screen.
    Box(Modifier.fillMaxWidth().height(rememberPassSizes().row.dp), contentAlignment = Alignment.Center) {
        QuickUndoBar(if (pending.decline) pending.quick.declineLabel.orEmpty() else pending.quick.primaryLabel, undo)
    }
}

private data class PendingQuickAnswer(
    val session: BoardSession,
    val quick: QuickAnswer,
    val decline: Boolean,
)

internal const val QUICK_UNDO_MS = 3_000L
private const val SERVICE_MOMENT_MS = 1_600L

@Composable
private fun HoldClipRow(waitingCount: Int, sizes: PassSizes, onRelease: () -> Unit) {
    val label = if (waitingCount == 1) "1 ask held · tap to release" else "$waitingCount asks held · tap to release"
    Box(
        Modifier
            .fillMaxWidth()
            .height(sizes.oneLine.dp)
            .clickable(onClick = onRelease)
            .drawBehind {
                drawRoundRect(
                    color = PassOrange.copy(alpha = 0.55f),
                    cornerRadius = CornerRadius(6.dp.toPx()),
                    style = Stroke(
                        width = 1.dp.toPx(),
                        pathEffect = PathEffect.dashPathEffect(floatArrayOf(8f, 5f)),
                    ),
                )
            }
            .padding(horizontal = 12.dp),
        contentAlignment = Alignment.CenterStart,
    ) {
        Text(text = "CLIP · $label", style = PassCapsStyle, color = PassOrange, maxLines = 1)
    }
}

@Composable
private fun ServiceClearBanner(sizes: PassSizes) {
    Box(
        Modifier
            .fillMaxWidth()
            .height((sizes.oneLine * 1.4f).dp),
        contentAlignment = Alignment.CenterStart,
    ) {
        Text(
            text = "Service.",
            style = QuoteStyle.copy(fontSize = 22.sp),
            color = PrintInk.copy(alpha = 0.92f),
            maxLines = 1,
        )
    }
}

@Composable
internal fun QuickUndoBar(label: String, onUndo: () -> Unit) {
    Row(
        Modifier
            .fillMaxWidth()
            .padding(top = 8.dp)
            .clip(RoundedCornerShape(8.dp))
            .background(PrintInk.copy(alpha = 0.12f))
            .border(1.dp, PassOrange.copy(alpha = 0.45f), RoundedCornerShape(8.dp))
            .padding(horizontal = 12.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(
            text = "Sending “$label”…",
            style = PassAskStyle,
            color = PrintInk,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.weight(1f),
        )
        Spacer(Modifier.width(12.dp))
        Text(
            text = "UNDO",
            style = PassCapsStyle,
            color = PassOrange,
            modifier = Modifier
                .clickable(onClick = onUndo)
                .padding(horizontal = 4.dp, vertical = 2.dp),
        )
    }
}

@Composable
private fun PassHeader(
    groups: SessionGroups,
    hasRows: Boolean,
    stale: Boolean,
    refused: Boolean,
    homeLink: HomeLink,
    readAtMs: Long,
    clock: State<Long>,
    sizes: PassSizes,
    onOpenSettings: () -> Unit,
    flip: Boolean,
    motionSpeed: MotionSpeed = MotionSpeed.Normal,
    passHeld: Boolean = false,
    onToggleHold: () -> Unit = {},
) {
    Row(
        Modifier
            .fillMaxWidth()
            .height(sizes.header.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(
            Modifier.weight(1f),
            contentAlignment = Alignment.CenterStart,
        ) {
            when {
                refused -> {
                    val settingsNow = rememberUpdatedState(onOpenSettings)
                    Text(
                        text = "OpenCode refused the password · Settings",
                        style = PassCapsStyle,
                        color = PrintInk,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier
                            .pointerInput(Unit) { detectTapGestures(onTap = { settingsNow.value() }) }
                            .clearAndSetSemantics {
                                contentDescription = "OpenCode refused the password. Open Settings"
                                role = Role.Button
                                onClick {
                                    settingsNow.value()
                                    true
                                }
                            },
                    )
                }
                stale -> LinkCue(homeLink, readAtMs, clock, colour = FrostMute)
                else -> CountsLine(groups, flip, motionSpeed)
            }
        }
        if (!refused && !stale && (hasRows || passHeld)) {
            val pillLabel = if (passHeld) {
                if (groups.waiting.isNotEmpty()) "HELD · ${groups.waiting.size}" else "HELD"
            } else {
                "HOLD"
            }
            Text(
                text = pillLabel,
                style = PassCapsStyle,
                color = if (passHeld) PassOrange else FrostMute,
                maxLines = 1,
                modifier = Modifier
                    .padding(start = 8.dp)
                    .clip(RoundedCornerShape(6.dp))
                    .border(
                        1.dp,
                        if (passHeld) PassOrange.copy(alpha = 0.65f) else PrintMute.copy(alpha = 0.35f),
                        RoundedCornerShape(6.dp),
                    )
                    .clickable(onClick = onToggleHold)
                    .padding(horizontal = 7.dp, vertical = 2.dp),
            )
        }
    }
}

/**
 * "2 NEED YOU · 3 RUNNING · 4 DONE": a zero group is left out (brief sh-2f note 10), and the digits
 * split-flap when a count changes (sh-2b item 3). The tap belongs to the header around it.
 */
@Composable
private fun CountsLine(groups: SessionGroups, flip: Boolean, motionSpeed: MotionSpeed = MotionSpeed.Normal) {
    val parts = listOf(
        CountPart(groups.waiting.size, "NEED YOU", PassOrange),
        CountPart(groups.running.size, "RUNNING", PrintInk),
        CountPart(groups.finished.size, "DONE", FrostMute),
    ).filter { it.count > 0 }
    Row(
        Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        parts.forEachIndexed { index, part ->
            if (index > 0) {
                Text(
                    text = "·",
                    style = PassCountStyle,
                    color = FrostMute,
                    maxLines = 1,
                    modifier = Modifier.padding(horizontal = 4.dp),
                )
            }
            FlipCount(count = part.count, colour = part.colour, flip = flip, speed = motionSpeed)
            Spacer(Modifier.width(4.dp))
            Text(text = part.label, style = PassCapsStyle, color = part.colour, maxLines = 1)
        }
    }
}

/** One live group on the counts line: how many, what it is called, and its ink. */
private class CountPart(val count: Int, val label: String, val colour: Color)

/**
 * The link's one quiet line (brief folio-off-3): "Offline · last seen 4m ago", "OpenCode not
 * answering · last seen 4m ago", or just what it is when no read ever landed. It takes the pass
 * header's counts slot, and the photo home's line under the rail or the quote. Live, NotSet and
 * Refused draw nothing here.
 *
 * [readAtMs] is the home's own last good read (`HomeUiState.openCodeReadAtMs`, epoch), which the
 * rows age from too: [HomeLink]'s own timestamp is on the uptime clock, so it is never subtracted
 * from [clock].
 */
@Composable
internal fun LinkCue(
    homeLink: HomeLink,
    readAtMs: Long,
    clock: State<Long>,
    style: TextStyle = PassCapsStyle,
    colour: Color = PrintMute,
    modifier: Modifier = Modifier,
) {
    // TalkBack gets a still label, not a number that changes every second.
    val spoken = when (homeLink) {
        is HomeLink.Offline -> "OpenCode is offline"
        is HomeLink.NotAnswering -> "OpenCode is not answering"
        else -> return
    }
    TickedText(clock, style, colour, spoken, modifier) { now -> linkCueText(homeLink, readAtMs, now) }
}

/**
 * The cue's words, from values: the link, then the last good read's age in [passSeen]'s shape.
 * Both [readAtMs] and [nowMs] are epoch milliseconds; a read clock above zero is what says a read
 * ever landed, whether this process made it or the board on disk did (brief fl-1).
 */
internal fun linkCueText(homeLink: HomeLink, readAtMs: Long, nowMs: Long): String = when (homeLink) {
    is HomeLink.Offline -> linkCueWords("Offline", readAtMs.takeIf { it > 0L }, nowMs)
    is HomeLink.NotAnswering -> linkCueWords("OpenCode not answering", readAtMs.takeIf { it > 0L }, nowMs)
    else -> ""
}

private fun linkCueWords(label: String, readAtMs: Long?, nowMs: Long): String =
    if (readAtMs == null || readAtMs <= 0L) {
        label
    } else {
        "$label · ${passSeen(nowMs - readAtMs)}"
    }

/** Nothing waiting, running or finished, and the link is good: a ticket-shaped line and the quote. */
@Composable
private fun EmptyPass(quote: String, sizes: PassSizes) {
    Column(Modifier.fillMaxWidth().padding(top = 4.dp)) {
        Box(
            Modifier
                .fillMaxWidth()
                .height(sizes.oneLine.dp)
                .drawBehind {
                    val stroke = 1.dp.toPx()
                    drawRoundRect(
                        color = PrintMute.copy(alpha = 0.55f),
                        cornerRadius = CornerRadius(4.dp.toPx()),
                        style = Stroke(
                            width = stroke,
                            pathEffect = PathEffect.dashPathEffect(floatArrayOf(8f, 5f)),
                        ),
                    )
                }
                .padding(horizontal = 12.dp),
            contentAlignment = Alignment.CenterStart,
        ) {
            Text("Nothing on the pass", style = PassAskStyle, color = FrostMute)
        }
        if (quote.isNotEmpty()) {
            Text(
                text = "“$quote”",
                style = QuoteStyle,
                color = PrintInk.copy(alpha = 0.88f),
                maxLines = 3,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.padding(top = 18.dp, start = 4.dp, end = 4.dp),
            )
        }
    }
}

internal class PassSizes(scale: Float) {
    val row = 56f * scale.coerceAtLeast(1f)
    val header = 22f * scale
    val oneLine = 34f * scale
}

@Composable
internal fun rememberPassSizes(): PassSizes {
    val scale = LocalDensity.current.fontScale
    return remember(scale) { PassSizes(scale) }
}

/**
 * A waiting ticket (brief sh-2a): two lines under a 3 dp orange edge and a dashed perforation; the
 * title and its wait on the first, the project and what is asked on the second.
 *
 * The pressable box is the whole row and never moves; the face inside it is what animates (brief
 * sh-2b): the edge breathes with the pass's one transition, and a new ticket drops in from 12 dp
 * above. [stampAt] is the clock of the read that first showed this rootId, or 0 for none.
 */
@Composable
internal fun WaitingTicket(
    session: BoardSession,
    readAtMs: Long,
    clock: State<Long>,
    onOpen: (BoardSession) -> Unit,
    motion: PassMotion? = null,
    motionSpeed: MotionSpeed = MotionSpeed.Normal,
    stampAt: Long = 0L,
    sizes: PassSizes = rememberPassSizes(),
    rush: Boolean = false,
    swipeEnabled: Boolean = false,
    onSwipeQuick: ((BoardSession, QuickAnswer, Boolean) -> Unit)? = null,
    onHold: ((BoardSession) -> Unit)? = null,
    preview: RowPeek?,
) {
    val open = rememberUpdatedState(onOpen)
    val hold = rememberUpdatedState(onHold)
    val shown = rememberUpdatedState(session)
    val quickSwipe = rememberUpdatedState(onSwipeQuick)
    val stamp = remember { Animatable(1f) }
    var dragPx by remember(session.openId) { mutableFloatStateOf(0f) }
    val quick = session.quickAnswer
    val canSwipe = swipeEnabled && quick != null && onSwipeQuick != null
    LaunchedEffect(stampAt, motion, motionSpeed) {
        if (stampAt == 0L || motion == null) {
            stamp.snapTo(1f)
            return@LaunchedEffect
        }
        stamp.snapTo(0f)
        stamp.animateTo(1f, stampSpec(motionSpeed))
    }
    Box(
        Modifier
            .fillMaxWidth()
            .height(sizes.row.dp)
            .sessionPress(session.openId, shown, open, preview)
            .then(
                if (canSwipe) {
                    val quickAnswer = quick
                    val canDecline = quickAnswer.declineBool != null
                    Modifier.pointerInput(session.openId, quickAnswer.askId, quickAnswer.fingerprint) {
                        detectHorizontalDragGestures(
                            onDragStart = { dragPx = 0f },
                            onDragCancel = { dragPx = 0f },
                            onDragEnd = {
                                val threshold = size.width * 0.36f
                                val offset = dragPx
                                dragPx = 0f
                                when {
                                    offset >= threshold -> quickSwipe.value?.invoke(shown.value, quickAnswer, false)
                                    canDecline && offset <= -threshold -> quickSwipe.value?.invoke(shown.value, quickAnswer, true)
                                }
                            },
                            onHorizontalDrag = { change, dragAmount ->
                                val minDrag = if (canDecline) -size.width * 0.5f else 0f
                                val maxDrag = size.width * 0.5f
                                val next = (dragPx + dragAmount).coerceIn(minDrag, maxDrag)
                                if (abs(next) > 6f) change.consume()
                                dragPx = next
                            },
                        )
                    }
                } else {
                    Modifier
                },
            )
            .clearAndSetSemantics {
                contentDescription = waitingDescription(shown.value, readAtMs)
                role = Role.Button
                onClick {
                    open.value(shown.value)
                    true
                }
                if (onHold != null) {
                    onLongClick(label = OPEN_IN_OPENCODE) {
                        hold.value?.invoke(shown.value)
                        true
                    }
                }
            },
    ) {
        if (canSwipe && abs(dragPx) > 12f) {
            val preview = if (dragPx > 0f) "→ ${quick.primaryLabel}" else "← ${quick.declineLabel.orEmpty()}"
            Box(
                Modifier
                    .fillMaxSize()
                    .padding(horizontal = 12.dp),
                contentAlignment = if (dragPx > 0f) Alignment.CenterStart else Alignment.CenterEnd,
            ) {
                Text(
                    text = preview,
                    style = PassCapsStyle,
                    color = PassOrange,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
        }
        TicketFace(
            session = session,
            readAtMs = readAtMs,
            clock = clock,
            motion = motion,
            stamp = stamp,
            rush = rush,
            dragPx = dragPx,
        )
    }
}

/**
 * A ticket's face: the orange edge, the perforation and the words. It draws itself where it is
 * (never lays itself elsewhere), so its translation costs no tap: [stamp] drops it in from above,
 * [tear] slides it right and fades it, and both are read in draw only.
 */
@Composable
private fun TicketFace(
    session: BoardSession,
    readAtMs: Long,
    clock: State<Long>,
    motion: PassMotion?,
    stamp: Animatable<Float, AnimationVector1D>? = null,
    tear: Animatable<Float, AnimationVector1D>? = null,
    rush: Boolean = false,
    dragPx: Float = 0f,
) {
    Box(
        Modifier
            .fillMaxSize()
            // Its words stay inside the row it was measured for, whatever the font scale (note 4).
            .clipToBounds()
            .graphicsLayer {
                tear?.let { alpha = 1f - it.value }
                if (dragPx != 0f) translationX = dragPx
            }
            .drawWithContent {
                val slideDp = tear?.let { it.value * TEAR_SLIDE_DP } ?: 0f
                val dropDp = stamp?.let { -STAMP_DROP_DP * (1f - it.value) } ?: 0f
                translate(left = slideDp.dp.toPx(), top = dropDp.dp.toPx()) {
                    // The edge breathes while the pass is alive; RUSH thickens the bar on the oldest ticket.
                    val edge = motion?.let { breatheAlpha(it.breathe.value) } ?: 1f
                    val edgeWidth = if (rush) 5.dp.toPx() else 3.dp.toPx()
                    drawRect(
                        color = PassOrange.copy(alpha = edge),
                        size = Size(edgeWidth, size.height),
                    )
                    run {
                        val y = size.height - 0.5.dp.toPx()
                        drawLine(
                            color = PrintMute.copy(alpha = 0.45f),
                            start = Offset(12.dp.toPx(), y),
                            end = Offset(size.width - 12.dp.toPx(), y),
                            strokeWidth = 1.dp.toPx(),
                            pathEffect = TicketPerforation,
                        )
                    }
                    this@drawWithContent.drawContent()
                }
            }
            .padding(start = 12.dp, end = 12.dp),
        contentAlignment = Alignment.CenterStart,
    ) {
        val since = session.waitingSinceMs
        val timerPrefix = if (rush) "RUSH " else ""
        Column(Modifier.fillMaxWidth()) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    text = session.title,
                    style = PassTitleStyle,
                    color = PrintInk,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f),
                )
                if (since != null) {
                    Spacer(Modifier.width(8.dp))
                    PassTimerText(clock, readAtMs, since, PassOrange, prefix = timerPrefix)
                }
            }
            Text(
                text = askLine(session),
                style = PassAskStyle,
                color = PrintMute,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
    }
}

/**
 * A running row: title, project, a dot per running subagent, a to-do count when the read carried
 * one, the run's timer, and a quiet track under them all (brief sh-2b item 1, brief ind-2). Along
 * the track: a known to-do's determinate fill in [PassRun], whose leading edge breathes while
 * there is more to do, or — when the to-do list isn't known — the band lapping slower in the same
 * teal. [index] puts each row's band a beat behind the one above, so a run of rows does not march
 * in step; [motion] read in draw never recomposes a row.
 *
 * The timer is measured first and keeps its width; the title gives way before the project label,
 * and the dots last, clipped by their own line (brief sh-2f note 4). The tap uses the row on screen
 * now (note 1), never the one this slot held when its handler was made.
 */
@Composable
internal fun RunningRow(
    session: BoardSession,
    readAtMs: Long,
    clock: State<Long>,
    onOpen: (BoardSession) -> Unit,
    motion: PassMotion? = null,
    index: Int = 0,
    sizes: PassSizes = rememberPassSizes(),
    onHold: ((BoardSession) -> Unit)? = null,
    preview: RowPeek?,
) {
    val open = rememberUpdatedState(onOpen)
    val hold = rememberUpdatedState(onHold)
    val shown = rememberUpdatedState(session)
    // The to-do progress this read carried; null when none did, so no fill and no count are drawn.
    val todoTotal = session.todoTotal?.takeIf { it > 0 }
    val todoDone = (session.todoDone ?: 0).coerceIn(0, todoTotal ?: 0)
    val todoShare = todoTotal?.let { todoDone.toFloat() / it }
    val moving = motion != null
    // The fill's width, 0..1: a rise eases over 400 ms, a fall snaps, and a still pass snaps at once.
    val fill = remember { Animatable(todoShare ?: 0f) }
    LaunchedEffect(todoShare, moving) {
        val target = todoShare ?: 0f
        if (!moving || target <= fill.value) {
            fill.snapTo(target)
        } else {
            fill.animateTo(target, tween(durationMillis = FILL_RISE_MS, easing = FastOutSlowInEasing))
        }
    }
    Column(
        Modifier
            .fillMaxWidth()
            .height(sizes.row.dp)
            .sessionPress(session.openId, shown, open, preview)
            .clearAndSetSemantics {
                contentDescription = runningDescription(shown.value, readAtMs)
                role = Role.Button
                onClick {
                    open.value(shown.value)
                    true
                }
                if (onHold != null) {
                    onLongClick(label = OPEN_IN_OPENCODE) {
                        hold.value?.invoke(shown.value)
                        true
                    }
                }
            }
            .drawBehind {
                val y = size.height - 0.5.dp.toPx()
                drawLine(
                    color = PrintMute.copy(alpha = 0.3f),
                    start = Offset(0f, y),
                    end = Offset(size.width, y),
                    strokeWidth = 1.dp.toPx(),
                )
                val stroke = 1.6.dp.toPx()
                if (todoTotal != null) {
                    // A known to-do: a determinate fill from the left, teal while it moves.
                    val right = size.width * fill.value
                    drawLine(
                        color = PassRun.copy(alpha = if (moving) 0.9f else 0.5f),
                        start = Offset(0f, y),
                        end = Offset(right, y),
                        strokeWidth = stroke,
                    )
                    // Motion off, or nothing left to do: the fill alone.
                    val live = motion ?: return@drawBehind
                    if (todoDone >= todoTotal) return@drawBehind
                    // The leading cue: up to 12 dp at the fill's right edge, but never longer than
                    // the fill itself; only a fill still at zero puts the whole cue at the left
                    // edge (brief ind-2c note 5).
                    val full = 12.dp.toPx()
                    val cue = if (right > 0f) full.coerceAtMost(right) else full
                    val cueEnd = if (right > 0f) right else full
                    drawLine(
                        color = PassRun.copy(alpha = cueAlpha(live.cue.value)),
                        start = Offset(cueEnd - cue, y),
                        end = Offset(cueEnd, y),
                        strokeWidth = stroke,
                    )
                    return@drawBehind
                }
                val lap = motion?.band?.value ?: return@drawBehind
                // No to-do known: the band, slower than before and in teal, longer than the gap
                // between laps so no lap starts with a hole.
                val length = size.width * BAND_SHARE
                val x = bandPhase(lap, index) * (size.width + length) - length
                drawLine(
                    color = PassRun.copy(alpha = 0.55f),
                    start = Offset(x.coerceAtLeast(0f), y),
                    end = Offset((x + length).coerceAtMost(size.width), y),
                    strokeWidth = stroke,
                )
            }
            .padding(horizontal = 4.dp),
        verticalArrangement = Arrangement.Center,
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(session.title, Modifier.weight(1f), style = PassTitleStyle, color = PrintInk,
                maxLines = 1, overflow = TextOverflow.Ellipsis)
            Spacer(Modifier.width(8.dp))
            PassTimerText(clock, readAtMs, session.startedMs ?: session.sinceMs, PrintInk)
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(detail(session.project, session.nowLine), Modifier.weight(1f),
                style = PassAskStyle.copy(fontSize = 13.sp), color = FrostMute,
                maxLines = 1, overflow = TextOverflow.Ellipsis)
            if (todoTotal != null) {
                Spacer(Modifier.width(8.dp))
                Text("$todoDone/$todoTotal", style = PassTimerStyle, color = FrostMute, maxLines = 1)
            }
            if (session.runningChildren > 0) {
                Spacer(Modifier.width(8.dp))
                AgentDots(session.runningChildren)
            }
        }
    }
}

/** Up to six dots, one per running subagent, then the count that didn't fit. */
@Composable
private fun AgentDots(count: Int) {
    Row(horizontalArrangement = Arrangement.spacedBy(3.dp), verticalAlignment = Alignment.CenterVertically) {
        repeat(count.coerceAtMost(6)) {
            Box(
                Modifier
                    .size(4.dp)
                    .clip(CircleShape)
                    .background(PassRun.copy(alpha = 0.9f)),
            )
        }
        if (count > 6) {
            Text(
                text = "+${count - 6}",
                style = PassAskStyle,
                color = PrintMute,
                maxLines = 1,
                overflow = TextOverflow.Clip,
            )
        }
    }
}

private fun detail(project: String?, line: String?) =
    listOfNotNull(project, line).filter { it.isNotBlank() }.joinToString(" · ")
@Composable
internal fun FinishedRow(
    session: BoardSession,
    readAtMs: Long,
    clock: State<Long>,
    onOpen: (BoardSession) -> Unit,
    sizes: PassSizes = rememberPassSizes(),
    onHold: ((BoardSession) -> Unit)? = null,
    preview: RowPeek?,
) {
    val open = rememberUpdatedState(onOpen)
    val hold = rememberUpdatedState(onHold)
    // The row on screen now, not the one this slot held when its handler was made (note 1).
    val shown = rememberUpdatedState(session)
    val failed = session.state == SessionState.Failed
    val ink = when {
        failed -> PassFail
        session.unread -> PrintInk
        else -> PrintMute
    }
    Column(
        Modifier
            .fillMaxWidth()
            .height(sizes.row.dp)
            .sessionPress(session.openId, shown, open, preview)
            .clearAndSetSemantics {
                contentDescription = finishedDescription(shown.value, readAtMs)
                role = Role.Button
                onClick {
                    open.value(shown.value)
                    true
                }
                if (onHold != null) {
                    onLongClick(label = OPEN_IN_OPENCODE) {
                        hold.value?.invoke(shown.value)
                        true
                    }
                }
            }
            .padding(horizontal = 4.dp),
        verticalArrangement = Arrangement.Center,
    ) {
        Row(
            Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Canvas(Modifier.size(12.dp)) {
                val colour = when {
                    failed -> PassFail
                    session.unread -> PrintInk
                    else -> PrintMute
                }
                if (failed) {
                    val inset = size.width * 0.18f
                    val stroke = 1.4.dp.toPx()
                    drawLine(colour, Offset(inset, inset), Offset(size.width - inset, size.height - inset), stroke)
                    drawLine(colour, Offset(size.width - inset, inset), Offset(inset, size.height - inset), stroke)
                } else if (session.unread) {
                    drawCircle(colour, radius = size.width * 0.3f)
                } else {
                    // A tick, drawn as two strokes so it needs no glyph the platform might not have.
                    val stroke = 1.4.dp.toPx()
                    drawLine(colour, Offset(size.width * 0.18f, size.height * 0.55f), Offset(size.width * 0.42f, size.height * 0.8f), stroke)
                    drawLine(colour, Offset(size.width * 0.42f, size.height * 0.8f), Offset(size.width * 0.84f, size.height * 0.22f), stroke)
                }
            }
            Spacer(Modifier.width(8.dp))
            Text(
                text = session.title,
                style = PassAskStyle,
                color = ink,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                textDecoration = if (failed) TextDecoration.LineThrough else null,
                modifier = Modifier.weight(1f),
            )
            Spacer(Modifier.width(8.dp))
            val finished = session.finishedMs ?: session.sinceMs
            val day by remember(clock) { derivedStateOf { localTime(clock.value).toLocalDate() } }
            val time = localTime(finished)
            val label = when (time.toLocalDate()) {
                day -> time.format(FinishClock)
                day.minusDays(1) -> "Yesterday"
                else -> time.format(FinishDate)
            }
            Text(label, style = PassTimerStyle, color = FrostMute, maxLines = 1)
        }
        Text(detail(session.project, session.saidLine), Modifier.padding(start = 20.dp),
            style = PassAskStyle.copy(fontSize = 13.sp), color = if (session.unread) PrintInk else FrostMute,
            maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

private fun localTime(ms: Long) = Instant.ofEpochMilli(ms).atZone(ZoneId.systemDefault())
private val FinishClock = DateTimeFormatter.ofPattern("HH:mm")
private val FinishDate get() = DateTimeFormatter.ofPattern("d MMM")
/** The ticking wait or run. */
@Composable
private fun PassTimerText(
    clock: State<Long>,
    readAtMs: Long,
    sinceMs: Long,
    color: Color,
    prefix: String = "",
) {
    TickedText(clock, PassTimerStyle, color) { now -> prefix + passTimer(passAgeMs(now, readAtMs, sinceMs)) }
}

/**
 * A text whose words come from the ticker, read in the layout and draw phases, never in
 * composition (brief sh-2a, the rule the sheet's pull follows): a tick re-lays this leaf out and
 * repaints it, and the rows, the header and the board around it are never recomposed.
 *
 * The layout step's own [TextLayoutResult] is kept and the draw paints exactly that (brief sh-2g
 * note A): the draw modifier is outside the layout modifier, so nothing is ever measured against a
 * size an unmeasured or zero node reported.
 */
@Composable
private fun TickedText(
    clock: State<Long>,
    style: TextStyle,
    color: Color,
    spoken: String? = null,
    modifier: Modifier = Modifier,
    text: (Long) -> String,
) {
    val measurer = rememberTextMeasurer()
    // The result the layout step reported, for the draw step to paint unchanged.
    val laid = remember { mutableStateOf<TextLayoutResult?>(null) }
    Box(
        modifier
            .then(
                if (spoken == null) {
                    Modifier
                } else {
                    Modifier.clearAndSetSemantics { contentDescription = spoken }
                },
            )
            // A draw modifier outside the layout modifier: its size is the laid-out text's size
            // (the coordinator it wraps), and it draws the very result that size was reported for.
            .drawBehind {
                laid.value?.let { drawText(it, color = color) }
            }
            .layout { measurable, constraints ->
                // The leaf's size follows its words, inside the width the row gives it (brief sh-2f
                // note 4): an hour wider than its room ellipsises instead of pushing the row apart.
                // Only a finite, non-negative width may bound the measure (brief sh-2g (ii)).
                val result = measurer.measure(
                    text = text(clock.value),
                    style = style,
                    overflow = TextOverflow.Ellipsis,
                    maxLines = 1,
                    constraints = if (constraints.hasBoundedWidth) {
                        Constraints(maxWidth = constraints.maxWidth)
                    } else {
                        Constraints()
                    },
                )
                laid.value = result
                // The box wraps nothing, but it is still measured and placed inside the text's box.
                val inner = measurable.measure(Constraints())
                layout(result.size.width, result.size.height) { inner.place(0, 0) }
            },
    )
}

// The rows' spoken labels are made from the read's own age, never the tick's, so a row is not
// re-announced every second (brief sh-2a, accessibility).

/** "2 questions · <headline>", "permission · <headline>", or "asking…" while it is not known. */
private fun askLine(session: BoardSession): String {
    session.stepLine?.let { return it }
    val headline = session.askHeadline
    val asked = when {
        headline.isNullOrBlank() -> "asking…"
        session.askKind == AskKind.Permission -> "permission · $headline"
        session.askCount > 1 -> "${session.askCount} questions · $headline"
        else -> headline
    }
    return listOfNotNull(session.project?.takeIf { it.isNotBlank() }, asked).joinToString(" · ")
}

private fun waitingDescription(session: BoardSession, readAtMs: Long): String {
    // No waitingSinceMs, no timer on the ticket: nothing is spoken as a wait either (item 7).
    val waiting = session.waitingSinceMs?.let { "waiting ${minutesWords(SessionRules.ageMs(readAtMs, it))}" }
    return parts(
        session.title,
        session.project,
        "needs you",
        session.stepLine,
        waiting,
    )
}

private fun runningDescription(session: BoardSession, readAtMs: Long): String {
    val age = SessionRules.ageMs(readAtMs, session.startedMs ?: session.sinceMs)
    val agents = session.runningChildren
    return parts(
        session.title,
        session.project, session.nowLine,
        "running ${minutesWords(age)}",
        if (agents > 0) "$agents ${if (agents == 1) "agent" else "agents"}" else null,
        // The same progress the row draws, so a row read only by TalkBack says it too (brief ind-2).
        session.todoTotal?.takeIf { it > 0 }?.let { total ->
            val done = (session.todoDone ?: 0).coerceIn(0, total)
            "$done of $total done"
        },
    )
}

private fun finishedDescription(session: BoardSession, readAtMs: Long): String {
    val said = session.saidLine?.takeIf { it.isNotBlank() }?.let { "said: $it" }
    if (session.state == SessionState.Failed) return parts(session.title, said, session.project, "failed")
    val age = SessionRules.ageMs(readAtMs, session.finishedMs ?: session.sinceMs)
    return parts(
        session.title,
        said,
        session.project,
        "finished ${agoWords(age)}",
        if (session.unread) "unread" else null,
    )
}

/** The spoken parts, in order, with the empty and unknown ones left out. */
private fun parts(vararg values: String?): String =
    values.filterNotNull().filter { it.isNotBlank() }.joinToString(", ")

private fun minutesWords(ageMs: Long): String {
    val minutes = ageMs.coerceAtLeast(0L) / 60_000L
    return when {
        minutes < 1L -> "less than a minute"
        minutes == 1L -> "1 minute"
        else -> "$minutes minutes"
    }
}

private fun agoWords(ageMs: Long): String {
    val minutes = ageMs.coerceAtLeast(0L) / 60_000L
    return when {
        minutes < 1L -> "less than a minute ago"
        minutes == 1L -> "1 minute ago"
        minutes < 60L -> "$minutes minutes ago"
        else -> "${minutes / 60L} ${if (minutes / 60L == 1L) "hour" else "hours"} ago"
    }
}

/** The hold's spoken action on a session, wherever a session takes a hold. */
internal const val OPEN_IN_OPENCODE = "Open in OpenCode"

/** Let scroll and ticket drag take movement until the hold wins. Then intercept before either. */
internal fun Modifier.sessionPress(
    key: String,
    shown: State<BoardSession>,
    open: State<(BoardSession) -> Unit>,
    preview: RowPeek?,
): Modifier = pointerInput(key, preview) {
    if (preview == null) return@pointerInput
    awaitEachGesture {
        val down = awaitFirstDown()
        down.consume()
        val held = awaitLongPressOrCancellation(down.id)
        if (held == null) {
            val up = currentEvent.changes.singleOrNull() ?: return@awaitEachGesture
            if (up.id == down.id && up.changedToUp()) {
                up.consume()
                open.value(shown.value)
            }
            return@awaitEachGesture
        }
        if (held.id != down.id || !held.pressed) return@awaitEachGesture
        val row = shown.value
        preview.start(row)
        try {
            while (true) {
                val change = awaitPointerEvent(PointerEventPass.Initial).changes.singleOrNull()
                    ?: return@awaitEachGesture
                if (change.id != down.id || change.isConsumed) return@awaitEachGesture
                preview.arm(held.position.y - change.position.y >= 72.dp.toPx())
                change.consume()
                if (!change.pressed) {
                    if (preview.armed) open.value(row)
                    break
                }
            }
        } finally {
            preview.close()
        }
    }
}

/**
 * An age as a pass timer (brief sh-2a): "7:12" under an hour, "1h 04m" from an hour. Negative
 * ages are already clamped at zero by the rows; this is only the shape of the text.
 */
fun passTimer(ageMs: Long): String {
    val ms = ageMs.coerceAtLeast(0L)
    if (ms < 3_600_000L) {
        val totalSeconds = ms / 1_000L
        val minutes = totalSeconds / 60L
        val seconds = totalSeconds % 60L
        return "$minutes:${seconds.toString().padStart(2, '0')}"
    }
    val hours = ms / 3_600_000L
    val minutes = (ms % 3_600_000L) / 60_000L
    return "${hours}h ${minutes.toString().padStart(2, '0')}m"
}

/** A finished age: "now", "12m ago", "3h ago". Days are not on the pass (the windows are hours). */
fun passAgo(ageMs: Long): String {
    val ms = ageMs.coerceAtLeast(0L)
    return when {
        ms < 60_000L -> "now"
        ms < 3_600_000L -> "${ms / 60_000L}m ago"
        else -> "${ms / 3_600_000L}h ago"
    }
}

/**
 * A row's age on the pass: the time the row has been in its state on the server's clock plus the
 * phone's time since that read, added first and clamped once (brief sh-2f note 6). Clamping the
 * server's part alone dropped its sign, so a start the server had not reached yet counted up from
 * zero and snapped back to 0:00 at every poll; a start still in the future now reads 0:00 until the
 * clock reaches it. [nowMs] is the ticking clock, [readAtMs] the wall clock of the last Ok read,
 * [sinceMs] the row's own start or finish.
 */
fun passAgeMs(nowMs: Long, readAtMs: Long, sinceMs: Long): Long =
    (readAtMs - sinceMs + (nowMs - readAtMs)).coerceAtLeast(0L)

/** The frozen link's header: "last seen 34s ago", "last seen 3m ago", "last seen 2h ago". */
fun passSeen(ageMs: Long): String {
    val ms = ageMs.coerceAtLeast(0L)
    return "last seen " + when {
        ms < 60_000L -> "${ms / 1_000L}s ago"
        ms < 3_600_000L -> "${ms / 60_000L}m ago"
        else -> "${ms / 3_600_000L}h ago"
    }
}
