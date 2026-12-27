package com.folio.launcher.next

import android.content.Context
import androidx.core.content.edit
import com.folio.launcher.BuildConfig
import com.folio.launcher.data.HomeLink
import com.folio.launcher.data.HomeUiState
import com.folio.launcher.data.SessionState
import com.folio.launcher.hub.Sky
import com.folio.launcher.hub.Weather
import com.folio.launcher.places.PlaceState
import kotlin.math.roundToInt
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.serialization.Serializable

/**
 * The pets there are. [wire] is what is stored and said; a name nobody knows is [OFF]. [called] is what TalkBack reads
 * and [kind] is the number `blood/scene/pet.blood` knows it by.
 */
internal enum class Pet(val wire: String, val called: String, val kind: Int) {
    OFF("off", "", 0),
    BLOODY("bloody", "Bloody", 0);

    companion object {
        /** The pets there were: a stored or sent one of these is Bloody. */
        private val GONE = setOf("gimbal", "oxide")

        fun known(wire: String?): Pet? = if (wire in GONE) BLOODY else entries.firstOrNull { it.wire == wire }

        fun of(wire: String?): Pet = known(wire) ?: OFF
    }
}

/** The chosen pet. Until one is chosen it is Bloody, and none in the trial. A stored "off" stays off. Main thread only. */
internal class PetStore(context: Context) {
    private val prefs = context.getSharedPreferences("next_look", Context.MODE_PRIVATE)
    private val _pet = MutableStateFlow(Pet.of(prefs.getString(KEY, null) ?: UNCHOSEN.wire))
    val pet: StateFlow<Pet> = _pet

    /** A name nobody knows changes nothing. */
    fun choose(wire: String) {
        val next = Pet.known(wire) ?: return
        _pet.value = next
        prefs.edit { putString(KEY, next.wire) }
    }

    private companion object {
        const val KEY = "pet"
        val UNCHOSEN = if (BuildConfig.TRIAL) Pet.OFF else Pet.BLOODY
    }
}

/** What Home is told: whether there is a pet, what it is called, and what it may say of itself. "" is unknown. */
@Serializable
internal data class PetSlice(
    val on: Boolean,
    val state: String,
    val name: String,
    val around: String = "",
    val day: List<PetLine> = emptyList(),
    /** "connect" when Health Connect is here and gives him nothing, "ok" when it does, "" when unknown or absent. */
    val health: String = "",
    /** Enough agents are at work: he is in the suit, where Home or his page has room. */
    val suit: Boolean = false,
)

/** `PetInput` of `blood/scene/pet.blood`, field for field and with its numbers. */
internal data class PetInput(
    val state: Int,
    val weather: Int,
    val hat: Int,
    val calm: Int,
    val touches: Int,
    val busy: Float,
    val lookX: Float,
    val lookY: Float,
    val kind: Int,
    val feel: Int = 0,
)

/**
 * Where `PetPlace` puts him, as parts of the window's height: his feet, and how tall. [shown] is false with no room.
 * [roams]: he may move or be back before the pager rests, so the scene keeps what it draws him with.
 * [head]: how far above his feet what he holds may reach, so that it stays under the status bar; 0 is no limit.
 * [x]: where his feet stand across, as a part of the window's width; 0 is the middle.
 * [suit]: the suit's height in [tall]s while he is in it; 0 is the plain pet.
 */
internal data class PetPlace(val shown: Boolean = false, val feet: Float = 0f, val tall: Float = 0f, val roams: Boolean = false, val head: Float = 0f, val x: Float = 0f, val suit: Float = 0f, val toy: List<Float> = emptyList())

/** Agents at work at once, by the board the app reads; 0 where it has no live one. */
internal fun agentsAtWork(s: HomeUiState): Int =
    if (s.homeLink != HomeLink.Live || s.boardPreRead || s.openCodeReadAtMs == 0L) 0 else s.sessionGroups.running.size

/** How long he keeps the suit on after the agents thin out, so that a count going up and down doesn't dress him twice. */
internal const val SUIT_HOLD_MS = 90_000L

private const val IDLE = 0
private const val ASLEEP = 1
private const val WORKING = 2
private const val NEEDS_YOU = 3
private const val DONE = 4
private const val OFFLINE = 5

/** What he is doing. [word] is "" when nothing is known: the pose is the plain one and nothing is claimed. */
internal data class PetMood(val state: Int, val word: String, val busy: Float = 0f)

/**
 * From the board the app already reads while on screen, and the hour. In order: the server out of reach says offline;
 * a session that needs the owner; work; a finish not yet seen; then asleep at night, else idle. With no board, a
 * refused password a board from before this start's first read or none read yet, only the night is known.
 */
internal fun petMood(s: HomeUiState, hour: Float): PetMood {
    val night = hour >= 22f || hour < 7f
    val asleep = PetMood(ASLEEP, "asleep")
    if (s.homeLink is HomeLink.Offline || s.homeLink is HomeLink.NotAnswering) return PetMood(OFFLINE, "offline")
    if (s.homeLink != HomeLink.Live || s.boardPreRead || s.openCodeReadAtMs == 0L) return if (night) asleep else PetMood(IDLE, "")
    val board = s.sessionGroups
    val working = board.running.size
    return when {
        board.waiting.isNotEmpty() -> PetMood(NEEDS_YOU, "needs you")
        // One session is quiet work; five or more are as busy as it gets.
        working > 0 -> ((working - 1) / 4f).coerceAtMost(1f).let { PetMood(WORKING, if (it >= 0.5f) "busy" else "working", it) }
        night -> asleep
        board.finished.any { it.unread && it.state == SessionState.Done } -> PetMood(DONE, "done")
        else -> PetMood(IDLE, "idle")
    }
}

/**
 * The pet's facts, the latest of each, and the one way to the scene. Main thread only. Nothing here reads, waits or logs:
 * it is told what Opagent already knows.
 */
internal class PetFeed {
    private var pet = Pet.OFF
    private var mood = PetMood(IDLE, "")
    private var calm = false
    private var weather = 0
    private var feel = FEEL_NONE
    private var touches = 0
    private var lookX = 0f
    private var lookY = 0f
    private var place = PetPlace()

    /**
     * The seam for the scene (slice J2): set it to the hand-over to the scene's thread. It is called with the latest
     * values at once and after each change; a null input means no pet. Nothing calls a native until it is set.
     */
    var toScene: ((PetInput?, PetPlace) -> Unit)? = null
        set(value) {
            field = value
            offer()
        }

    fun input(): PetInput? = if (pet == Pet.OFF) {
        null
    } else {
        // The weather is [petWeather]'s, 0 when unknown. No hat.
        PetInput(mood.state, weather, 0, if (calm) 1 else 0, touches, mood.busy, lookX, lookY, pet.kind, feel)
    }

    fun update(
        chosen: Pet, now: PetMood, still: Boolean, around: String, dress: Int,
        day: PetDay, health: String, suit: Boolean,
    ): PetSlice {
        pet = chosen
        mood = now
        calm = still
        weather = dress
        feel = day.feel
        offer()
        return PetSlice(chosen != Pet.OFF, if (chosen != Pet.OFF) now.word else "", chosen.called, around, day.lines, health, suit && chosen != Pet.OFF)
    }

    /** A tap on his space, the finger's place from his middle: right and up, -1..1. */
    fun touch(x: Float, y: Float) {
        if (pet == Pet.OFF) return
        touches++
        lookX = x.coerceIn(-1f, 1f)
        lookY = y.coerceIn(-1f, 1f)
        offer()
    }

    /** Where Home has room for him. */
    fun place(now: PetPlace) {
        place = now
        offer()
    }

    private fun offer() {
        toScene?.invoke(input(), place)
    }
}

/**
 * The weather and the place as the pet's page says them, a line each. Only what is known: no weather older than the
 * store allows, no place the phone hasn't settled. Never logged.
 */
internal fun petAround(weather: Weather?, place: PlaceState): String {
    val at = (place as? PlaceState.At)?.name
    val sky = when (weather?.sky) {
        Sky.Clear -> "Clear"
        Sky.Cloudy -> "Cloudy"
        Sky.Fog -> "Foggy"
        Sky.Rain -> "Raining"
        Sky.Snow -> "Snowing"
        Sky.Storm -> "Stormy"
        Sky.Unknown, null -> null
    }
    // Weather for where the phone is, or for the saved place it is at, goes on one line with the place.
    val there = weather?.place?.takeUnless { it.equals("here", true) || it.equals(at, true) }
    val outside = sky?.let { "$it, ${weather!!.tempC.roundToInt()}°" }
    return listOfNotNull(
        outside?.let { words -> words + ((there ?: at)?.let { " at $it" } ?: "") },
        at?.takeIf { outside == null || there != null }?.let { "At $it" },
        "Out".takeIf { place == PlaceState.Out },
    ).joinToString("\n")
}

private const val DRY = 0
private const val RAIN = 1
private const val SUN = 2
private const val COLD = 3
private const val SNOW = 4
private const val CLOUD = 5
private const val FOG = 6
private const val COLD_C = 5.0

/**
 * What he dresses for, by the numbers of `blood/scene/pet.blood`. Only the weather where the phone is: the hub's `here`,
 * or that of the saved place the phone is at. Anything else, unknown or expired is nothing.
 */
internal fun petWeather(weather: Weather?, place: PlaceState, nowMs: Long): Int {
    if (weather == null) return DRY
    val at = (place as? PlaceState.At)?.name
    if (!weather.place.equals("here", true) && !weather.place.equals(at, true)) return DRY
    val rise = weather.sunriseMs
    val set = weather.sunsetMs
    return when {
        weather.sky == Sky.Snow -> SNOW
        weather.sky == Sky.Rain || weather.sky == Sky.Storm -> RAIN
        weather.sky == Sky.Unknown -> DRY
        weather.tempC <= COLD_C -> COLD
        weather.sky == Sky.Clear && rise != null && set != null && nowMs in rise until set -> SUN
        weather.sky == Sky.Cloudy -> CLOUD
        weather.sky == Sky.Fog -> FOG
        else -> DRY
    }
}
