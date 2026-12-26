package com.folio.launcher.handover.take

import android.content.Context
import com.folio.launcher.data.PrefsStore
import java.io.File
import kotlinx.coroutines.flow.first

/**
 * An empty Lifeblood has nothing of the owner's: none of the connections or keys, own pictures or pins, no
 * voice or typed note, none of the hub's files, and no gym, routine, place, notebook or hub-control choice.
 * What a first start makes by itself doesn't count: the day's print, app ranking and search picks,
 * first-seen times, default lists, `routine.asked` and `seen`, the place last seen, push, weather and telemetry.
 * Anything that can't be read counts as data. Blocking and suspending: off main.
 */
internal suspend fun lifebloodEmpty(context: Context): Boolean = runCatching {
    val app = context.applicationContext
    val prefs = PrefsStore(app).data.first()
    val ownPrefs = listOf(prefs.hubAddress, prefs.hubToken, prefs.openCodeUrl, prefs.openCodePassword, prefs.openRouterKey)
        .any { it.isNotBlank() } || prefs.rollFiles.isNotEmpty() || prefs.slots.any { it.pinned }
    fun stored(name: String) = app.getSharedPreferences(name, Context.MODE_PRIVATE)
    val hubFiles = listOf("hub_events.json", "hub_receipts.json", "hub_state.json", "hub_config.json", "hub_gym.json", "tidbits.json")
        .any { File(app.filesDir, it).length() > 2 }
    !ownPrefs && !hubFiles &&
        File(app.noBackupFilesDir, "notes").walkTopDown().none { it.isFile } &&
        !stored("gym").contains("lastId") &&
        // A first open writes "seen" by itself; the switch, a wake and ticks are his.
        stored("routine").all.keys.none { it == "enabled" || it.endsWith(":wake") || it.endsWith(":ticks") } &&
        stored("folio_places").all.keys.all { it == "current" } &&
        !stored("notebook").getBoolean("hub", false) &&
        listOf("enabled", "accessibility_enabled", "shizuku_enabled").none { stored("folio_hub_control").getBoolean(it, false) }
}.getOrDefault(false)
