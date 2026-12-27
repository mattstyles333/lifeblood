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
 * The splash for the next start; none for the dark ones, which keep the manifest's. It is stored and can't follow the
 * clock, so it is Strand's black by day too, and Cast's for "Day and night" ([auto]). [Theme] itself is made at build time
 * from `blood/kit/themes.blood` (`ThemeList` in buildSrc), so there is one list of looks.
 */
fun Theme.splash(auto: Boolean): Int = when {
    auto || this == Theme.CAST -> R.style.Splash_Cast
    this == Theme.WORLD -> R.style.Splash_World
    this == Theme.STRAND -> R.style.Splash_Strand
    else -> Resources.ID_NULL
}

/** "Day and night": Cast by day and by night, whatever "Light and dark" says. Offered once both looks are ready. */
private const val AUTO = "auto"
/** What it wears by day: Cast all day (3.1.3), until Strand's day has been seen on a phone. */
private val AUTO_DAY = Theme.CAST
private val AUTO_READY = Theme.STRAND.ready && Theme.CAST.ready

/** [wire] as a choice that can be worn: itself, or Signal where its look (or "Day and night") isn't finished. */
private fun wearable(wire: String?): String =
    if (wire == AUTO && AUTO_READY) AUTO else (Theme.of(wire).takeIf { it.ready } ?: Theme.SIGNAL).wire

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
