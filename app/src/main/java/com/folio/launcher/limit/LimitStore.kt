package com.folio.launcher.limit

import android.content.Context
import android.provider.Settings

/** The one store of the scroll limit. It stays on the phone; nothing of it is logged or sent. */
internal class LimitStore(context: Context) {
    private val app = context.applicationContext
    private val prefs = app.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    var on: Boolean
        get() = prefs.getBoolean("on", false)
        set(value) = prefs.edit().putBoolean("on", value).apply()

    var minutes: Int
        get() = prefs.getInt("minutes", DEFAULT_MINUTES).coerceIn(MINUTES)
        set(value) = prefs.edit().putInt("minutes", value.coerceIn(MINUTES)).apply()

    private fun set(key: String): Set<String> = prefs.getStringSet(key, null).orEmpty().toSet()

    /** The apps with a row: the three that start ticked and those the owner added. */
    fun listed(): Set<String> = DEFAULT_APPS + set("added")

    fun counted(): Set<String> = listed() - set("unticked")

    fun count(pkg: String, on: Boolean) {
        val added = set("added")
        val unticked = set("unticked")
        prefs.edit()
            .putStringSet("added", if (pkg in DEFAULT_APPS || !on) added - pkg else added + pkg)
            .putStringSet("unticked", if (on || pkg !in DEFAULT_APPS) unticked - pkg else unticked + pkg)
            .apply()
    }

    private val boot: Int
        get() = Settings.Global.getInt(app.contentResolver, Settings.Global.BOOT_COUNT, 0)

    /** Nothing from before a restart of the phone: its elapsed times mean nothing now. */
    fun stretch(): Stretch {
        if (prefs.getInt("boot", -1) != boot) return Stretch()
        fun time(key: String) = prefs.getLong(key, -1).takeIf { it >= 0 }
        return Stretch(
            spentMs = prefs.getLong("spent", 0),
            since = time("since"),
            awayAt = time("away"),
            nextMs = time("next"),
            level = prefs.getInt("level", 0),
        )
    }

    fun save(s: Stretch) {
        prefs.edit()
            .putInt("boot", boot)
            .putLong("spent", s.spentMs)
            .putLong("since", s.since ?: -1)
            .putLong("away", s.awayAt ?: -1)
            .putLong("next", s.nextMs ?: -1)
            .putInt("level", s.level)
            .apply()
    }

    /** How far the usage history has been read (wall clock), and whether it ended on a counted app. */
    var readTo: Long
        get() = prefs.getLong("read_to", 0)
        set(value) = prefs.edit().putLong("read_to", value).apply()

    var front: Boolean
        get() = prefs.getBoolean("front", false)
        set(value) = prefs.edit().putBoolean("front", value).apply()

    companion object {
        const val PREFS = "folio_scroll_limit"
        const val DEFAULT_MINUTES = 9
        val MINUTES = 1..60
        val DEFAULT_APPS = setOf("com.google.android.youtube", "com.twitter.android", "com.instagram.android")
    }
}
