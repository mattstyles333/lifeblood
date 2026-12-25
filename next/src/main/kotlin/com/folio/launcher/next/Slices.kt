package com.folio.launcher.next

import com.folio.launcher.BuildConfig
import com.folio.launcher.data.AskStart
import com.folio.launcher.next.pages.DoubtRow
import com.folio.launcher.next.pages.Doubts
import com.folio.launcher.next.pages.result
import com.folio.launcher.data.BoardSession
import com.folio.launcher.data.HomeLink
import com.folio.launcher.data.HomeUiState
import com.folio.launcher.data.LaunchableApp
import com.folio.launcher.data.LocalAnswer
import com.folio.launcher.data.OnboardingStep
import com.folio.launcher.data.Ranking
import com.folio.launcher.data.RingerVisual
import com.folio.launcher.data.SearchHint
import com.folio.launcher.data.SearchRoute
import com.folio.launcher.data.SearchTarget
import com.folio.launcher.data.SearchTargets
import com.folio.launcher.data.SessionPeek
import com.folio.launcher.search.SearchTab
import com.folio.launcher.search.searchTabs
import java.time.Instant
import java.time.ZoneId
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

// What each slice carries. `blood/app/model.blood` and the screens read them by these names; a field they don't know is
// ignored there. Every one is a whole value, so two equal ones are never sent twice.

@Serializable
internal data class LineRow(val id: String, val kind: String, val text: String, val detail: String, val action: String, val live: Boolean)

@Serializable
internal data class HomeSlice(
    @SerialName("default") val isDefault: Boolean,
    val ringer: String,
    val charging: Boolean,
    val charge: Float,
    val music: Boolean,
    val media: Boolean,
    val quote: String,
    val author: String,
    val lines: List<LineRow>,
    val hint: String,
    val onboarding: String,
)

@Serializable
internal data class AppRow(val key: String, val label: String, val icon: Int, val paused: Boolean, val hidden: Boolean)

@Serializable
internal data class AppsSlice(val apps: List<AppRow>)

@Serializable
internal data class DockSlot(val key: String, val pinned: Boolean)

@Serializable
internal data class DockSlice(val slots: List<DockSlot>)

@Serializable
internal data class PagesSlice(val order: List<String>, val home: Int, val trial: Boolean)

@Serializable
internal data class SessionItem(
    val root: String,
    val open: String,
    val title: String,
    val state: String,
    /** Wall-clock ms, as every time here. */
    val since: Long,
    val project: String,
    val children: Int,
    val ask: String,
    val headline: String,
    val unread: Boolean,
)

@Serializable
internal data class SessionsSlice(
    val link: String,
    val summary: String,
    val read: Long,
    /** The rows are from before this start: their timers stand still at [read]. */
    val old: Boolean,
    val held: Boolean,
    val more: Boolean,
    val waiting: List<SessionItem>,
    val running: List<SessionItem>,
    val finished: List<SessionItem>,
)

/** `open` is "" when no docket is open. */
@Serializable
internal data class PeekSlice(
    val open: String = "",
    val root: String = "",
    val title: String = "",
    val project: String = "",
    val state: String = "",
    val since: Long = 0,
    val loading: Boolean = false,
    val failed: Boolean = false,
    val said: String = "",
    val asks: Int = 0,
    val sending: Boolean = false,
    val notice: String = "",
)

/** `to` is what the command `send` takes, or "apps" and "opencode", which it doesn't. */
@Serializable
internal data class TabRow(val to: String, val name: String, val hint: String)

@Serializable
internal data class ProjectRow(val directory: String, val label: String)

/** What the brain adds for [query] only: an app's key, a piece of music to play, or a line of text. */
@Serializable
internal data class AnswerRow(
    val query: String,
    val text: String = "",
    val waiting: Boolean = false,
    val app: String = "",
    val music: String = "",
)

/** What one press did. [token] is the one the press carried. */
@Serializable
internal data class OutcomeRow(val token: String, val started: Boolean, val text: String, val result: String)

@Serializable
internal data class SearchSlice(
    val tabs: List<TabRow>,
    val ai: String,
    val picks: Map<String, String>,
    val answer: AnswerRow,
    val suggestions: List<String>,
    val projects: List<ProjectRow>,
    val ticket: String,
    val sending: Boolean,
    val outcome: OutcomeRow?,
    val doubts: List<DoubtRow>,
    val standing: DoubtRow?,
    val mic: String,
    val heard: String,
    /** Hex is installed and on. Without it the mic has nothing to start. */
    val ears: Boolean,
    val note: String,
    /** Wall clock and the start of today, for ranking and time answers. */
    val now: Long,
    val today: Long,
    /** Each zone a time answer may name: offset in seconds, when it next changes (0: not within days) and the offset after. */
    val zones: Map<String, List<Long>>,
)

@Serializable
internal data class OpensSlice(val opens: Map<String, List<Long>>)

@Serializable
internal data class GridSlice(val keys: List<String>)

@Serializable
internal data class LookSlice(val theme: String, val speed: Float, val calm: Boolean, val hour: Float)

@Serializable
internal data class RouteEvent(val page: String, val reset: Boolean)

@Serializable
internal data class ShortcutRow(val id: String, val label: String)

@Serializable
internal data class ShortcutsEvent(val key: String, val items: List<ShortcutRow>)

internal fun homeSlice(s: HomeUiState): HomeSlice {
    val agent = s.agentQuote
    return HomeSlice(
        isDefault = s.isDefaultHome,
        ringer = when (s.mode) {
            RingerVisual.Sound -> "sound"
            RingerVisual.Vibrate -> "vibrate"
            RingerVisual.Silent -> "silent"
        },
        charging = s.charging,
        charge = if (s.charge.isFinite()) s.charge.coerceIn(0f, 1f) else 0f,
        music = s.musicPlaying,
        media = s.musicPresent,
        // An agent's quote takes the daily one's place, as on Opagent's own home.
        quote = agent?.text ?: s.quote,
        author = if (agent != null) agent.detail.orEmpty() else s.quoteAuthor,
        lines = s.homeLines.map {
            LineRow(it.id, it.kind.name.lowercase(), it.text, it.detail.orEmpty(), it.action.orEmpty(), AGENTS_WORKING.containsMatchIn(it.text))
        },
        hint = when {
            s.silentHint && s.mode == RingerVisual.Silent -> "silent"
            s.mediaHint -> "media"
            else -> ""
        },
        onboarding = when (s.onboarding) {
            OnboardingStep.Role -> "role"
            OnboardingStep.Wallpaper -> "wallpaper"
            OnboardingStep.Access -> "access"
            null -> ""
        },
    )
}

/** A hub line about agents at work. The hub doesn't mark them, so its words do. */
private val AGENTS_WORKING = Regex("\\bagents?\\b.{0,20}\\bworking\\b", RegexOption.IGNORE_CASE)

/** How many sessions work now, for the scene's lights. A board that is old or out of reach counts none. */
internal fun agentsWorking(s: HomeUiState): Int =
    if (s.homeLink == HomeLink.Live && !s.boardPreRead) s.sessionGroups.running.size.coerceAtMost(8) else 0

internal fun dockSlice(s: HomeUiState) = DockSlice(s.rail.map { DockSlot(it.app?.key.orEmpty(), it.pinned) })

/** As today's Compose grid has it: the dock's and hidden apps left out, most used first, then A to Z. */
internal fun gridSlice(apps: List<LaunchableApp>, rail: Set<String>, launches: Map<String, List<Long>>, hidden: Set<String>) =
    GridSlice(Ranking.drawer(apps, rail, launches, hidden = hidden).map { it.key })

internal fun pagesSlice(s: HomeUiState) = PagesSlice(s.pageLayout.pages.map { it.wire }, s.pageLayout.homeIndex, BuildConfig.TRIAL)

internal fun sessionsSlice(s: HomeUiState) = SessionsSlice(
    link = when (s.homeLink) {
        HomeLink.NotSet -> "not_set"
        HomeLink.Live -> "live"
        is HomeLink.Offline -> "offline"
        is HomeLink.NotAnswering -> "not_answering"
        HomeLink.Refused -> "refused"
    },
    summary = s.openCodeSummary,
    read = s.openCodeReadAtMs,
    old = s.boardPreRead,
    held = s.passHeld,
    more = s.sessionGroups.more,
    waiting = s.sessionGroups.waiting.map(::item),
    running = s.sessionGroups.running.map(::item),
    finished = s.sessionGroups.finished.map(::item),
)

private fun item(b: BoardSession) = SessionItem(
    root = b.rootId,
    open = b.openId,
    title = b.title,
    state = b.state.name.lowercase(),
    since = b.sinceMs,
    project = b.project.orEmpty(),
    children = b.runningChildren,
    ask = b.askKind?.name?.lowercase().orEmpty(),
    headline = b.askHeadline.orEmpty(),
    unread = b.unread,
)

internal fun peekSlice(p: SessionPeek?) = if (p == null) PeekSlice() else PeekSlice(
    open = p.openId,
    root = p.rootId,
    title = p.title,
    project = p.project,
    state = p.state.name.lowercase(),
    since = p.sinceMs,
    loading = p.loading,
    failed = p.failed,
    said = p.said,
    asks = p.asks.size,
    sending = p.sendingId.isNotEmpty(),
    notice = p.notice?.text.orEmpty(),
)

internal fun searchTargets(s: HomeUiState): List<SearchTarget> =
    SearchTargets.available(s.apps, s.aiPackage, openCodeConnected = s.searchOpenCode)

/** The name a target goes by in both directions. A connected OpenCode is reached by `ask_opencode` instead. */
internal fun wire(target: SearchTarget, connected: Boolean): String = when (target) {
    SearchTarget.Web -> "web"
    SearchTarget.Maps -> "maps"
    is SearchTarget.Ai -> if (connected && SearchTab(target).openCode) "opencode" else "ai:${target.packageName}"
}

internal fun searchSlice(
    s: HomeUiState,
    hint: SearchHint,
    picks: Map<String, String>,
    ears: Ears.State,
    tokenOf: (Long) -> String?,
    memory: Doubts.Memory,
) = SearchSlice(
    tabs = searchTabs(searchTargets(s)).map { tab ->
        TabRow(tab.target?.let { wire(it, s.searchOpenCode) } ?: "apps", tab.name, tab.hint)
    },
    ai = s.aiLabel,
    picks = picks,
    answer = AnswerRow(
        query = hint.query,
        text = hint.answer,
        waiting = hint.answering,
        app = hint.app?.key.orEmpty(),
        music = (hint.route as? SearchRoute.Music)?.term.orEmpty(),
    ),
    suggestions = Ranking.suggest(
        apps = s.apps.filter { it.packageName !in s.hiddenPackages },
        rail = s.rail.mapNotNull { it.app },
        launches = s.launches,
    ).map { it.key },
    projects = s.searchProjects.map { ProjectRow(it.directory, it.label) },
    ticket = s.askTicket.toString(),
    sending = s.askSending,
    outcome = s.askOutcome?.let { done ->
        tokenOf(done.token)?.let { OutcomeRow(it, done.start is AskStart.Started, done.start.line, done.start.result) }
    },
    doubts = memory.rows,
    standing = memory.standing,
    mic = ears.mic,
    heard = ears.heard,
    ears = ears.available,
    note = ears.note,
    // Stamped as it is sent: a time in here would make every change of anything look new.
    now = 0,
    today = Ranking.startOfDay(System.currentTimeMillis()),
    zones = zoneTable(System.currentTimeMillis() / 1000),
)

private var zoneDay = -1L
private var zones: Map<String, List<Long>> = emptyMap()

/** Read again once a day; a change up to three days either side is in it. */
private fun zoneTable(now: Long): Map<String, List<Long>> {
    if (now / 86_400 != zoneDay) {
        val from = Instant.ofEpochSecond(now - 3 * 86_400)
        zones = LocalAnswer.zoneIds.associateWith { id ->
            val rules = ZoneId.of(id).rules
            val before = rules.getOffset(from).totalSeconds.toLong()
            val change = rules.nextTransition(from)?.takeIf { it.instant.epochSecond < now + 3 * 86_400 }
            listOf(before, change?.instant?.epochSecond ?: 0L, change?.offsetAfter?.totalSeconds?.toLong() ?: before)
        }
        zoneDay = now / 86_400
    }
    return zones
}
