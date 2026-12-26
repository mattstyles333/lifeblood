package com.folio.launcher.next

import com.folio.launcher.health.HealthHistory
import com.folio.launcher.health.Workout
import com.folio.launcher.limit.Standing
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.util.Locale
import kotlinx.serialization.Serializable

/*
 * How the owner's day shows on the pet: `feel` for the scene and the plain lines of the pet's page. Only what is known:
 * no grant, no reading, or a reading from before today says nothing. Never logged, never sent anywhere.
 */

/** A night asleep shorter than this makes him sleepy, until [SLEEPY_UNTIL_HOUR]. */
private const val SHORT_NIGHT_MIN = 6 * 60
private const val SLEEPY_UNTIL_HOUR = 12

/** How long after a workout's end he stays trained. */
private const val TRAINED_FOR_MS = 2 * 60 * 60_000L

/** The usual day is the median of this many full days with steps, the latest, and is unknown with fewer than [USUAL_LEAST]. */
private const val USUAL_DAYS = 14
private const val USUAL_LEAST = 5
private const val USUAL_ROUND = 100
private const val LIVELY_UNTIL_HOUR = 22

/** Health is read again when Home comes to the front and the last read is older than this, or from before today. */
internal const val HEALTH_OLD_MS = 30 * 60_000L

/** `PetInput.feel`. */
internal const val FEEL_NONE = 0
internal const val FEEL_DIZZY = 1
internal const val FEEL_SLEEPY = 2
internal const val FEEL_LIVELY = 3
internal const val FEEL_TRAINED = 4

/** One line of the pet's page. [to] is what a tap on it opens: "health" or "limit". */
@Serializable
internal data class PetLine(val to: String, val words: String)

internal data class PetDay(val feel: Int = FEEL_NONE, val lines: List<PetLine> = emptyList())

/** [scroll] is the scroll limit's stretch, null when there is none or the limit is off. The first feel that fits wins. */
internal fun petDay(history: HealthHistory?, scroll: Standing?, nowMs: Long, zone: ZoneId): PetDay {
    val now = Instant.ofEpochMilli(nowMs).atZone(zone)
    val today = now.toLocalDate()
    val read = history?.takeIf { Instant.ofEpochMilli(it.readAt).atZone(zone).toLocalDate() == today }
    val day = read?.days?.firstOrNull { it.date == today.toString() }

    val steps = day?.steps?.takeIf { it > 0 }
    val usual = read?.let { usualSteps(it, today) }
    val slept = day?.sleep?.asleepMin?.takeIf { it > 0 }
    val workouts = read?.days.orEmpty().flatMap { it.exercise }
    val trained = minutes(workouts, today.atStartOfDay(zone).toInstant().toEpochMilli(), nowMs)

    val feel = when {
        scroll?.over == true -> FEEL_DIZZY
        workouts.any { nowMs - it.end in 0 until TRAINED_FOR_MS } -> FEEL_TRAINED
        slept != null && slept < SHORT_NIGHT_MIN && now.hour < SLEEPY_UNTIL_HOUR -> FEEL_SLEEPY
        steps != null && usual != null && steps >= usual && now.hour < LIVELY_UNTIL_HOUR -> FEEL_LIVELY
        else -> FEEL_NONE
    }
    val lines = listOfNotNull(
        steps?.let { PetLine("health", "${count(it)} steps" + (usual?.let { u -> ", usually ${count(u)}" } ?: "")) },
        slept?.let { PetLine("health", "Slept ${span(it)}") },
        trained.takeIf { it > 0 }?.let { PetLine("health", "Trained ${span(it)}") },
        scroll?.let { (it.spentMs / 60_000).toInt() }?.takeIf { it > 0 }?.let { PetLine("limit", "Scrolling ${span(it)}") },
    )
    return PetDay(feel, lines)
}

/** Rounded as it is shown, so that what he is judged by is what the page says. */
private fun usualSteps(history: HealthHistory, today: LocalDate): Long? {
    val past = history.days.filter { it.date < today.toString() && (it.steps ?: 0) > 0 }
        .sortedByDescending { it.date }.take(USUAL_DAYS).mapNotNull { it.steps }.sorted()
    if (past.size < USUAL_LEAST) return null
    val median = (past[(past.size - 1) / 2] + past[past.size / 2]) / 2
    return ((median + USUAL_ROUND / 2) / USUAL_ROUND * USUAL_ROUND).takeIf { it > 0 }
}

/** Minutes of [from] to [to] with a workout in them: two apps that both wrote one count it once. */
private fun minutes(workouts: List<Workout>, from: Long, to: Long): Int {
    var until = from
    var sum = 0L
    for (w in workouts.sortedBy { it.start }) {
        val start = maxOf(w.start, until)
        val end = minOf(w.end, to)
        if (end > start) {
            sum += end - start
            until = end
        }
    }
    return (sum / 60_000).toInt()
}

private fun count(n: Long) = String.format(Locale.UK, "%,d", n)

private fun span(min: Int): String = when {
    min < 60 -> "$min min"
    min % 60 == 0 -> "${min / 60} h"
    else -> "${min / 60} h ${min % 60}"
}
