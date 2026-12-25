package com.folio.launcher.next

import android.app.Activity
import android.content.Context
import androidx.core.content.edit
import androidx.lifecycle.SavedStateHandle
import com.folio.launcher.FolioApp
import com.folio.launcher.HomeViewModel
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

    /** The next activity starts before the last one stops, so going between them never stops the poll. */
    fun started(activity: Activity) {
        if (started.add(activity) && started.size == 1) viewModel(activity).onStarted(true)
    }

    fun stopped(activity: Activity) {
        if (started.remove(activity) && started.isEmpty()) viewModel(activity).onStarted(false)
    }
}

/** The three looks. [scene] is the scene's own number for its kind, from `scene.h`. */
enum class Theme(val wire: String, val scene: Int) {
    LAND("land", 0),
    SIGNAL("signal", 1),
    GLASS("glass", 2);

    companion object {
        fun of(wire: String?): Theme = entries.firstOrNull { it.wire == wire } ?: SIGNAL
    }
}

/** The chosen look, in this app's own preference. Main thread only. */
internal class ThemeStore(context: Context) {
    private val prefs = context.getSharedPreferences("next_look", Context.MODE_PRIVATE)
    private val _theme = MutableStateFlow(Theme.of(prefs.getString(KEY, null)))
    val theme: StateFlow<Theme> = _theme

    /** A name nobody knows changes nothing. */
    fun choose(wire: String) {
        val next = Theme.entries.firstOrNull { it.wire == wire } ?: return
        _theme.value = next
        prefs.edit { putString(KEY, next.wire) }
    }

    private companion object {
        const val KEY = "theme"
    }
}
