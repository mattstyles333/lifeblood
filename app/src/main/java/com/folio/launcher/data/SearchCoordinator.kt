package com.folio.launcher.data

import android.content.Context
import android.os.SystemClock
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * Coordinates Search routing, OpenRouter/Jev key status, connection warming, cache invalidation,
 * and Bing quote fitting off [HomeViewModel].
 */
internal class SearchCoordinator(
    private val app: Context,
    private val scope: CoroutineScope,
    private val prefsStore: PrefsStore,
    private val usageStore: UsageStore,
    private val appsRepo: AppRepository,
    private val launchesNow: () -> Map<String, List<Long>>,
    private val brainState: () -> Pair<BrainStatus?, BrainStatus?>,
    private val updateBrain: (brain: BrainStatus?, pasted: BrainStatus?) -> Unit,
) {
    private val searchQuery = MutableStateFlow("")
    private val _searchHint = MutableStateFlow(SearchHint())
    val searchHint: StateFlow<SearchHint> = _searchHint.asStateFlow()

    private val searchCache = SearchCache(scope)
    private var jevWarmedAt: Long? = null
    private var jevPausedUntil = 0L
    private var keyCheck: Job? = null

    fun start() {
        scope.launch { searchQuery.collectLatest(::think) }
        scope.launch(Dispatchers.Default) {
            appsRepo.apps.collect {
                Ranking.prepareSearch(it)
                searchCache.appsChanged(it)
            }
        }
    }

    fun onSearchQuery(query: String) {
        searchQuery.value = query.trim()
    }

    fun onSearchOpened() {
        scope.launch {
            val key = prefsStore.data.first().openRouterKey
            val now = SystemClock.elapsedRealtime()
            if (!jevMayAsk(key) || !SearchBrain.warmDue(now, jevWarmedAt)) return@launch
            jevWarmedAt = now
            OpenRouter(key).warm()
        }
    }

    private suspend fun think(query: String) {
        _searchHint.value = SearchHint(query = query)
        // Search shows a sum, a unit or a time itself, on the keystroke: nobody needs asking.
        if (LocalAnswer.evaluate(query) != null) return
        val key = prefsStore.data.first().openRouterKey
        if (!jevMayAsk(key)) return
        if (query.length < SearchBrain.MIN_CHARS) return
        val apps = appsRepo.apps.value
        val offer = withContext(Dispatchers.Default) {
            if (!SearchBrain.worthAsking(query, apps)) return@withContext null
            searchCache.offer(apps, launchesNow())
        } ?: return
        val known = searchCache.answers(key, offer, query)
        if (known == null) delay(SearchBrain.PAUSE_MS)
        val asked = known ?: searchCache.ask(key, offer, query) {
            val router = OpenRouter(key)
            router.decide(SearchBrain.state(query), offer.questions).also { noteJevStatus(key, router) }
        }
        val answers = asked.await() ?: return
        when (val route = SearchBrain.route(query, answers) ?: return) {
            is SearchRoute.App -> {
                val app = offer.options[route.name] ?: return
                _searchHint.value = SearchHint(query, route, app = app)
            }
            SearchRoute.Answer -> {
                val written = searchCache.line(key, query)
                if (written?.isCompleted != true) _searchHint.value = SearchHint(query, route, answering = true)
                if (written == null && known != null) delay(SearchBrain.PAUSE_MS)
                val writing = written ?: searchCache.write(key, query) {
                    val router = OpenRouter(key)
                    router.write(SearchBrain.ANSWER_SYSTEM, query).also { noteJevStatus(key, router) }
                        ?.let { SearchBrain.cleanAnswer(it).orEmpty() }
                }
                val line = writing.await()
                _searchHint.value = if (!line.isNullOrEmpty()) {
                    SearchHint(query, route, answer = line)
                } else {
                    SearchHint(query)
                }
            }
            is SearchRoute.Music -> _searchHint.value = SearchHint(query, route)
            // Both have a tab of their own, always one press away.
            SearchRoute.Web, SearchRoute.Ask -> Unit
        }
    }

    /** Spotify searching for [term]. False when it didn't open. */
    fun playMusic(host: Context, term: String): Boolean = Spotify.search(host, term).also { opened ->
        if (opened) scope.launch { usageStore.record(Spotify.PACKAGE) }
    }

    suspend fun fitQuote(shot: WallpaperRepository.BingShot, salt: Int): Int? {
        val key = prefsStore.data.first().openRouterKey
        if (!jevMayAsk(key)) return null
        val quotes = QuoteBank.load(app)
        val shortlist = QuoteFit.shortlist(quotes.size, QuoteBank.todayIndex(), salt)
        val (photo, questions) = QuoteFit.request(QuoteFit.describe(shot.caption, shot.credit), quotes, shortlist)
        val router = OpenRouter(key)
        val answers = router.decide(photo, questions)
        noteJevStatus(key, router)
        return answers?.let { QuoteFit.pick(it, shortlist) }
    }

    private fun jevMayAsk(key: String): Boolean {
        val (brain, _) = brainState()
        return key.isNotEmpty() && brain != BrainStatus.Rejected && brain != BrainStatus.NoCredit &&
            SystemClock.elapsedRealtime() >= jevPausedUntil
    }

    private suspend fun noteJevStatus(key: String, router: OpenRouter) {
        val httpStatus = router.lastStatus
        if (httpStatus == OpenRouter.RATE_LIMITED) jevPausedUntil = SystemClock.elapsedRealtime() + JEV_PAUSE_MS
        val status = OpenRouter.keyStatus(httpStatus, overLimit = router.lastOverLimit)
        if (status == null && httpStatus !in 200..299) return
        if (prefsStore.data.first().openRouterKey != key) return
        val (brain, pasted) = brainState()
        if (pasted == BrainStatus.Checking) return
        if (status != null) {
            updateBrain(status, null)
        } else if (pasted == BrainStatus.Refused || pasted == BrainStatus.Kept) {
            // The saved key just worked: what was said about the other one is over.
            updateBrain(brain, null)
        }
    }

    fun setOpenRouterKey(text: String): Boolean {
        val key = text.trim()
        if (!OpenRouter.looksLikeKey(key)) return false
        val (brain, _) = brainState()
        updateBrain(brain, BrainStatus.Checking)
        keyCheck?.cancel()
        keyCheck = scope.launch {
            val checked = OpenRouter(key).check()
            val saved = prefsStore.data.first().openRouterKey
            // A saved key gives way only to one OpenRouter confirmed; with none, no answer still saves.
            if (checked == true || (checked == null && saved.isEmpty())) {
                prefsStore.update { it.copy(openRouterKey = key) }
                jevPausedUntil = 0L
            }
            val (currentBrain, _) = brainState()
            when {
                checked == true -> updateBrain(BrainStatus.Ready, null)
                checked == null && saved.isEmpty() -> updateBrain(BrainStatus.Unverified, null)
                checked == null -> updateBrain(currentBrain, BrainStatus.Kept)
                saved.isEmpty() -> updateBrain(currentBrain, BrainStatus.Rejected)
                key == saved -> updateBrain(BrainStatus.Rejected, null)
                currentBrain == BrainStatus.Rejected || currentBrain == BrainStatus.NoCredit ->
                    updateBrain(currentBrain, BrainStatus.Rejected)
                else -> updateBrain(currentBrain, BrainStatus.Refused)
            }
        }
        return true
    }

    /** True if the saved key itself was out of credit, whatever is shown about a pasted one; it is trusted again. */
    fun retryOpenRouterKey(): Boolean {
        val (brain, pasted) = brainState()
        if (brain != BrainStatus.NoCredit) return false
        updateBrain(null, pasted.takeIf { it == BrainStatus.Checking })
        return true
    }

    fun clearOpenRouterKey() {
        keyCheck?.cancel()
        updateBrain(null, null)
        _searchHint.value = SearchHint()
        searchCache.clear()
        scope.launch { prefsStore.update { it.copy(openRouterKey = "") } }
    }

    companion object {
        private const val JEV_PAUSE_MS = 60_000L
    }
}
