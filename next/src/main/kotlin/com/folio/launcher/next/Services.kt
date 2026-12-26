package com.folio.launcher.next

import android.app.Activity
import android.content.Context
import android.content.res.Resources
import androidx.core.content.edit
import androidx.lifecycle.SavedStateHandle
import com.folio.launcher.FolioApp
import com.folio.launcher.HomeViewModel
import com.folio.launcher.R
import java.time.LocalTime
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
    STRAND("strand", 3, "Strand", 0xFFF3F1EC.toInt()),
    CAST("cast", 4, "Cast", 0xFF0B0A0A.toInt()),
    WORLD("world", 5, "Workshop", 0xFFE9E6E0.toInt()),
    VOYAGE("voyage", 6, "Voyage", 0xFF000000.toInt());

    /** The Workshop has a night of its own. */
    fun ground(night: Boolean): Int = if (this == WORLD && night) 0xFF1A1715.toInt() else ground

    /** A light ground: the status and navigation bars take dark icons. */
    fun light(night: Boolean): Boolean = this == STRAND || this == WORLD && !night

    /**
     * The splash for the next start; none for the dark three, which keep the manifest's. It is stored and can't follow
     * the clock, and a light one at night glares where a dark one by day does no harm: so it is dark wherever the next
     * start may be. That is all of "Day and night" ([auto]) and the Workshop. Strand's night paper is still light.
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

/**
 * The looks that are finished. A theme joins in the merge that finishes it, here and in `READY` in
 * `blood/kit/look.blood`: change both together.
 */
private val READY = setOf(Theme.STRAND, Theme.CAST, Theme.WORLD, Theme.VOYAGE, Theme.GLASS, Theme.SIGNAL, Theme.LAND)

/** "Day and night": Cast by day and by night, until Strand has a dark side. Offered once both looks are ready. */
private const val AUTO = "auto"
/** What it wears by day. Not Strand while its ground is white. */
private val AUTO_DAY = Theme.CAST
private val AUTO_READY = Theme.STRAND in READY && Theme.CAST in READY

/** [wire] as a choice that can be worn: itself, or Signal where its look (or "Day and night") isn't finished. */
private fun wearable(wire: String?): String =
    if (wire == AUTO && AUTO_READY) AUTO else (Theme.of(wire).takeIf { it in READY } ?: Theme.SIGNAL).wire

/** What is on: [theme] is [chosen] resolved for the moment; [night] is the Workshop's. */
internal data class Worn(val theme: Theme, val chosen: String, val night: Boolean) {
    val auto: Boolean get() = chosen == AUTO
}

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
        val theme = if (chosen != AUTO) Theme.of(chosen) else if (day()) AUTO_DAY else Theme.CAST
        // By the clock, as the interface does it (`night` in `kit/look.blood`): change both together.
        val night = theme == Theme.WORLD && LocalTime.now().hour !in WORLD_DAY
        return Worn(theme, chosen, night)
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

    private companion object {
        const val KEY = "theme"
        const val MOVED = "auto_moved"
        val WORLD_DAY = 7 until 19
    }
}
