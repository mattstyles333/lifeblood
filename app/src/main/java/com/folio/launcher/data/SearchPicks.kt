package com.folio.launcher.data

import android.content.Context
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json

private val Context.folioSearchPicks by preferencesDataStore(
    name = "folio_search_picks",
    corruptionHandler = startOver("search_picks.corrupt"),
)

/**
 * Which app was opened for what was typed, so the same search finds it first next time
 * ([Ranking.hits]). Kept on the phone only; neither a query nor a pick is ever logged.
 */
class SearchPicks(context: Context) {
    private val ds = context.applicationContext.folioSearchPicks

    /** Folded query → [LaunchableApp.key], oldest pick first. */
    val data: Flow<Map<String, String>> = ds.data.map { prefs -> decode(prefs[KEY]) }.distinctUntilChanged()

    /** [app] was opened with [query] typed. A blank query is ignored; the newest [MAX] are kept. */
    suspend fun record(query: String, app: LaunchableApp) {
        val typed = Ranking.foldQuery(query)
        if (typed.isEmpty()) return
        ds.edit { prefs ->
            val picks = LinkedHashMap(decode(prefs[KEY]))
            // Taken out first, so a repeated pick moves to the newest end.
            picks.remove(typed)
            picks[typed] = app.key
            val kept = picks.entries.drop((picks.size - MAX).coerceAtLeast(0)).associate { it.key to it.value }
            prefs[KEY] = Json.encodeToString(kept)
        }
    }

    /** For the hand-over: returns once earlier picks are saved. */
    suspend fun settle() {
        ds.edit {}
    }

    private fun decode(raw: String?): Map<String, String> =
        raw?.let { runCatching { Json.decodeFromString<Map<String, String>>(it) }.getOrNull() }.orEmpty()

    private companion object {
        const val MAX = 200
        val KEY = stringPreferencesKey("picks_json")
    }
}
