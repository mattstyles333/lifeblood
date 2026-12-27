package com.folio.launcher.next

import android.content.Context
import android.content.SharedPreferences
import android.provider.Settings
import androidx.core.content.edit
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

/** The owner's choices for the additions. Phone-local: no hub, no tool, not in the hand-over. */
internal data class Extras(
    /** "theme", "cast", "strand" or "world". */
    val bedsideLook: String = "theme",
    /** Tomorrow's first event. */
    val bedsideNext: Boolean = true,
    val bedsideAlarm: Boolean = true,
    val bedsideCharge: Boolean = true,
    val mech: Boolean = true,
    /** Agents working at once: 3, 4 or 6. */
    val mechAt: Int = 4,
    val away: Boolean = true,
    /** Minutes: 30, 60 or 180. */
    val awayAfter: Int = 60,
    /** "off", "soft" or "full". */
    val feel: String = "soft",
    val feelSound: Boolean = false,
    val seasons: Boolean = true,
    val specialDays: Boolean = true,
    val birthdays: Boolean = true,
    val lockScreen: Boolean = false,
    /** "ship" or "seat". */
    val voyageView: String = "ship",
    val weatherInScene: Boolean = true,
    val musicInScene: Boolean = true,
    /** "rest", "always" or "still". */
    val moving: String = "rest",
) {
    /** This with [key] set to [value]; itself for an unknown key or value. */
    fun with(key: String, value: String): Extras {
        fun on(change: (Boolean) -> Extras) = value.toBooleanStrictOrNull()?.let(change) ?: this
        fun of(vararg words: String, change: (String) -> Extras) = if (value in words) change(value) else this
        fun at(vararg numbers: Int, change: (Int) -> Extras) =
            value.toIntOrNull()?.takeIf { it in numbers }?.let(change) ?: this
        return when (key) {
            "bedsideLook" -> of("theme", "cast", "strand", "world") { copy(bedsideLook = it) }
            "bedsideNext" -> on { copy(bedsideNext = it) }
            "bedsideAlarm" -> on { copy(bedsideAlarm = it) }
            "bedsideCharge" -> on { copy(bedsideCharge = it) }
            "mech" -> on { copy(mech = it) }
            "mechAt" -> at(3, 4, 6) { copy(mechAt = it) }
            "away" -> on { copy(away = it) }
            "awayAfter" -> at(30, 60, 180) { copy(awayAfter = it) }
            "feel" -> of("off", "soft", "full") { copy(feel = it) }
            "feelSound" -> on { copy(feelSound = it) }
            "seasons" -> on { copy(seasons = it) }
            "specialDays" -> on { copy(specialDays = it) }
            "birthdays" -> on { copy(birthdays = it) }
            "lockScreen" -> on { copy(lockScreen = it) }
            "weatherInScene" -> on { copy(weatherInScene = it) }
            "musicInScene" -> on { copy(musicInScene = it) }
            "moving" -> of("rest", "always", "still") { copy(moving = it) }
            "voyageView" -> of("ship", "seat") { copy(voyageView = it) }
            else -> this
        }
    }

    companion object {
        /**
         * The finished features, of "bedside", "mech", "away", "feel", "seasons", "lock", "voyage" and "ambience": one acts, and its
         * section in Settings shows, only when its word is here. A slice adds its own word in the change that finishes it.
         */
        val READY: Set<String> = setOf("bedside", "feel", "away", "lock", "mech", "seasons", "ambience", "voyage")
    }
}

/** [Extras] as stored. Every instance shares one state. Main thread. */
internal class ExtrasStore(context: Context) {
    private val prefs = context.applicationContext.getSharedPreferences("extras", Context.MODE_PRIVATE)
    private val shared = current ?: MutableStateFlow(read(prefs)).also { current = it }
    val state: StateFlow<Extras> get() = shared

    /** An unknown key or value changes nothing. */
    fun set(key: String, value: String) {
        val now = shared.value
        val next = now.with(key, value)
        if (next == now) return
        shared.value = next
        prefs.edit { putString(key, value) }
    }

    companion object {
        @Volatile private var current: MutableStateFlow<Extras>? = null

        /** Why the lock screen's picture could not be set, in words for the owner; "" when nothing is wrong. */
        val lockWhy = MutableStateFlow("")

        private fun read(prefs: SharedPreferences) =
            prefs.all.entries.fold(Extras()) { so, (key, value) -> so.with(key, value as? String ?: "") }

        /** Whether Android's screen saver is on and is this app's. False when Android won't say. */
        fun screenSaver(context: Context): Boolean = runCatching {
            val resolver = context.contentResolver
            Settings.Secure.getInt(resolver, "screensaver_enabled", 0) == 1 &&
                Settings.Secure.getString(resolver, "screensaver_components")
                    ?.startsWith("${context.packageName}/") == true
        }.getOrDefault(false)
    }
}
