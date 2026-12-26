package com.folio.launcher.hub

import android.content.Context
import android.os.SystemClock
import androidx.core.content.edit
import java.time.Instant
import kotlin.time.Duration.Companion.milliseconds
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.transformLatest
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.doubleOrNull

internal enum class Sky { Clear, Cloudy, Fog, Rain, Snow, Storm, Unknown }

/** The hub's weather (contract v2.4). [place] is `here` or a saved place's name. Never logged. */
internal data class Weather(
    val fetchedAtMs: Long,
    val place: String,
    val sky: Sky,
    val tempC: Double,
    val windy: Boolean?,
    val rainFromMs: Long?,
    val rainUntilMs: Long?,
    val sunriseMs: Long?,
    val sunsetMs: Long?,
)

private const val MAX_AGE_MS = 2L * 60 * 60 * 1000
private const val RECHECK_MS = 60_000L

/**
 * The last weather a sync reply carried, in private prefs. Unknown (null) once two hours old. The
 * age is taken from the hub's own clock at receipt and then counted on the phone's.
 */
internal class WeatherStore(
    context: Context,
    private val nowMs: () -> Long = System::currentTimeMillis,
    private val sinceBootMs: () -> Long = SystemClock::elapsedRealtime,
) {
    private val prefs = context.getSharedPreferences("folio_weather", Context.MODE_PRIVATE)
    private data class Saved(val weather: Weather, val receivedAtMs: Long, val expiresAtMs: Long, val receivedBootMs: Long)
    private val saved = MutableStateFlow(read())

    fun now(): Weather? = saved.value?.takeIf { left(it) > 0 }?.weather

    /** Re-reads the wall clock while collected: a delay alone stands still while the phone sleeps. */
    @OptIn(ExperimentalCoroutinesApi::class)
    val state: Flow<Weather?> = saved.transformLatest { value ->
        while (value != null && left(value) > 0) {
            emit(value.weather)
            delay(left(value).coerceIn(1L, RECHECK_MS).milliseconds)
        }
        emit(null)
    }.distinctUntilChanged()

    private fun left(value: Saved): Long {
        val now = nowMs()
        if (now < value.receivedAtMs) return 0L
        // The time since boot can't be set back. After a restart it is smaller, and says nothing.
        val running = sinceBootMs() - value.receivedBootMs
        val life = value.expiresAtMs - value.receivedAtMs
        return minOf(value.expiresAtMs - now, if (running >= 0) life - running else life)
    }

    /** A whole sync reply: its `weather` replaces the stored one, and none at all means unknown. */
    fun replace(response: JsonObject) {
        val raw = response["weather"] as? JsonObject
        val weather = raw?.let(::parse)
        val age = weather?.let { (response.time("server_time") ?: nowMs()) - it.fetchedAtMs }
        if (raw == null || age == null || age >= MAX_AGE_MS) return clear()
        val received = nowMs()
        val expires = received + MAX_AGE_MS - age.coerceAtLeast(0L)
        val boot = sinceBootMs()
        prefs.edit {
            putString("json", raw.toString()).putLong("received_at", received).putLong("expires_at", expires)
                .putLong("received_boot", boot)
        }
        saved.value = Saved(weather, received, expires, boot)
    }

    fun clear() {
        prefs.edit { clear() }
        saved.value = null
    }

    private fun read(): Saved? = runCatching {
        val raw = Json.parseToJsonElement(prefs.getString("json", null) ?: return null) as JsonObject
        Saved(parse(raw) ?: return null, prefs.getLong("received_at", 0L), prefs.getLong("expires_at", 0L),
            prefs.getLong("received_boot", 0L))
    }.getOrNull()

    private fun parse(raw: JsonObject): Weather? {
        val rain = raw["rain"] as? JsonObject
        val sky = raw.text("condition") ?: return null
        return Weather(
            fetchedAtMs = raw.time("fetched_at") ?: return null,
            place = raw.text("place")?.takeIf { it.isNotBlank() } ?: return null,
            sky = Sky.entries.firstOrNull { it.name.lowercase() == sky } ?: Sky.Unknown,
            tempC = raw.primitive("temp_c")?.takeIf { !it.isString }?.doubleOrNull ?: return null,
            windy = raw.primitive("windy")?.takeIf { !it.isString }?.booleanOrNull,
            rainFromMs = rain?.time("from"),
            rainUntilMs = rain?.time("until"),
            sunriseMs = raw.time("sunrise"),
            sunsetMs = raw.time("sunset"),
        )
    }

    private fun JsonObject.primitive(key: String): JsonPrimitive? = this[key] as? JsonPrimitive
    private fun JsonObject.text(key: String): String? = primitive(key)?.takeIf { it.isString }?.content
    private fun JsonObject.time(key: String): Long? =
        text(key)?.let { runCatching { Instant.parse(it).toEpochMilli() }.getOrNull() }
}

internal class WeatherPart(private val store: WeatherStore) : HubSyncPart {
    override val name = "weather"
    override fun requestFields(fresh: Boolean) = emptyMap<String, JsonElement>()
    override suspend fun apply(response: JsonObject, fresh: Boolean) = store.replace(response)
}
