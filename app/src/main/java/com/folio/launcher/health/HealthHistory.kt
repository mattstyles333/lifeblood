package com.folio.launcher.health

import kotlinx.serialization.Serializable

@Serializable data class HealthHistory(val readAt: Long, val days: List<HealthDayStats>, val sources: List<String>, val granted: Set<String>)
@Serializable data class HealthDayStats(
    val date: String,                 // ISO local date
    val steps: Long? = null, val distanceM: Double? = null, val activeKcal: Int? = null, val totalKcal: Int? = null,
    val exerciseMin: Int? = null, val restingHr: Int? = null, val hrvMs: Int? = null,
    val sleep: SleepNight? = null, val spo2Pct: Double? = null, val respRate: Double? = null,
    val weightKg: Double? = null, val bodyFatPct: Double? = null, val vo2Max: Double? = null,
    val exercise: List<Workout> = emptyList())
@Serializable data class SleepNight(val start: Long, val end: Long, val inBedMin: Int, val asleepMin: Int, val deepMin: Int? = null, val remMin: Int? = null, val lightMin: Int? = null, val awakeMin: Int? = null,
    /** The stages in the order they happened, for the phone's own drawing; time with no known stage is left out. */
    val phases: List<SleepPhase> = emptyList())
/** [at] is minutes from the start of the night; [stage] is deep, rem, light or awake. */
@Serializable data class SleepPhase(val at: Int, val minutes: Int, val stage: String)
@Serializable data class Workout(val title: String?, val type: String, val start: Long, val end: Long)

internal fun List<Workout>.minutesBetween(start: Long, end: Long): Int =
    (sumOf { (minOf(end, it.end) - maxOf(start, it.start)).coerceAtLeast(0) } / 60_000).toInt()
