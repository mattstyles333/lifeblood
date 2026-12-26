package com.folio.launcher.handover.take

import android.content.Context
import androidx.core.content.edit

/** What the screens have to remember across the restarts: never moved, never content. */
internal class TakeStore(context: Context) {
    private val prefs = context.applicationContext.getSharedPreferences("handover_take", Context.MODE_PRIVATE)

    /** "", "done", "access", "failed" or "returned". */
    val screen: String get() = prefs.getString("screen", null).orEmpty()
    val why: String get() = prefs.getString("why", null).orEmpty()

    /** The day Lifeblood took over, in words; "" when it never did. */
    val since: String get() = prefs.getString("since", null).orEmpty()

    /** An abandoned import's freeze that Opagent hasn't been told about yet; 0 for none. */
    val unfreeze: Long get() = prefs.getLong("unfreeze", 0L)

    fun show(screen: String, why: String = "") {
        prefs.edit(commit = true) { putString("screen", screen).putString("why", why) }
    }

    fun tookOver(day: String) {
        prefs.edit(commit = true) { putString("since", day) }
    }

    fun oweUnfreeze(epoch: Long) {
        prefs.edit(commit = true) { putLong("unfreeze", epoch) }
    }
}
