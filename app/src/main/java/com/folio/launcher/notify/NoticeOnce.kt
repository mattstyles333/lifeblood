package com.folio.launcher.notify

import android.content.Context
import android.content.Intent
import java.util.UUID

/**
 * A tapped notice acts once. Android starts `MainActivity` again, after its process died, with the intent it was first
 * started with: from a restored state or recents ([admit]'s `relaunch`), or with neither when the process died on
 * screen, which the id each notice carries ([mark]) catches. Ids are random and say nothing about the notice.
 */
internal object NoticeOnce {
    private const val ID = "notice_id"
    private const val USED = "used"
    private const val KEPT = 16
    private const val PAGE_ACTION = "open_page:"

    fun mark(intent: Intent): Intent = intent.putExtra(ID, UUID.randomUUID().toString())

    /** Takes the page and the action out of an [intent] that must not act. */
    fun admit(context: Context, intent: Intent, relaunch: Boolean) {
        val id = intent.getStringExtra(ID)
        if (!relaunch && (id == null || id !in used(context))) return
        intent.removeExtra("hub_action")
        intent.removeExtra("open_page")
        if (intent.action?.startsWith(PAGE_ACTION) == true) intent.action = null
    }

    /** [intent]'s notice has acted, or the owner left before it could. */
    fun use(context: Context, intent: Intent) {
        val id = intent.getStringExtra(ID) ?: return
        val ids = used(context)
        if (id in ids) return
        prefs(context).edit().putString(USED, (ids + id).takeLast(KEPT).joinToString(",")).apply()
    }

    private fun used(context: Context): List<String> =
        prefs(context).getString(USED, null).orEmpty().split(',').filter { it.isNotEmpty() }

    private fun prefs(context: Context) = context.getSharedPreferences("folio_notices", Context.MODE_PRIVATE)
}
