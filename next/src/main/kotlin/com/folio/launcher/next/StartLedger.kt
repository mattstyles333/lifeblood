package com.folio.launcher.next

import android.content.Context
import java.io.File

/** Where the GPU's built pipelines are kept between starts. */
fun pipelineCache(context: Context) = File(context.cacheDir, "scene.pipelines")

/**
 * Stops a home app that dies on screen from being restarted for ever. A start is open while the home is on screen;
 * finding one still open at the next start means the last one died. Two in a row, each within a minute, and the home
 * starts without its 3D scene, the likelier of the two to crash. If it dies once more the same way, the plain home
 * shows. Both last until the owner taps Try again there or installs another build. A start this same process left open is no death:
 * Android may create the next activity before it stops the last one.
 *
 * A death of this build also throws away the scene's pipeline cache: one that passes its checksum can still crash the driver.
 *
 * Opagent's own ledger (`safemode/StartLedger.kt`) covers what this can't: a death before any activity.
 */
class StartLedger(context: Context) {
    private val prefs = context.getSharedPreferences("start_ledger", Context.MODE_PRIVATE)
    private val cache = pipelineCache(context)
    private val build = context.packageManager.getPackageInfo(context.packageName, 0).lastUpdateTime

    enum class Start { FULL, NO_SCENE, PLAIN }

    /** What to try this time. Call once per activity start. */
    fun next(): Start {
        // Before a new build clears the marks, and before any scene opens.
        // Not after an update: installing kills a home on screen, and the cache still holds what the shaders built.
        if (prefs.getLong(OPENED, 0) != 0L && holder == null && prefs.getLong(BUILD, 0) == build) cache.delete()
        if (prefs.getLong(BUILD, 0) != build) prefs.edit().clear().putLong(BUILD, build).commit()
        val openedAt = prefs.getLong(OPENED, 0)
        if (openedAt != 0L && holder == null) {
            val quick = System.currentTimeMillis() - openedAt in 0..QUICK_MS
            var deaths = if (quick) prefs.getInt(DEATHS, 0) + 1 else 0
            val edit = prefs.edit().remove(OPENED)
            if (deaths >= MAX_DEATHS && !prefs.getBoolean(NO_SCENE, false)) {
                edit.putBoolean(NO_SCENE, true)
                deaths = MAX_DEATHS - 1
            }
            edit.putInt(DEATHS, deaths).commit()
        }
        return when {
            prefs.getInt(DEATHS, 0) >= MAX_DEATHS -> Start.PLAIN
            prefs.getBoolean(NO_SCENE, false) -> Start.NO_SCENE
            else -> Start.FULL
        }
    }

    /** On disk before returning: a native crash gives no second chance to write. */
    fun open() {
        holder = this
        prefs.edit().putLong(OPENED, System.currentTimeMillis()).commit()
    }

    /** The home left the screen alive. */
    fun close() {
        if (holder !== this) return
        holder = null
        prefs.edit().remove(OPENED).putInt(DEATHS, 0).commit()
    }

    fun forget() {
        holder = null
        cache.delete()
        prefs.edit().remove(OPENED).remove(DEATHS).remove(NO_SCENE).commit()
    }

    private companion object {
        /** Whose start is open in this process. Main thread only. */
        var holder: StartLedger? = null

        const val BUILD = "build"
        const val OPENED = "opened"
        const val DEATHS = "deaths"
        const val NO_SCENE = "no_scene"
        const val QUICK_MS = 60_000L
        const val MAX_DEATHS = 2
    }
}
