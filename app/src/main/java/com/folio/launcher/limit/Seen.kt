package com.folio.launcher.limit

import android.accessibilityservice.AccessibilityService
import android.app.usage.UsageEvents
import android.app.usage.UsageEventsQuery
import android.app.usage.UsageStatsManager
import android.content.Context
import android.os.Build
import android.view.accessibility.AccessibilityWindowInfo

/* The two ways of knowing which app is in front. Only package names are read. */

/** Their windows lie over an app without its having been left: shade, volume, permission and share dialogs. */
private val OVER = setOf(
    "android", "com.android.systemui", "com.android.intentresolver",
    "com.android.permissioncontroller", "com.google.android.permissioncontroller",
)

/** [front] is null when no app window can be read; [unsure] when one couldn't, as happens while an app opens. */
internal data class Seen(val front: Boolean?, val unsure: Boolean)

/**
 * Whether one of [counted] is among the app windows on screen, so either half of a split screen counts. The keyboard and
 * system panels aren't app windows, and picture-in-picture is passed over: what is behind it decides. A null front (the
 * shade over everything) says nothing either way.
 */
internal fun inFront(service: AccessibilityService, counted: Set<String>): Seen = runCatching {
    val roots = service.windows
        .filter { it.type == AccessibilityWindowInfo.TYPE_APPLICATION && !it.isInPictureInPictureMode }
        // Only the package name is wanted, so no nodes are fetched ahead.
        .map { (if (Build.VERSION.SDK_INT >= 33) it.getRoot(0) else it.root)?.packageName?.toString() }
    val apps = roots.filterNotNull().filterNot { it in OVER }
    Seen(if (apps.isEmpty()) null else apps.any { it in counted }, null in roots)
}.getOrDefault(Seen(null, false))

/** An app resuming ([app] set), or the screen or lock changing. [at] is wall time. */
internal data class Change(val at: Long, val app: String? = null, val screen: Boolean? = null, val locked: Boolean? = null)

internal fun changes(context: Context, from: Long, to: Long): List<Change> = runCatching {
    val usage = context.getSystemService(UsageStatsManager::class.java)
    val events = if (Build.VERSION.SDK_INT >= 35) {
        usage.queryEvents(
            UsageEventsQuery.Builder(from, to).setEventTypes(
                UsageEvents.Event.ACTIVITY_RESUMED,
                UsageEvents.Event.SCREEN_INTERACTIVE, UsageEvents.Event.SCREEN_NON_INTERACTIVE,
                UsageEvents.Event.KEYGUARD_SHOWN, UsageEvents.Event.KEYGUARD_HIDDEN,
            ).build(),
        )
    } else {
        usage.queryEvents(from, to)
    } ?: return emptyList()
    val event = UsageEvents.Event()
    buildList {
        while (events.getNextEvent(event)) {
            val at = event.timeStamp
            when (event.eventType) {
                UsageEvents.Event.ACTIVITY_RESUMED ->
                    event.packageName?.takeIf { it !in OVER }?.let { add(Change(at, app = it)) }
                UsageEvents.Event.SCREEN_INTERACTIVE -> add(Change(at, screen = true))
                UsageEvents.Event.SCREEN_NON_INTERACTIVE -> add(Change(at, screen = false))
                UsageEvents.Event.KEYGUARD_SHOWN -> add(Change(at, locked = true))
                UsageEvents.Event.KEYGUARD_HIDDEN -> add(Change(at, locked = false))
            }
        }
    }
}.getOrDefault(emptyList())
