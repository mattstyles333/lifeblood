package com.folio.launcher.data

import android.content.Context
import android.content.Intent
import android.net.Uri

/** One place Search can send the typed words to. */
sealed interface SearchTarget {
    data object Web : SearchTarget

    data object Maps : SearchTarget

    /** [packageName] is "" only for OpenCode reached through its server, with no app installed. */
    data class Ai(val kind: AiKind, val packageName: String) : SearchTarget
}

object SearchTargets {
    /**
     * The web, Maps when installed, the AI app Settings resolves to, then OpenCode when its app is
     * installed or its server is connected ([openCodeConnected]). OpenCode is listed once, last.
     */
    fun available(
        apps: List<LaunchableApp>,
        preferred: String,
        openCodeConnected: Boolean = false,
    ): List<SearchTarget> {
        val packages = apps.mapTo(HashSet()) { it.packageName }
        val chosen = AiApps.resolve(preferred, AiApps.installedFrom(packages))
        val openCode = AiApps.matchedPackage(AiKind.OpenCode, packages)
        return buildList {
            add(SearchTarget.Web)
            if (MapsSearch.PACKAGE in packages) add(SearchTarget.Maps)
            if (chosen != null && chosen != AiKind.OpenCode) {
                AiApps.matchedPackage(chosen, packages)?.let { add(SearchTarget.Ai(chosen, it)) }
            }
            if (openCode != null || openCodeConnected) add(SearchTarget.Ai(AiKind.OpenCode, openCode.orEmpty()))
        }
    }
}

internal object MapsSearch {
    const val PACKAGE = "com.google.android.apps.maps"

    /** Google Maps searching for [query]. No location is read here: 0,0 leaves the place to Maps. */
    fun search(host: Context, query: String): Boolean {
        val intent = Intent(Intent.ACTION_VIEW, Uri.parse("geo:0,0?q=" + Uri.encode(query)))
            .setPackage(PACKAGE)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED)
        if (intent.resolveActivity(host.packageManager) == null) return false
        return runCatching { host.startActivity(intent); true }.getOrDefault(false)
    }
}
