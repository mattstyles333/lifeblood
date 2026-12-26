package com.folio.launcher.next

import com.folio.launcher.FolioApp
import com.folio.launcher.HomeViewModel
import com.folio.launcher.data.HomeUiState
import com.folio.launcher.data.LaunchableApp
import com.folio.launcher.next.pages.Gym
import com.folio.launcher.next.pages.HealthDesk
import com.folio.launcher.next.pages.Notebook
import com.folio.launcher.next.pages.Onboarding
import com.folio.launcher.next.pages.SettingsDesk
import com.folio.launcher.next.pages.Shown
import com.folio.launcher.next.pages.Doubts
import com.folio.launcher.next.pages.askSlices
import com.folio.launcher.next.pages.daySlices
import com.folio.launcher.next.pages.feedSlices
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.conflate
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json

internal val wireJson = Json { encodeDefaults = true }

/** One slice: what it is made from, and how it is written. A value equal to the last one sent is not sent again. */
internal class Slice<T : Any>(val code: Int, val values: Flow<T>, val write: (T) -> ByteArray)

private inline fun <reified T : Any> json(code: Int, values: Flow<T>): Slice<T> =
    Slice(code, values) { wireJson.encodeToString(it).toByteArray() }

/**
 * Sends the interface what changed, and all of it again to a new one. Everything here runs in turn on one thread of its own,
 * never the main one. [post] is `BloodView.postEvent`: false means the view has no thread to take it.
 */
internal class Publisher(
    private val scope: CoroutineScope,
    private val slices: List<Slice<*>>,
    private val post: (Int, ByteArray) -> Boolean,
) {
    @OptIn(ExperimentalCoroutinesApi::class)
    private val line = Dispatchers.Default.limitedParallelism(1)
    private var job: Job? = null

    /** What the interface has now, by code. [line] only. */
    private val has = HashMap<Int, Any>()

    fun start() {
        if (job?.isActive == true) return
        job = scope.launch(line) { for (slice in slices) launch { follow(slice) } }
    }

    fun stop() {
        job?.cancel()
        job = null
    }

    /** Returns once the interface has had the slice [code]. */
    suspend fun holds(code: Int) {
        while (!withContext(line) { code in has }) delay(HOLDS_MS)
    }

    /** The view has a new interface behind it, which knows nothing yet. */
    fun again() {
        stop()
        scope.launch(line) { has.clear() }
        start()
    }

    private suspend fun <T : Any> follow(slice: Slice<T>) = slice.values.distinctUntilChanged().conflate().collect { value ->
        if (has[slice.code] == value) return@collect
        if (post(slice.code, slice.write(value))) has[slice.code] = value else has.remove(slice.code)
    }

    private companion object {
        const val HOLDS_MS = 50L
    }
}

private data class GridInput(
    val apps: List<LaunchableApp>,
    val rail: Set<String>,
    val launches: Map<String, List<Long>>,
    val hidden: Collection<String>,
)

/** Every slice there is. Settings' is sent only while it is on screen. A page's own is sent only while it or its neighbour is on screen. */
internal fun slices(model: HomeViewModel, look: Flow<LookSlice>, pet: Flow<PetSlice>, ears: Ears, tokens: AskTokens): List<Slice<*>> {
    val book = IconBook()
    val app = model.getApplication<FolioApp>()
    fun <T : Any> of(pick: (HomeUiState) -> T): Flow<T> = model.state.map { pick(it) }
    // Before the first list is read there is nothing to say; an empty one would blank the dock. Both slices below number
    // their icons in the same book on the same thread, so they agree.
    val apps = of { it.apps to it.hiddenPackages }.distinctUntilChanged()
    return listOf(
        json(Bridge.LOOK, look),
        json(Bridge.PET, pet),
        json(Bridge.ONBOARDING, Onboarding.slices(model)),
        json(Bridge.IMPORT, com.folio.launcher.next.pages.Import.source.slices),
        json(Bridge.PAGES, of(::pagesSlice)),
        json(Bridge.HOME, of(::homeSlice)),
        Slice(Bridge.ICONS, apps.map { (all, _) -> book.number(all) }, IconBook::batch),
        json(
            Bridge.APPS,
            apps.map { (all, hidden) ->
                val ids = book.number(all)
                AppsSlice(
                    all.mapIndexed { at, app ->
                        AppRow(app.key, app.label, ids.getOrNull(at)?.id ?: 0, app.paused, app.packageName in hidden)
                    },
                )
            },
        ),
        json(Bridge.DOCK, of(::dockSlice)),
        json(Bridge.OPENS, of { OpensSlice(it.launches) }),
        json(
            Bridge.GRID,
            of { s -> GridInput(s.apps, s.rail.mapNotNull { it.app?.packageName }.toSet(), s.launches, s.hiddenPackages) }
                .distinctUntilChanged()
                .map { gridSlice(it.apps, it.rail, it.launches, it.hidden.toSet()) },
        ),
        *com.folio.launcher.next.pages.sessionSlices(model),
        Slice(
            Bridge.SEARCH,
            combine(
                combine(model.state, model.searchHint, model.searchPicks, ears.state, Doubts.state) { state, hint, picks, heard, memory ->
                    searchSlice(state, hint, picks, heard, tokens::theirs, memory)
                },
                Shown.searches,
                ::Pair,
            ),
        ) { (slice, _) -> wireJson.encodeToString(slice.copy(now = System.currentTimeMillis())).toByteArray() },
        json(Bridge.ASK, Shown.near(model, "ask") { askSlices(model, tokens::theirs) }),
        json(Bridge.NOTES, Shown.near(model, "notebook") { Notebook.slices(app) }),
        json(Bridge.FEED, Shown.near(model, "feed") { feedSlices(app) }),
        json(Bridge.DAY, Shown.near(model, "day") { daySlices(app) }),
        json(Bridge.HEALTH, Shown.near(model, "health") { HealthDesk.slices(app) }),
        json(Bridge.GYM, Shown.near(model, "gym") { Gym.slices(app) }),
        json(Bridge.SETTINGS, SettingsDesk.slices(model)),
    )
}
