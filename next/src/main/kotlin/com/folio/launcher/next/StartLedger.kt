package com.folio.launcher.next

import android.content.Context

/**
 * Stops a home app that dies on screen from being restarted for ever. A start is open while the home is on screen;
 * finding one still open at the next start means the last one died. Two in a row, each within a minute, and the plain
 * home shows until the owner taps Try again or installs another build. A start this same process left open is no death:
 * Android may create the next activity before it stops the last one.
 */
class StartLedger(context: Context) {
    private val prefs = context.getSharedPreferences("start_ledger", Context.MODE_PRIVATE)
    private val build = context.packageManager.getPackageInfo(context.packageName, 0).lastUpdateTime

    /** False when the home should not be tried. Call once per activity start. */
    fun mayStart(): Boolean {
        if (prefs.getLong(BUILD, 0) != build) prefs.edit().clear().putLong(BUILD, build).commit()
        val openedAt = prefs.getLong(OPENED, 0)
        if (openedAt != 0L && holder == null) {
            val quick = System.currentTimeMillis() - openedAt in 0..QUICK_MS
            prefs.edit().remove(OPENED).putInt(DEATHS, if (quick) prefs.getInt(DEATHS, 0) + 1 else 0).commit()
        }
        return prefs.getInt(DEATHS, 0) < MAX_DEATHS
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
        prefs.edit().remove(OPENED).remove(DEATHS).commit()
    }

    private companion object {
        /** Whose start is open in this process. Main thread only. */
        var holder: StartLedger? = null

        const val BUILD = "build"
        const val OPENED = "opened"
        const val DEATHS = "deaths"
        const val QUICK_MS = 60_000L
        const val MAX_DEATHS = 2
    }
}
