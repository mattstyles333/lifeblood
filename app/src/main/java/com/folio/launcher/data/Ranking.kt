package com.folio.launcher.data

import java.lang.ref.WeakReference
import java.text.Collator
import java.text.Normalizer
import java.time.ZoneId

/**
 * An app a search found, and how. [remembered]: it was opened from this search before (see [SearchPicks]).
 * An app that is only remembered, with nothing in its name matching, carries [Ranking.MatchKind.Typo].
 */
data class SearchHit(val app: LaunchableApp, val kind: Ranking.MatchKind, val remembered: Boolean)

object Ranking {
    const val DAY_MS = 86_400_000L

    /** How far back an open counts: for ranking, and for how long UsageStore keeps it. */
    const val USAGE_WINDOW_MS = 30 * DAY_MS

    fun startOfDay(now: Long = System.currentTimeMillis()): Long {
        val zone = ZoneId.systemDefault()
        // LocalDate.ofInstant is API 34; minSdk is 31.
        return java.time.Instant.ofEpochMilli(now).atZone(zone).toLocalDate()
            .atStartOfDay(zone)
            .toInstant()
            .toEpochMilli()
    }

    fun score(timestamps: List<Long>, now: Long = System.currentTimeMillis()): Int =
        score(timestamps, now, startOfDay(now))

    /** [score] with the start of [now]'s day worked out once for a whole ranking, not once per app. */
    internal fun score(timestamps: List<Long>, now: Long, today: Long): Int {
        val d7 = now - 7 * DAY_MS
        val d30 = now - USAGE_WINDOW_MS
        var opens7 = 0
        var opens30 = 0
        var usedToday = false
        for (t in timestamps) {
            if (t >= d30) {
                opens30++
                if (t >= d7) opens7++
                if (t >= today) usedToday = true
            }
        }
        return opens7 * 4 + opens30 + if (usedToday) 2 else 0
    }

    fun isEligible(
        packageName: String,
        firstSeen: Map<String, Long>,
        launches: Map<String, List<Long>>,
        now: Long = System.currentTimeMillis(),
    ): Boolean {
        if (launches[packageName].orEmpty().isNotEmpty()) return true
        val seen = firstSeen[packageName] ?: return true
        if (seen == 0L) return true
        return now - seen >= DAY_MS
    }

    /**
     * Best first. [AllWords]: every typed word starts a different word of the label, in any order
     * ("maps google"), or it's the start of the name spaced or punctuated another way ("whats app",
     * "playstore", "mcdonalds"). [Alias]: an everyday word for the app ([AppWords]). [Typo] is the
     * last resort: a match with a slip never ranks above one without.
     */
    enum class MatchKind {
        Prefix, WordPrefix, Acronym, AllWords, Alias, Fuzzy, Typo;

        /** Scattered letters or a slip: worth listing, never enough to open an app on Enter. */
        val loose: Boolean get() = this == Fuzzy || this == Typo
    }

    /** Enter may open [hit]: it was picked for this before, or its name or an everyday word for it was typed. */
    fun opensOnEnter(hit: SearchHit): Boolean = hit.remembered || !hit.kind.loose

    /** The shortest query a slip is forgiven in: in three letters, one wrong changes too much. */
    private const val TYPO_MIN = 4

    /** The shortest start of an everyday word that counts: "br" isn't "browser" yet. */
    private const val ALIAS_MIN = 3

    /** The shortest query compared with its spaces and punctuation left out: "c++" isn't "c". */
    private const val COMPACT_MIN = 3

    /** By the label alone: never [MatchKind.Alias], which needs the package. */
    fun match(query: String, label: String): MatchKind? = match(Query(foldQuery(query)), Folded(label))

    private fun match(q: Query, label: Folded): MatchKind? {
        val query = q.text
        if (query.isEmpty()) return null
        if (label.text.startsWith(query)) return MatchKind.Prefix
        if (label.words.any { it.startsWith(query) }) return MatchKind.WordPrefix
        if (label.acronym.startsWith(query)) return MatchKind.Acronym
        if (q.words.size > 1 && eachStartsItsOwn(q.words, label.words, emptyList())) return MatchKind.AllWords
        if (q.compact.length >= COMPACT_MIN && label.compact.startsWith(q.compact)) return MatchKind.AllWords
        if (label.aliases.isNotEmpty() && eachStartsItsOwn(q.words, label.words, label.aliases)) return MatchKind.Alias
        if (fuzzy(query, label.text)) return MatchKind.Fuzzy
        if (query.length >= TYPO_MIN && label.oneSlipFrom(query)) return MatchKind.Typo
        return null
    }

    /** [query] (as typed) is an app's name, or the start of one of its words, for one of [apps]: what never needs Jev. */
    internal fun namesAnApp(query: String, apps: List<LaunchableApp>): Boolean {
        val q = foldQuery(query)
        return q.isNotEmpty() && folded(apps).any { label ->
            label.text.startsWith(q) || label.words.any { it.startsWith(q) }
        }
    }

    /**
     * Every one of [typed] (longest first) starts a different one of [words] or [aliases]. Longest
     * first, and aliases before words (a short typed word can't use most aliases), so a word is never
     * taken by one that had another choice.
     */
    private fun eachStartsItsOwn(typed: List<String>, words: List<String>, aliases: List<String>): Boolean {
        if (typed.isEmpty() || typed.size > words.size + aliases.size) return false
        val taken = BooleanArray(aliases.size + words.size)
        return typed.all { t ->
            val at = taken.indices.firstOrNull { i ->
                !taken[i] && if (i < aliases.size) {
                    if (t.length >= ALIAS_MIN) aliases[i].startsWith(t) else aliases[i] == t
                } else {
                    words[i - aliases.size].startsWith(t)
                }
            }
            if (at != null) taken[at] = true
            at != null
        }
    }

    private fun fuzzy(query: String, label: String): Boolean {
        var i = 0
        for (c in label) {
            if (i < query.length && c == query[i]) i++
        }
        return i == query.length
    }

    /**
     * [query] is one slip from the start of [text]: a letter wrong, missing or extra, or two
     * letters swapped ("spitify", "sptoify", "spotiffy" all start "spotify"). Looked for where
     * the two first differ: a slip further on can always be moved back to there. In [TYPO_MIN]
     * letters a wrong last letter, or one too many, doesn't count: what's left is just a
     * three-letter start ("film" would find "files", "moon" "monzo").
     */
    private fun slipFromStart(query: String, text: String): Boolean {
        val n = query.length
        val m = text.length
        var i = 0
        while (i < n && i < m && query[i] == text[i]) i++
        if (i == n) return true
        val loose = n > TYPO_MIN
        if (m >= n) {
            // A wrong letter: the rest lines up.
            if ((loose || i < n - 1) && text.regionMatches(i + 1, query, i + 1, n - i - 1)) return true
            // Two letters swapped.
            if (i + 1 < n && query[i] == text[i + 1] && query[i + 1] == text[i] &&
                text.regionMatches(i + 2, query, i + 2, n - i - 2)
            ) {
                return true
            }
        }
        // A letter too many in the query, or one missing from it.
        if (loose && m >= n - 1 && text.regionMatches(i, query, i + 1, n - i - 1)) return true
        return m >= n + 1 && text.regionMatches(i + 1, query, i, n - i)
    }

    private val MARKS = Regex("\\p{Mn}+")

    private val WORD_SPLIT = Regex("[\\s._\\-+/]+")

    /** What was typed, already folded ([foldQuery]), taken apart once per search and not once per app. */
    private class Query(val text: String) {
        /** Longest first: see [eachStartsItsOwn]. */
        val words = text.split(WORD_SPLIT).filter { it.isNotEmpty() }.sortedByDescending { it.length }
        val compact = text.filter { it.isLetterOrDigit() }
    }

    /**
     * A label folded ([fold]) and split into words once, with the app's everyday words ([AppWords])
     * folded too: what each keystroke's query is compared with.
     */
    private class Folded(label: String, everyday: List<String> = emptyList()) {
        val text = fold(label)
        val words = text.split(WORD_SPLIT).filter { it.isNotEmpty() }
        val compact = text.filter { it.isLetterOrDigit() }
        val aliases = everyday.map { fold(it) }
        val acronym = words.map { it.first() }.joinToString("")

        /** One slip from the start of the label, or of one of its words. */
        fun oneSlipFrom(query: String): Boolean =
            slipFromStart(query, text) || words.any { it != text && slipFromStart(query, it) }
    }

    /** An app list's labels, folded. The list is held weakly: an old one (and its icons) isn't kept alive for this. */
    private class FoldedApps(apps: List<LaunchableApp>) {
        val list = WeakReference(apps)
        val labels: List<Folded> = apps.map { Folded(it.label, AppWords.words(it.packageName)) }
    }

    @Volatile
    private var lastFolded: FoldedApps? = null

    /** [apps]' labels folded once per app list (a published list never changes), not on every keystroke. */
    private fun folded(apps: List<LaunchableApp>): List<Folded> {
        lastFolded?.let { if (it.list.get() === apps && it.labels.size == apps.size) return it.labels }
        return FoldedApps(apps).also { lastFolded = it }.labels
    }

    /** Folds [apps]' labels now, off the main thread, so search's first keystroke doesn't have to. */
    fun prepareSearch(apps: List<LaunchableApp>) {
        folded(apps)
    }

    /** A query as it's compared, and as [SearchPicks] keeps it. */
    internal fun foldQuery(query: String): String = fold(query.trim())

    /** Lowercase without accents, so "pokemon" finds "Pokémon GO"; NFC keeps Hangul syllables whole. */
    private fun fold(s: String): String =
        Normalizer.normalize(
            Normalizer.normalize(s, Normalizer.Form.NFD).replace(MARKS, ""),
            Normalizer.Form.NFC,
        ).lowercase()

    /**
     * [item]'s opens summed up once for a sort, not on every comparison: its [score], and its
     * latest open inside the 30-day window ([last]; an older one doesn't lift an app out of the A–Z tail).
     */
    private class Used<T>(val item: T, val label: String, val score: Int, val last: Long)

    private fun <T> used(item: T, label: String, timestamps: List<Long>, now: Long, today: Long): Used<T> {
        val d30 = now - USAGE_WINDOW_MS
        var last = 0L
        for (t in timestamps) if (t >= d30 && t > last) last = t
        return Used(item, label, score(timestamps, now, today), last)
    }

    /** Most-used first (habit score, then the latest open), then A–Z in the phone's language. */
    private fun <T> mostUsedFirst(items: List<Used<T>>): List<T> {
        val byLabel = labelOrder()
        return items.sortedWith(
            Comparator { a, b ->
                when {
                    a.score != b.score -> b.score.compareTo(a.score)
                    a.last != b.last -> b.last.compareTo(a.last)
                    else -> byLabel.compare(a.label, b.label)
                }
            },
        ).map { it.item }
    }

    /**
     * A–Z in the phone's language: "Ärzte" before "Bahn", not after "Zoom". A new collator for
     * each sort, since one isn't thread-safe and the language can change.
     */
    fun labelOrder(): Comparator<String> {
        val collator = Collator.getInstance().apply { strength = Collator.SECONDARY }
        return Comparator<String> { a, b -> collator.compare(a, b) }
    }

    fun suggest(
        apps: List<LaunchableApp>,
        rail: List<LaunchableApp>,
        launches: Map<String, List<Long>>,
        limit: Int = 16,
        now: Long = System.currentTimeMillis(),
    ): List<LaunchableApp> {
        val seen = LinkedHashSet<String>()
        val out = ArrayList<LaunchableApp>(limit)
        fun take(app: LaunchableApp) {
            if (out.size >= limit) return
            if (seen.add(app.key)) out += app
        }
        rail.forEach(::take)
        val today = startOfDay(now)
        mostUsedFirst(apps.map { used(it, it.label, launches[it.packageName].orEmpty(), now, today) })
            .forEach(::take)
        return out
    }

    fun search(
        query: String,
        apps: List<LaunchableApp>,
        launches: Map<String, List<Long>>,
        now: Long = System.currentTimeMillis(),
    ): List<LaunchableApp> = hits(query, apps, launches, now = now).map { it.app }

    /**
     * What [query] finds, best first: apps picked for it before, then by [MatchKind], most used
     * first within a kind. [picks] is [SearchPicks.data]. A pick counts when the same query is typed
     * again (even if nothing in the name matches it), and while that query is still being typed as
     * long as the app matches what's there so far.
     */
    fun hits(
        query: String,
        apps: List<LaunchableApp>,
        launches: Map<String, List<Long>>,
        picks: Map<String, String> = emptyMap(),
        now: Long = System.currentTimeMillis(),
    ): List<SearchHit> {
        class Ranked(val hit: SearchHit, val exact: Boolean, val usage: Int)
        val q = Query(foldQuery(query))
        if (q.text.isEmpty()) return emptyList()
        val labels = folded(apps)
        val today = startOfDay(now)
        val exactKey = picks[q.text]
        val startedKeys = HashSet<String>()
        for ((saved, key) in picks) if (saved.startsWith(q.text)) startedKeys += key
        val found = apps.indices.mapNotNull { i ->
            val app = apps[i]
            val kind = match(q, labels[i])
            // The key is built for each app, so only when there's a pick to compare it with.
            val key = if (startedKeys.isEmpty()) null else app.key
            val exact = key != null && key == exactKey
            if (kind == null && !exact) return@mapNotNull null
            Ranked(
                hit = SearchHit(app, kind ?: MatchKind.Typo, remembered = key != null && key in startedKeys),
                exact = exact,
                usage = score(launches[app.packageName].orEmpty(), now, today),
            )
        }
        return found.sortedWith(
            compareByDescending<Ranked> { it.exact }
                .thenByDescending { it.hit.remembered }
                .thenBy { it.hit.kind }
                .thenByDescending { it.usage }
                .thenBy(labelOrder()) { it.hit.app.label },
        ).map { it.hit }
    }

    fun rankForRail(
        apps: List<LaunchableApp>,
        launches: Map<String, List<Long>>,
        firstSeen: Map<String, Long>,
        defaults: List<LaunchableApp>,
        hidden: Set<String> = emptySet(),
        now: Long = System.currentTimeMillis(),
    ): List<LaunchableApp> {
        val eligible = apps.filter {
            !it.isHome &&
                it.packageName !in hidden &&
                isEligible(it.packageName, firstSeen, launches, now)
        }
        val today = startOfDay(now)
        val scored = eligible.map { it to score(launches[it.packageName].orEmpty(), now, today) }
        val anyUsage = scored.any { it.second > 0 }
        return if (anyUsage) {
            scored.sortedWith(
                compareByDescending<Pair<LaunchableApp, Int>> { it.second }
                    .thenBy(labelOrder()) { it.first.label },
            ).map { it.first }
        } else {
            // Defaults are picked from every app: a hidden one or another home screen stays off.
            val shown = defaults.filter { !it.isHome && it.packageName !in hidden }
            val defaultKeys = shown.map { it.key }.toSet()
            shown + eligible.filter { it.key !in defaultKeys }
                .sortedWith(compareBy(labelOrder()) { it.label })
        }
    }

    fun drawer(
        apps: List<LaunchableApp>,
        railPackages: Set<String>,
        launches: Map<String, List<Long>>,
        hidden: Set<String> = emptySet(),
        now: Long = System.currentTimeMillis(),
    ): List<LaunchableApp> {
        val visible = apps.filter { !it.isHome && it.packageName !in hidden }
        val order = orderDrawer(
            labeled = visible.map { it.packageName to it.label },
            rail = railPackages,
            launches = launches,
            now = now,
            hide = hidden,
        )
        val byPkg = visible.groupBy { it.packageName }
        return order.flatMap { pkg -> byPkg[pkg].orEmpty() }
    }

    fun orderDrawer(
        labeled: List<Pair<String, String>>,
        rail: Set<String>,
        launches: Map<String, List<Long>>,
        now: Long = System.currentTimeMillis(),
        hide: Set<String> = emptySet(),
    ): List<String> {
        val today = startOfDay(now)
        return mostUsedFirst(
            labeled
                .filter { it.first !in rail && it.first !in hide }
                .distinctBy { it.first }
                .map { (pkg, label) -> used(pkg, label, launches[pkg].orEmpty(), now, today) },
        )
    }

    /**
     * Opens per package. With usage access the system's opens are the record: read at [readAt]
     * (wall clock), they already hold every launch from Opagent before then, so adding Opagent's own
     * stamps counts those twice. Opagent's stamps still fill in where the system has nothing:
     * packages it never logged, the days before its oldest event (Android keeps only a week or
     * so), and launches since [readAt] (the system is re-read at most once a minute).
     */
    fun combinedLaunches(
        local: Map<String, List<Long>>,
        extra: Map<String, List<Long>>,
        readAt: Long,
    ): Map<String, List<Long>> {
        if (extra.isEmpty()) return local
        val since = extra.values.minOf { it.minOrNull() ?: Long.MAX_VALUE }
        val keys = local.keys + extra.keys
        return keys.associateWith { pkg ->
            val a = local[pkg].orEmpty()
            val b = extra[pkg].orEmpty()
            if (b.isEmpty()) a else (a.filter { it < since || it > readAt } + b).sorted()
        }
    }

    const val RAIL_SLOTS = 4

    /** Pads or trims saved slots to exactly [RAIL_SLOTS]. */
    fun railSlots(saved: List<SlotPref>): List<SlotPref> =
        (saved + List(RAIL_SLOTS) { SlotPref() }).take(RAIL_SLOTS)

    /**
     * Pins that are still installed stay in their slot; every other slot takes the next
     * best-ranked app not already on the rail. [resolveKey] maps a slot to an installed
     * app's key, or null if it's gone.
     */
    fun fillRail(
        current: List<SlotPref>,
        ranked: List<SlotPref>,
        resolveKey: (SlotPref) -> String?,
    ): List<SlotPref> {
        val slots = railSlots(current)
        val used = HashSet<String>()
        val next = MutableList(RAIL_SLOTS) { SlotPref() }
        for (i in slots.indices) {
            val slot = slots[i]
            if (!slot.pinned || slot.packageName == null) continue
            val key = resolveKey(slot) ?: continue
            next[i] = slot
            used += key
        }
        var idx = 0
        for (i in next.indices) {
            if (next[i].pinned) continue
            while (idx < ranked.size && slotKey(ranked[idx]) in used) idx++
            val pick = ranked.getOrNull(idx) ?: continue
            next[i] = pick.copy(pinned = false)
            used += slotKey(pick)
            idx++
        }
        return next
    }

    private fun slotKey(slot: SlotPref) = "${slot.packageName}/${slot.activityName}"
}
