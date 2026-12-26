package com.folio.launcher.routine

import com.folio.launcher.hub.HubConfig
import java.time.Instant
import java.time.temporal.ChronoUnit

/** Today's routine as Settings lists it: each item with its time, and whether it is done or will remind the owner. */
internal fun RoutineAlarms.todayRows(config: HubConfig): List<Pair<String, String>> {
    val now = Instant.now()
    val day = RoutineDay.current(now, config).date
    val wake = store.wake(day)
    val allowed = allowed()
    // As [RoutineAlarms.foreground] records one: nudges on, and the morning window not over or, on the same date,
    // a sleep end inside it still to be read from Health. Before the day boundary [day] is yesterday.
    val canWake = store.enabled && RoutinePlanner.morning(config, day)?.let {
        now <= it.endInclusive || (day == now.atZone(config.zone).toLocalDate() && sleepGranted())
    } == true
    fun clock(at: Instant) = at.atZone(config.zone).toLocalTime().truncatedTo(ChronoUnit.MINUTES)
    return RoutinePlanner.today(config, day, wake).map { (item, time) ->
        val detail = when {
            item.id in store.ticks(day) -> "Done ✓"
            time == null && wake == null && item.afterWakeMin != null ->
                if (canWake) "Waiting for morning wake" else "No nudge"
            item.id in store.posted(day) -> "Nudge sent"
            !store.enabled || !allowed || !item.notify -> "No nudge"
            time != null && Nudge(item, time, day).key in store.pending -> "Will nudge"
            time == null || time <= now -> "Missed"
            else -> "Will nudge"
        }
        val timing = if (item.afterWakeMin != null && wake != null && time != null)
            "Woke ${clock(wake)} → ${clock(time)} · " else ""
        "${item.at ?: "After waking"}  ${item.label}" to timing + detail
    }
}
