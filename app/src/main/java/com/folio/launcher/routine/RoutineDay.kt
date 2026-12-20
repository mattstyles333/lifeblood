package com.folio.launcher.routine

import com.folio.launcher.hub.HubConfig
import java.time.*

internal enum class Phase { Night, Morning, Afternoon, Evening }

internal fun String?.routineTime() = this?.let { runCatching { LocalTime.parse(it) }.getOrNull() }

// A wrapped start would move the boundary into the previous evening.
internal fun LocalTime?.routineStart(): LocalTime =
    this?.takeIf { it >= LocalTime.of(1, 30) }?.minusMinutes(90) ?: LocalTime.of(4, 0)

/** Resolve each boundary in local time, never by adding 24 hours to yesterday's instant. */
internal class RoutineDay(val date: LocalDate, val zone: ZoneId, routine: HubConfig.Routine?) {
    val wakeStart = routine?.wakeWindow?.firstOrNull().routineTime()
    val wakeMiddle = wakeStart?.let { start ->
        routine?.wakeWindow?.lastOrNull().routineTime()?.let { end ->
            start.plusMinutes(Duration.between(start, end).toMinutes() / 2)
        }
    }
    private val boundary = wakeStart.routineStart()
    val end = date.plusDays(1).atTime(boundary).atZone(zone).toInstant()
    val bed = at(routine?.bedBy.routineTime() ?: LocalTime.of(22, 0))
    private val evening = routine?.items.orEmpty().asSequence()
        .filter { date.dayOfWeek.value in it.days }
        .mapNotNull { it.at.routineTime() }.filter { it >= LocalTime.NOON }.minOrNull()
        ?.let { at(it).minusHours(2) } ?: bed.minusHours(3)

    fun at(time: LocalTime): ZonedDateTime =
        (if (time < boundary) date.plusDays(1) else date).atTime(time).atZone(zone)

    fun phase(now: Instant) = when {
        now >= bed.toInstant() -> Phase.Night
        now < date.atTime(LocalTime.NOON).atZone(zone).toInstant() -> Phase.Morning
        now >= evening.toInstant() -> Phase.Evening
        else -> Phase.Afternoon
    }

    companion object {
        fun current(now: Instant, config: HubConfig?): RoutineDay {
            val zone = config?.zone ?: ZoneId.of("Europe/London")
            val today = now.atZone(zone).toLocalDate()
            val yesterday = RoutineDay(today.minusDays(1), zone, config?.routine)
            return if (now < yesterday.end) yesterday else RoutineDay(today, zone, config?.routine)
        }
    }
}
