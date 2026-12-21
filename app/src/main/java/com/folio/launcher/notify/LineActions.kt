package com.folio.launcher.notify

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import androidx.core.net.toUri

/** Carries out a home line or hub notification action. Never logs the action or its URL. */
internal class LineActions(
    private val context: Context,
    private val openPage: (String) -> Unit,
    private val openHome: () -> Unit,
    private val openApp: (String) -> Unit,
    private val openSession: (String) -> Unit,
    private val onCheck: () -> Unit,
) {
    fun perform(action: String?) {
        when {
            action.isNullOrEmpty() || action == "talk" -> openHome()
            action.startsWith("open_page:") -> openPage(action.removePrefix("open_page:"))
            action.startsWith("check:") -> onCheck()
            action.startsWith("open_url:") -> openLink(action)
            action.startsWith("open_session:") -> openSession(action.removePrefix("open_session:"))
            action.startsWith("open_app:") -> openApp(action.removePrefix("open_app:"))
        }
    }

    fun openLink(action: String) {
        val uri = action.removePrefix("open_url:").toUri()
        if (!uri.scheme.equals("https", ignoreCase = true)) return
        try {
            context.startActivity(Intent(Intent.ACTION_VIEW, uri).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        } catch (_: ActivityNotFoundException) {
        }
    }
}
