package com.folio.launcher.search

import com.folio.launcher.data.LaunchableApp
import com.folio.launcher.data.LocalAnswer
import com.folio.launcher.data.Ranking

/**
 * What the Apps page shows for [query], all worked out on the phone. [top] is what Enter opens;
 * with words typed and no [top], Enter searches Google and [rest] holds only loose matches.
 */
internal data class SearchFound(
    val query: String = "",
    val top: LaunchableApp? = null,
    val rest: List<LaunchableApp> = emptyList(),
    /** A sum, a unit or a time, answered offline. */
    val answer: String? = null,
    /** The app list this was found in: another list means looking again. */
    val source: List<LaunchableApp>? = null,
) {
    val google: Boolean get() = top == null && query.isNotEmpty()

    fun lists(app: LaunchableApp): Boolean = top?.key == app.key || rest.any { it.key == app.key }
}

/** [typed] is trimmed. [suggestions] is only asked for when nothing is typed. */
internal fun findInSearch(
    typed: String,
    apps: List<LaunchableApp>,
    launches: Map<String, List<Long>>,
    picks: Map<String, String>,
    suggestions: () -> List<LaunchableApp>,
): SearchFound {
    if (typed.isEmpty()) {
        val listed = suggestions()
        return SearchFound(typed, listed.firstOrNull(), listed.drop(1), source = apps)
    }
    val hits = Ranking.hits(typed, apps, launches, picks)
    val top = hits.firstOrNull()?.takeIf(Ranking::opensOnEnter)?.app
    return SearchFound(
        query = typed,
        top = top,
        rest = hits.map { it.app }.let { if (top == null) it else it.drop(1) },
        answer = LocalAnswer.evaluate(typed),
        source = apps,
    )
}
