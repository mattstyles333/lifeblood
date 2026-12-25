package com.folio.launcher.search

import android.app.Activity
import android.content.Context
import android.content.ContextWrapper
import android.view.WindowManager
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.EnterTransition
import androidx.compose.animation.ExitTransition
import androidx.compose.animation.core.animate
import androidx.compose.animation.core.snap
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectVerticalDragGestures
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.PagerDefaults
import androidx.compose.foundation.pager.PagerState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.nestedscroll.NestedScrollConnection
import androidx.compose.ui.input.nestedscroll.NestedScrollSource
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.semantics.paneTitle
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Velocity
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.folio.launcher.data.AskProject
import com.folio.launcher.data.AskStart
import com.folio.launcher.data.LaunchableApp
import com.folio.launcher.data.SearchHint
import com.folio.launcher.data.SearchTarget
import com.folio.launcher.home.sheetSpring
import com.folio.launcher.ui.AppIcon
import com.folio.launcher.ui.PrintInk
import kotlin.math.abs
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch

/** OpenCode as Search's tab needs it: the same facts, and the same rules, as the Ask overlay's. */
internal data class SearchOpenCode(
    /** A server is saved and its last read was Ok. */
    val connected: Boolean,
    val projects: List<AskProject>,
    /** A send is on its way. */
    val sending: Boolean,
    /** What this opening's last send did; another opening's is never passed in. */
    val outcome: AskStart?,
)

/**
 * Search: the typed words, one page per place they can go, and the places as tabs over the keyboard.
 * Changing the tab only changes where the next press goes; nothing is sent without one.
 */
@Composable
internal fun SearchOverlay(
    visible: Boolean,
    /** This opening. A new one starts on Apps, with no pick, failure or pull left from the last. */
    opening: Long,
    query: String,
    onQueryChange: (String) -> Unit,
    /** The rows, and the words they are for: ranked off the frame, so perhaps a keystroke behind. */
    found: SearchFound,
    /** The same, for these words, now: what Enter acts on when [found] is behind. */
    findNow: (String) -> SearchFound,
    /** What Jev may be asked about; "" away from Apps, where its answer has no place. */
    onThink: (String) -> Unit,
    hint: SearchHint,
    targets: List<SearchTarget>,
    openCodeNow: SearchOpenCode,
    accent: Color,
    iconSaturation: Float,
    webIcon: ImageBitmap?,
    musicIcon: ImageBitmap?,
    /** "Remove animations" or power saving: nothing slides. */
    still: Boolean,
    /** An app, and the words it was found with. False: it didn't open, and Search stays. */
    onLaunch: (LaunchableApp, String) -> Boolean,
    onMenu: (LaunchableApp, Rect) -> Unit,
    /** The words to one place. False: it didn't open, and Search stays. */
    onSend: (SearchTarget, String) -> Boolean,
    onMusic: (String) -> Boolean,
    /** A new session: the words and the project's directory. */
    onStartSession: (String, String) -> Unit,
    onDismiss: () -> Unit,
) {
    AnimatedVisibility(
        visible = visible,
        enter = if (still) EnterTransition.None else fadeIn(tween(180)) + slideInVertically(tween(280)) { -it / 14 },
        exit = if (still) ExitTransition.None else fadeOut(tween(140)) + slideOutVertically(tween(180)) { -it / 18 },
    ) {
        // Given back as Search starts to go, so whatever opens next finds the window as it was.
        if (visible) SearchSoftInputMode()
        key(opening) {
            val scope = rememberCoroutineScope()
            // Closing clears the words and OpenCode's result; the screen fades out still showing them.
            val last = remember { LastShown(query, openCodeNow) }
            if (visible) {
                last.words = query
                last.openCode = openCodeNow
            }
            val words = last.words
            val openCode = last.openCode
            val typed = words.trim()

            val available = remember(targets) { searchTabs(targets) }
            var tabs by remember { mutableStateOf(available) }
            val pager = remember { PagerState(currentPage = 0, pageCount = { tabs.size }) }
            val onApps by remember { derivedStateOf { pager.settledPage == 0 && !pager.isScrollInProgress } }
            LaunchedEffect(available, onApps) { tabs = tabs.follow(available, onApps) }
            val position = { pager.currentPage + pager.currentPageOffsetFraction }
            // Where a tapped tab or a let-go swipe is heading, not what slides past on the way: Enter
            // right after a tap means the tab that was tapped.
            val selected by remember { derivedStateOf { pager.targetPage.coerceIn(0, tabs.lastIndex) } }
            val tab = tabs[selected.coerceIn(0, tabs.lastIndex)]

            val list = remember { LazyListState() }
            // New words start at the top row, in the same frame, wherever the last list was scrolled
            // to and whichever page is showing.
            val listed = remember { arrayOf(found.query) }
            SideEffect {
                if (listed[0] != found.query) {
                    listed[0] = found.query
                    list.requestScrollToItem(0)
                }
            }
            var failed by remember { mutableStateOf<Pair<SearchTab, String>?>(null) }
            fun failure(on: SearchTab) = failed?.takeIf { it.first == on }?.let { "Couldn't open ${it.second}" }.orEmpty()

            // As in Ask: the first project offered is the default and stays it, and a pick is never
            // swapped for another. If either drops off the list, the button waits for a new pick.
            var first by remember { mutableStateOf(openCode.projects.firstOrNull()?.directory) }
            LaunchedEffect(openCode.projects) {
                if (first == null) first = openCode.projects.firstOrNull()?.directory
            }
            var pick by remember { mutableStateOf<String?>(null) }
            val project = (pick ?: first)?.let { dir -> openCode.projects.firstOrNull { it.directory == dir } }
            val finished = openCode.outcome is AskStart.Started

            val voice = rememberVoiceSearch(visible) { spoken -> if (visible && !finished) onQueryChange(oneLine(spoken)) }
            val heardOn = remember { arrayOf(tab) }
            LaunchedEffect(tab) {
                if (heardOn[0] != tab) voice.cancel()
                heardOn[0] = tab
            }
            LaunchedEffect(finished) { if (finished) voice.cancel() }
            val focus = remember { FocusRequester() }
            LaunchedEffect(visible) { if (visible) focus.requestFocus() }
            LaunchedEffect(visible, typed, tab.target == null) {
                onThink(if (visible && tab.target == null) typed else "")
            }

            fun launchApp(app: LaunchableApp, wordsFor: String) {
                voice.cancel()
                failed = if (onLaunch(app, wordsFor)) null else SearchTab(null) to app.label
            }

            /** [on] is the page pressed: where a failure is shown. */
            fun send(on: SearchTab, target: SearchTarget, text: String) {
                if (text.isEmpty()) return
                voice.cancel()
                failed = if (onSend(target, text)) null else on to SearchTab(target).name
            }

            fun press(on: SearchTab, text: String) {
                val target = on.target
                when {
                    target == null -> {
                        // Rows still catching up are not what was typed: look again, now.
                        val now = if (found.query == text) found else findNow(text)
                        val top = now.top
                        if (top != null) launchApp(top, now.query) else send(on, SearchTarget.Web, text)
                    }
                    // A send on its way is the only one, even if the server drops out meanwhile.
                    on.openCode && (finished || openCode.sending) -> Unit
                    on.openCode && openCode.connected -> if (text.isNotEmpty() && project != null) {
                        voice.cancel()
                        failed = null
                        onStartSession(text, project.directory)
                    }
                    // No server and no app: the page already says so.
                    on.openCode && (target as? SearchTarget.Ai)?.packageName.isNullOrEmpty() -> Unit
                    else -> send(on, target, text)
                }
            }

            val pull = remember { SearchPull(scope) }
            Box(
                Modifier
                    .fillMaxSize()
                    .semantics { paneTitle = "Search" }
                    .background(Color.Black.copy(alpha = 0.90f))
                    .mapContours {
                        val maps = tabs.indexOfFirst { it.target == SearchTarget.Maps }
                        if (maps < 0) 0f else 1f - abs(position() - maps)
                    }
                    .pullToClose(pull, still, onDismiss)
                    .windowInsetsPadding(WindowInsets.safeDrawing),
            ) {
                Column(
                    Modifier
                        .fillMaxSize()
                        .graphicsLayer { translationY = pull.px * 0.35f },
                ) {
                    SearchField(
                        query = words,
                        hint = tab.hint,
                        accent = accent,
                        focus = focus,
                        voice = voice,
                        readOnly = finished || !visible,
                        onQueryChange = {
                            voice.cancel()
                            failed = null
                            onQueryChange(it)
                        },
                        onEnter = { press(tab, it.trim()) },
                        onClose = onDismiss,
                        modifier = Modifier.padding(start = SearchMargin, end = 12.dp, top = 16.dp, bottom = 8.dp),
                    )
                    HorizontalPager(
                        state = pager,
                        modifier = Modifier
                            .weight(1f)
                            .fillMaxWidth(),
                        key = { tabs.getOrNull(it)?.name ?: it },
                        flingBehavior = PagerDefaults.flingBehavior(
                            state = pager,
                            snapAnimationSpec = if (still) snap() else sheetSpring(),
                        ),
                    ) { index ->
                        val page = tabs.getOrNull(index) ?: return@HorizontalPager
                        when {
                            page.target == null -> {
                                val answers = targets.firstOrNull { it is SearchTarget.Ai && !SearchTab(it).openCode }
                                AppsPage(
                                    found = found,
                                    hint = hint,
                                    list = list,
                                    webIcon = webIcon,
                                    musicIcon = musicIcon,
                                    answerNext = answers?.let { "Continue in ${SearchTab(it).name}" } ?: "Search Google",
                                    saturation = iconSaturation,
                                    failure = failure(page),
                                    onLaunch = { launchApp(it, found.query) },
                                    onMenu = onMenu,
                                    onGoogle = { send(page, SearchTarget.Web, typed) },
                                    onAnswer = { send(page, answers ?: SearchTarget.Web, typed) },
                                    onMusic = { term ->
                                        voice.cancel()
                                        failed = if (onMusic(term)) null else page to "Spotify"
                                    },
                                )
                            }
                            page.openCode -> OpenCodePage(
                                state = openCode,
                                installed = (page.target as? SearchTarget.Ai)?.packageName.orEmpty().isNotEmpty(),
                                typed = typed,
                                project = project,
                                picked = pick != null,
                                failure = failure(page),
                                onPick = { pick = it },
                                onPress = { press(page, typed) },
                            )
                            else -> SendPage(
                                button = when (page.target) {
                                    SearchTarget.Maps -> "Open in Maps"
                                    else -> page.hint
                                },
                                enabled = typed.isNotEmpty(),
                                status = failure(page),
                                onSend = { press(page, typed) },
                            )
                        }
                    }
                    SearchTabRow(
                        tabs = tabs,
                        selected = selected,
                        position = position,
                        accent = accent,
                        still = still,
                        onSelect = { index ->
                            if (index != pager.targetPage) voice.cancel()
                            scope.launch {
                                if (still) pager.scrollToPage(index)
                                else pager.animateScrollToPage(index, animationSpec = sheetSpring())
                            }
                        },
                        modifier = Modifier.padding(start = 8.dp, end = 8.dp, bottom = 8.dp),
                    )
                }
            }
        }
    }
}

@Composable
private fun OpenCodePage(
    state: SearchOpenCode,
    installed: Boolean,
    typed: String,
    project: AskProject?,
    picked: Boolean,
    failure: String,
    onPick: (String) -> Unit,
    onPress: () -> Unit,
) {
    val finished = state.outcome is AskStart.Started
    val note = when (state.outcome) {
        null -> ""
        AskStart.Changed -> "OpenCode's address changed. Open Search again."
        else -> state.outcome.line
    }
    SendPage(
        button = when {
            finished -> null
            state.sending -> "Starting…"
            state.connected -> "Start session"
            installed -> "Open OpenCode"
            else -> "Start session"
        },
        enabled = typed.isNotEmpty() && !state.sending && if (state.connected) project != null else installed,
        status = when {
            failure.isNotEmpty() -> failure
            note.isNotEmpty() -> note
            !state.connected -> if (installed) "" else "Couldn't reach OpenCode."
            picked && project == null -> "Pick a project again."
            state.projects.isNotEmpty() && project == null -> "Pick a project."
            else -> ""
        },
        onSend = onPress,
    ) {
        if (state.connected) ProjectPick(state.projects, project?.directory, enabled = !finished, onPick)
    }
}

/** What was on screen before Search began to close. */
private class LastShown(var words: String, var openCode: SearchOpenCode)

/** How far Search is pulled down, in pixels. Read from layout or draw, not from composition. */
private class SearchPull(private val scope: CoroutineScope) {
    var px by mutableFloatStateOf(0f)
        private set
    private var settling: Job? = null

    fun by(dy: Float) {
        settling?.cancel()
        px = (px + dy).coerceAtLeast(0f)
    }

    fun settle(still: Boolean) {
        settling?.cancel()
        if (still) {
            px = 0f
            return
        }
        settling = scope.launch { animate(px, 0f, animationSpec = sheetSpring()) { value, _ -> px = value } }
    }
}

/**
 * A pull down closes Search, from anywhere: straight on a page that doesn't scroll, or what is left
 * of a drag once the list is at its top. Each drag counts on its own, and a fling never does. The
 * pages' sideways swipe is the pager's: whichever way passes touch slop first takes the finger.
 */
@Composable
private fun Modifier.pullToClose(pull: SearchPull, still: Boolean, onClose: () -> Unit): Modifier {
    val enough = with(LocalDensity.current) { 56.dp.toPx() }
    val release by rememberUpdatedState { if (pull.px > enough) onClose() else pull.settle(still) }
    val cancel by rememberUpdatedState { pull.settle(still) }
    val connection = remember(pull) {
        object : NestedScrollConnection {
            override fun onPreScroll(available: Offset, source: NestedScrollSource): Offset {
                if (source != NestedScrollSource.UserInput || available.y >= 0f || pull.px <= 0f) return Offset.Zero
                val back = available.y.coerceAtLeast(-pull.px)
                pull.by(back)
                return Offset(0f, back)
            }

            override fun onPostScroll(consumed: Offset, available: Offset, source: NestedScrollSource): Offset {
                if (source != NestedScrollSource.UserInput || available.y <= 0f) return Offset.Zero
                pull.by(available.y)
                return Offset(0f, available.y)
            }

            override suspend fun onPreFling(available: Velocity): Velocity {
                if (pull.px <= 0f) return Velocity.Zero
                release()
                return available
            }
        }
    }
    return nestedScroll(connection).pointerInput(pull) {
        detectVerticalDragGestures(
            onDragEnd = { release() },
            onDragCancel = { cancel() },
            onVerticalDrag = { change, dy ->
                change.consume()
                pull.by(dy)
            },
        )
    }
}

/**
 * The window is `adjustNothing`, which hands Compose no keyboard inset. While Search is up it takes
 * adjustResize, as the docket does (`home/SessionPeek.kt`), so the tabs sit on the keyboard; the
 * window itself doesn't move.
 */
@Suppress("DEPRECATION")
@Composable
private fun SearchSoftInputMode() {
    val window = LocalView.current.context.activity()?.window
    DisposableEffect(window) {
        if (window == null) return@DisposableEffect onDispose { }
        fun adjust(mode: Int) {
            val rest = window.attributes.softInputMode and WindowManager.LayoutParams.SOFT_INPUT_MASK_ADJUST.inv()
            window.setSoftInputMode(rest or mode)
        }
        adjust(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
        // The manifest's own mode, not the one found: a closing docket may still have held resize.
        onDispose { adjust(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_NOTHING) }
    }
}

private tailrec fun Context.activity(): Activity? = when (this) {
    is Activity -> this
    is ContextWrapper -> baseContext.activity()
    else -> null
}

/** A plain app row: the pin picker's. */
@Composable
fun SearchRow(app: LaunchableApp, onLaunch: (LaunchableApp) -> Unit) {
    Row(
        Modifier
            .fillMaxWidth()
            .clickable { onLaunch(app) }
            .padding(vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        AppIcon(
            bitmap = app.icon,
            contentDescription = null,
            paused = app.paused,
            modifier = Modifier
                .size(40.dp)
                .clip(CircleShape),
        )
        Spacer(Modifier.width(14.dp))
        Text(
            text = app.label,
            color = PrintInk.copy(alpha = 0.92f),
            fontSize = 16.sp,
            fontWeight = FontWeight.Normal,
        )
    }
}
