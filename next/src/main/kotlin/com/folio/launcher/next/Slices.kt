package com.folio.launcher.next

import com.folio.launcher.BuildConfig
import com.folio.launcher.data.AskStart
import com.folio.launcher.next.pages.DoubtRow
import com.folio.launcher.next.pages.Doubts
import com.folio.launcher.next.pages.result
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
    val ai: String,
    val music: Boolean,
    val media: Boolean,
    val quote: String,
    val author: String,
    val lines: List<LineRow>,
    val hint: String,
    val onboarding: String,
    val clock: Boolean,
    val refused: Boolean,
    val waiting: Boolean,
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

/** What one press did. [token] is the one the press carried; [n] makes each answer a change of the slice, so that
 *  "Starting…" ends even when a second press gets the same answer as the first. */
@Serializable
internal data class OutcomeRow(val token: String, val started: Boolean, val text: String, val result: String, val n: Long)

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
internal data class GridSlice(val keys: List<String>, val recent: Int)

@Serializable
internal data class LookSlice(
    val theme: String,
    /** The stored choice, "auto" among them; [theme] is what it gives now. */
    val chosen: String,
    val speed: Float,
    val calm: Boolean,
    val hour: Float,
    /** The 3D scene is there: false once it is turned off after crashes, can't open or is lost. */
    val scene: Boolean,
    /** As `PetInput.weather`, pet or no pet; 0 when unknown. */
    val weather: Int,
    /** "Light and dark" as stored, and what it gives now. */
    val sky: String,
    val day: Boolean,
    /** Android accessibility is on: TalkBack, Voice Access, Switch Access or any other service. Long lists then keep every row. */
    val explored: Boolean = false,
    /** The scene's picture of [theme] is on screen. A stage look shows its own ground until it is. */
    val drawn: Boolean = false,
    /** Voyage is seen from the pilot's seat. */
    val seat: Boolean = false,
)

@Serializable
internal data class RouteEvent(val page: String, val reset: Boolean, val docket: Boolean = false, val away: Boolean = false, val group: String = "", val sent: Boolean = false)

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
        ai = s.aiLabel,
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
            else -> ""
        },
        onboarding = when (s.onboarding) {
            OnboardingStep.Role -> "role"
            OnboardingStep.Wallpaper -> "wallpaper"
            OnboardingStep.Access -> "access"
            null -> ""
        },
        clock = s.showClock,
        refused = s.startOnPass,
        waiting = s.sessionGroups.waiting.isNotEmpty(),
    )
}

/** A hub line about agents at work. The hub doesn't mark them, so its words do. */
private val AGENTS_WORKING = Regex("\\bagents?\\b.{0,20}\\bworking\\b", RegexOption.IGNORE_CASE)

/** How many sessions work now, for the scene's lights. A board that is old or out of reach counts none. */
internal fun agentsWorking(s: HomeUiState): Int =
    if (s.homeLink == HomeLink.Live && !s.boardPreRead) s.sessionGroups.running.size.coerceAtMost(8) else 0

internal fun dockSlice(s: HomeUiState) = DockSlice(s.rail.map { DockSlot(it.app?.key.orEmpty(), it.pinned) })

/** The most apps opened last that go in front: three turns of the drawer's wheel. */
private const val LAST_OPENED = 36

/** As today's Compose grid has it, the dock's and hidden apps left out, but with the last opened in front, newest first. */
internal fun gridSlice(apps: List<LaunchableApp>, rail: Set<String>, launches: Map<String, List<Long>>, hidden: Set<String>): GridSlice {
    val ranked = Ranking.drawer(apps, rail, launches, hidden = hidden)
    val last = ranked.mapNotNull { app -> launches[app.packageName]?.maxOrNull()?.let { app to it } }
        .sortedByDescending { it.second }
        .distinctBy { it.first.packageName }
        .take(LAST_OPENED)
        .map { it.first }
    return GridSlice((last + ranked).map { it.key }.distinct(), last.size)
}

internal fun pagesSlice(s: HomeUiState) = PagesSlice(s.pageLayout.pages.map { it.wire }, s.pageLayout.homeIndex, BuildConfig.TRIAL)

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
        tokenOf(done.token)?.let { OutcomeRow(it, done.start is AskStart.Started, done.start.line, done.start.result, done.n) }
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
