package com.folio.launcher.next

import android.app.Activity
import android.content.Context
import android.content.res.Resources
import androidx.core.content.edit
import androidx.lifecycle.SavedStateHandle
import com.folio.launcher.FolioApp
import com.folio.launcher.HomeViewModel
import com.folio.launcher.R
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

/**
 * Opagent's own services, shared by the Blood home and [ClassicActivity]. One state owner for the process, so there is one
 * OpenCode poll and one answer to every press, whichever screen it came from. Main thread only.
 */
internal object Services {
    private var model: HomeViewModel? = null
    private val started = HashSet<Activity>()

    /** Never call this while [FolioApp.safeMode] is on: the services it needs were not built. */
    fun viewModel(context: Context): HomeViewModel =
        model ?: HomeViewModel(context.applicationContext as FolioApp, SavedStateHandle()).also { model = it }

    /**
     * Sessions waiting for the owner, as last read; 0 when nothing has read them, or not for [OLD_MS]. Never builds
     * the model.
     */
    fun waiting(): Int = model?.state?.value
        ?.takeIf { System.currentTimeMillis() - it.openCodeReadAtMs < OLD_MS }
        ?.sessionGroups?.waiting?.size ?: 0

    private const val OLD_MS = 30 * 60 * 1000L

    /** The next activity starts before the last one stops, so going between them never stops the poll. */
    fun started(activity: Activity) {
        if (started.add(activity) && started.size == 1) viewModel(activity).onStarted(true)
    }

    fun stopped(activity: Activity) {
        if (started.remove(activity) && started.isEmpty()) viewModel(activity).onStarted(false)
    }
}

/**
 * The looks. [scene] is the scene's own number for its kind, from `scene.h`; [title] the name the owner reads. [ground]
 * is what shows behind everything: splash, window and a home with no scene (`themes.xml` has the splash's own copies).
 */
enum class Theme(val wire: String, val scene: Int, val title: String, private val ground: Int) {
    LAND("land", 0, "Land", 0xFF050607.toInt()),
    SIGNAL("signal", 1, "Signal", 0xFF050607.toInt()),
    GLASS("glass", 2, "Glass", 0xFF050607.toInt()),
    STRAND("strand", 3, "Strand", 0xFF000000.toInt()),
    CAST("cast", 4, "Cast", 0xFF0B0A0A.toInt()),
    WORLD("world", 5, "Workshop", 0xFF1A1715.toInt()),
    VOYAGE("voyage", 6, "Voyage", 0xFF000000.toInt());

    /** Strand by daylight stands on a deep oxblood; every other ground is the same by day and by night. */
    fun ground(day: Boolean): Int = if (this == STRAND && day) STRAND_DAY else ground

    /**
     * The splash for the next start; none for the dark three, which keep the manifest's. It is stored and can't follow
     * the clock, so it is Strand's black by day too, and Cast's for "Day and night" ([auto]).
     */
    fun splash(auto: Boolean): Int = when {
        auto || this == CAST -> R.style.Splash_Cast
        this == WORLD -> R.style.Splash_World
        this == STRAND -> R.style.Splash_Strand
        else -> Resources.ID_NULL
    }

    companion object {
        fun of(wire: String?): Theme = entries.firstOrNull { it.wire == wire } ?: SIGNAL
    }
}

/** Strand's ground by daylight: `strand` in `blood/kit/look.blood`; change both together. */
private const val STRAND_DAY = 0xFF17070A.toInt()

/**
 * The looks that are finished. A theme joins in the merge that finishes it, here and in `READY` in
 * `blood/kit/look.blood`: change both together.
 */
private val READY = setOf(Theme.STRAND, Theme.CAST, Theme.WORLD, Theme.VOYAGE, Theme.GLASS, Theme.SIGNAL, Theme.LAND)

/** "Day and night": Cast by day and by night, whatever "Light and dark" says. Offered once both looks are ready. */
private const val AUTO = "auto"
/** What it wears by day: Cast all day (3.1.3), until Strand's day has been seen on a phone. */
private val AUTO_DAY = Theme.CAST
private val AUTO_READY = Theme.STRAND in READY && Theme.CAST in READY

/** [wire] as a choice that can be worn: itself, or Signal where its look (or "Day and night") isn't finished. */
private fun wearable(wire: String?): String =
    if (wire == AUTO && AUTO_READY) AUTO else (Theme.of(wire).takeIf { it in READY } ?: Theme.SIGNAL).wire

/** What is on: [theme] is [chosen] resolved for the moment; [day] is what "Light and dark" ([sky]) gives now. */
internal data class Worn(val theme: Theme, val chosen: String, val day: Boolean, val sky: String) {
    val auto: Boolean get() = chosen == AUTO
}

/** "Light and dark": with the sun, always dark, always light. */
private val SKIES = setOf("sun", "dark", "light")

/** The chosen look, in this app's own preference. [day] says whether the sun is up. Main thread only. */
internal class ThemeStore(context: Context, private val day: () -> Boolean) {
    private val prefs = context.getSharedPreferences("next_look", Context.MODE_PRIVATE)
    private var chosen = stored()
    private val _worn = MutableStateFlow(resolve())
    val worn: StateFlow<Worn> = _worn

    /** The first time "auto" is ready, the install moves to it, whatever was stored. A later choice stays. */
    private fun stored(): String {
        if (AUTO_READY && !prefs.getBoolean(MOVED, false)) {
            prefs.edit { putString(KEY, AUTO).putBoolean(MOVED, true) }
        }
        return wearable(prefs.getString(KEY, null))
    }

    private fun resolve(): Worn {
        val up = day()
        val theme = if (chosen != AUTO) Theme.of(chosen) else if (up) AUTO_DAY else Theme.CAST
        val sky = prefs.getString(SKY, null)?.takeIf { it in SKIES } ?: "sun"
        return Worn(theme, chosen, if (sky == "sun") up else sky == "light", sky)
    }

    /** The time has moved on: the sun may have. */
    fun look() {
        _worn.value = resolve()
    }

    /** A name nobody knows changes nothing; a look that isn't finished becomes one that is. */
    fun choose(wire: String) {
        if (wire != AUTO && Theme.entries.none { it.wire == wire }) return
        chosen = wearable(wire)
        prefs.edit { putString(KEY, chosen) }
        look()
    }

    /** "Light and dark". A word nobody knows changes nothing. */
    fun sky(to: String) {
        if (to !in SKIES) return
        prefs.edit { putString(SKY, to) }
        look()
    }

    private companion object {
        const val SKY = "sky"
        const val KEY = "theme"
        const val MOVED = "auto_moved"
    }
}
