package com.folio.launcher.next.pages

import com.folio.launcher.FolioApp
import com.folio.launcher.health.HealthReader
import com.folio.launcher.hub.HubConfig
import com.folio.launcher.routine.Phase
import com.folio.launcher.routine.RoutineDay
import com.folio.launcher.routine.RoutinePlanner
import com.folio.launcher.routine.routineTime
import java.time.Duration
import java.time.Instant
import java.time.LocalDate
import java.time.LocalTime
import java.time.OffsetDateTime
import java.time.format.DateTimeFormatter
import java.time.temporal.ChronoUnit
import java.util.Locale
import kotlin.math.abs
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.channelFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonPrimitive

@Serializable
internal data class TaskRow(val id: String, val time: String, val label: String, val done: Boolean, val next: Boolean)

@Serializable
internal data class Stage(val name: String, val minutes: Int, val label: String)

@Serializable
internal data class StatRow(val value: String, val label: String)

@Serializable
internal data class DaySlice(
    val why: String,
    /** What the command `tick` sends back, so a press never lands on another day. */
    val date: String,
    val heading: String,
    val title: String,
    val line: String,
    val meta: String,
    val stages: List<Stage>,
    val section: String,
    val tasks: List<TaskRow>,
    val more: Boolean,
    val note: String,
    val loading: Boolean,
    /** Show "Connect Health": command `health_connect`. */
    val connect: Boolean,
    val stats: List<StatRow>,
    val bed: String,
    /** Oldest first: "on", "late" or "none". */
    val nights: List<String>,
)

private const val TASKS = 40
private val clock = DateTimeFormatter.ofPattern("HH:mm", Locale.UK)
private val heading = DateTimeFormatter.ofPattern("EEEE d MMMM", Locale.UK)
private val nightHeading = DateTimeFormatter.ofPattern("EEEE 'night'", Locale.UK)

private data class Task(val item: HubConfig.Item, val at: Instant?, val time: String, val done: Boolean) {
    val tonight = item.at.routineTime()?.let { it >= LocalTime.NOON } == true
}

private fun gap(minutes: Long) = if (minutes < 60) "$minutes min" else duration(minutes.toInt())

/** The one way Day and Health write a length of time: "7h 07m". */
internal fun duration(minutes: Int) =
    if (minutes < 60) "${minutes}m" else "${minutes / 60}h ${(minutes % 60).toString().padStart(2, '0')}m"
private val JsonObject.minutes get() = getValue("minutes").jsonPrimitive.intOrNull ?: 0

/** `home/DayPage.kt` as values. [wake] and [ticks] come from this phone's routine store. */
private fun day(
    config: HubConfig?, routine: RoutineDay, now: Instant, wake: Instant?, ticks: Set<String>,
    health: HealthReader.Day?,
): DaySlice {
    val phase = routine.phase(now)
    val night = phase == Phase.Night
    val tonight = night || phase == Phase.Evening
    val date = routine.date
    val tasks = config?.let {
        RoutinePlanner.today(it, date, wake).map { (item, actual) ->
            val estimate = item.afterWakeMin?.let { minutes ->
                routine.wakeStart?.let { start -> routine.at(start).plusMinutes(minutes.toLong()).toInstant() }
            }
            val time = actual ?: estimate
            val text = time?.let { t -> clock.format(t.atZone(routine.zone)) }.orEmpty()
            Task(item, time, if (actual == null && estimate != null) "~$text" else text, item.id in ticks)
        }.sortedBy { it.at }
    }.orEmpty()
    val shown = if (tonight) tasks.filter { it.tonight } else tasks
    val next = shown.firstOrNull { !it.done && !night }
    val sleep = health?.nights?.get(date)
    val morning = phase == Phase.Morning && config != null

    var title = ""
    var line = ""
    var meta = ""
    var stages = emptyList<Stage>()
    when {
        config == null -> if (!trial) {
            title = "Routine comes from your hub"
            meta = "It arrives with the next sync."
        }
        morning -> if (sleep != null) {
            fun time(key: String) = clock.format(OffsetDateTime.parse(sleep.getValue(key).jsonPrimitive.content))
            title = duration(sleep.minutes)
            meta = "Bed ${time("start")} → up ${time("end")} · goal 7h"
            stages = listOf("Deep", "REM", "Light", "Awake").mapNotNull { name ->
                val n = sleep["${name.lowercase()}_min"]?.jsonPrimitive?.intOrNull ?: 0
                if (n > 0) Stage(name, n, "$name ${duration(n)}") else null
            }
        } else if (wake != null) {
            title = "Up ${clock.format(wake.atZone(routine.zone))}"
        } else {
            title = if (health == null) "Morning" else "No sleep recorded"
        }
        night && config.routine != null -> {
            val up = routine.wakeMiddle?.let { "Up around ${clock.format(it)}" }
            if ("bed" in ticks) {
                title = "Lights out"
                meta = up.orEmpty()
            } else {
                val late = gap(Duration.between(routine.bed.toInstant(), now).toMinutes())
                title = "Bed now"
                meta = listOfNotNull("$late past ${clock.format(routine.bed)}", up?.lowercase(Locale.UK))
                    .joinToString(" · ")
            }
        }
        next != null -> {
            title = next.time
            line = next.item.label
            meta = next.at?.let {
                val minutes = Duration.between(now, it.truncatedTo(ChronoUnit.MINUTES)).toMinutes()
                when {
                    abs(minutes) <= 1 -> "now"
                    minutes > 0 -> "in ${gap(minutes)}"
                    else -> "${gap(-minutes)} ago"
                }
            }.orEmpty()
        }
        tasks.isNotEmpty() && tasks.all { it.done } -> {
            title = "Done"
            meta = "Everything on today's list is ticked."
        }
        tonight && shown.isNotEmpty() -> {
            title = "Done"
            meta = "Everything on tonight's list is ticked."
        }
    }

    var note = ""
    if (config != null) {
        if (tasks.isEmpty()) {
            note = "No routine yet. Your agents set it on the hub."
        } else if (tonight) {
            val early = tasks.filterNot { it.tonight }
            note = "Morning: ${early.count { it.done }} of ${early.size} done"
        }
    }
    val connect = health != null && (health.connect || (morning && !health.sleepGranted))
    val stats = if (health == null || health.connect) emptyList() else buildList {
        if (!morning && sleep != null) add(StatRow(duration(sleep.minutes), "sleep"))
        health.steps?.let { add(StatRow(String.format(Locale.UK, "%,d", it), "steps")) }
        health.restingHr?.let { add(StatRow("$it", "resting bpm")) }
    }
    val nights = (6L downTo 0L).map { offset ->
        val start = health?.nights?.get(date.minusDays(offset))?.get("start")?.jsonPrimitive?.content
        if (start == null) "none"
        else if (Instant.parse(start) <= routine.bed.minusDays(offset + 1).toInstant()) "on" else "late"
    }
    val known = nights.count { it != "none" }
    val hits = nights.count { it == "on" }
    val count = if (known == 7) "$hits of the last 7 nights" else "$hits of $known nights so far"
    return DaySlice(
        why = if (trial) "Your routine comes with Lifeblood 3.0." else "",
        date = date.toString(),
        heading = (if (night) nightHeading else heading).format(date),
        title = title,
        line = line,
        meta = meta,
        stages = stages,
        section = if (shown.isEmpty()) "" else if (tonight) "Tonight" else "Today",
        tasks = shown.take(TASKS).map { TaskRow(it.item.id, it.time, it.item.label, it.done, it == next) },
        more = shown.size > TASKS,
        note = note,
        loading = health == null,
        connect = connect,
        stats = stats,
        bed = if (known == 0) "" else "In bed by ${clock.format(routine.bed)} · $count",
        nights = if (known == 0) emptyList() else nights,
    )
}

/** Changes by the minute, not the second, and reads Health Connect only while Day is the page on screen. */
internal fun daySlices(app: FolioApp): Flow<DaySlice> = channelFlow {
    val config: Flow<HubConfig?> = if (trial) flowOf(null) else app.hubConfig.state
    val revision = if (trial) flowOf(0) else app.routine.store.revision
    combine(Shown.active("day"), config, revision, HealthDesk.granted) { active, c, _, _ -> active to c }
        .collectLatest { (active, current) ->
            var readFor: LocalDate? = null
            while (true) {
                val now = Instant.now().truncatedTo(ChronoUnit.MINUTES)
                val routine = RoutineDay.current(now, current)
                val wake = if (trial) null else app.routine.store.wake(routine.date)
                val ticks = if (trial) emptySet() else app.routine.store.ticks(routine.date)
                var health = app.healthReader.cachedDay(routine.date)
                send(day(current, routine, now, wake, ticks, health))
                if (!active) return@collectLatest
                // Once a routine day: a new one reads again.
                if (readFor != routine.date) {
                    health = withContext(Dispatchers.IO) { app.healthReader.day(routine.date, routine.zone) }
                    readFor = routine.date
                    send(day(current, routine, now, wake, ticks, health))
                }
                delay(60_000 - System.currentTimeMillis() % 60_000)
            }
        }
}.distinctUntilChanged()
