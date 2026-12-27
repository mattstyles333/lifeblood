package com.folio.launcher.places

import android.content.Context
import android.location.Location
import androidx.core.content.edit
import com.folio.launcher.handover.Handover
import com.folio.launcher.hub.HubConfig
import com.folio.launcher.hub.HubConfig.Place
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.serialization.json.Json

internal fun Place.distance(fix: Location): Float? {
    val metres = FloatArray(1)
    Location.distanceBetween(lat ?: return null, lon ?: return null, fix.latitude, fix.longitude, metres)
    return metres[0]
}

internal class PlacesStore(context: Context) {
    private val prefs = context.getSharedPreferences("folio_places", Context.MODE_PRIVATE)
    val enabled = MutableStateFlow(prefs.getBoolean("enabled", true))
    val current = MutableStateFlow(prefs.getString("current", null))
    val places = MutableStateFlow<List<Place>>(emptyList())

    /** When a fix last settled where the phone is, and the saved places it was judged against. */
    data class Checked(val atMs: Long, val places: Int)

    val checked = MutableStateFlow(Checked(prefs.getLong("checked_at", 0L), prefs.getInt("checked_places", 0)))

    fun check(known: Boolean) {
        val next = if (known) Checked(System.currentTimeMillis(), signature()) else Checked(0L, 0)
        prefs.edit { putLong("checked_at", next.atMs).putInt("checked_places", next.places) }
        checked.value = next
    }

    /** Saved places that can be matched: with coordinates and a radius. */
    fun located(): List<Place> = places.value.filter { it.lat != null && it.lon != null && (it.radiusM ?: 0) > 0 }

    fun signature(): Int = located().map { listOf(it.id, it.lat, it.lon, it.radiusM) }.hashCode()

    fun enable(on: Boolean) {
        prefs.edit { putBoolean("enabled", on) }
        enabled.value = on
    }

    /** Wall time of the last change of [current], 0 before any. */
    fun changedAtMs(): Long = prefs.getLong("changed_at", 0L)

    fun move(id: String?): Boolean {
        val now = System.currentTimeMillis()
        val returning = id != null && prefs.getString("last_exit", null) == id &&
            now - prefs.getLong("exit_at", 0L) in 0L until 1_800_000L
        prefs.edit {
            current.value?.let { putString("last_exit", it).putLong("exit_at", now) }
            putString("current", id)
            putLong("changed_at", now)
        }
        current.value = id
        return returning
    }

    fun set(place: Place) {
        prefs.edit { putString(place.id, Json.encodeToString(place)) }
        places.value = places.value.map { if (it.id == place.id) place else it }
    }

    fun load(config: HubConfig?) {
        if (config == null) {
            Handover.ifWorking { prefs.edit { remove("home").remove("work").remove("gym") } }
            places.value = emptyList()
            return
        }
        places.value = listOf("home", "work", "gym").map { id ->
            val remote = config.places.find { it.id == id } ?: Place(id, id.replaceFirstChar { it.uppercase() })
            // Hold the local fix until the hub echoes it; subsequent edits there can win again.
            val local = prefs.getString(id, null)?.let { runCatching { Json.decodeFromString<Place>(it) }.getOrNull() }
            if (local == null || local.lat != remote.lat || local.lon != remote.lon) local ?: remote
            else {
                Handover.ifWorking { prefs.edit { remove(id) } }
                remote
            }
        }
    }
}
