package com.folio.launcher.home

import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalWindowInfo
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.folio.launcher.FolioApp
import com.folio.launcher.health.HealthReader
import com.folio.launcher.hub.HubConfig
import com.folio.launcher.routine.*
import com.folio.launcher.ui.*
import java.time.*
import java.time.format.DateTimeFormatter
import java.time.temporal.ChronoUnit
import java.util.Locale
import kotlin.math.abs
import kotlinx.coroutines.*
import kotlinx.serialization.json.*

private val clock = DateTimeFormatter.ofPattern("HH:mm", Locale.UK)
private val heading = DateTimeFormatter.ofPattern("EEEE d MMMM", Locale.UK)
private val nightHeading = DateTimeFormatter.ofPattern("EEEE 'night'", Locale.UK)
private data class Task(val item: HubConfig.Item, val at: Instant?, val time: String, val done: Boolean) {
    val tonight = item.at.routineTime()?.let { it >= LocalTime.NOON } == true
}

private fun RoutineDay.tasks(config: HubConfig, wake: Instant?, ticks: Set<String>): List<Task> =
    RoutinePlanner.today(config, date, wake).map { (item, actual) ->
        val estimate = item.afterWakeMin?.let { minutes ->
            wakeStart?.let { at(it).plusMinutes(minutes.toLong()).toInstant() }
        }
        val time = actual ?: estimate
        val text = time?.let { clock.format(it.atZone(zone)) }.orEmpty()
        Task(item, time, if (actual == null && estimate != null) "~$text" else text, item.id in ticks)
    }.sortedBy { it.at }

@Composable
internal fun DayPage(visible: Boolean, onHealth: () -> Unit, onHealthPage: (() -> Unit)?) {
    val app = LocalContext.current.applicationContext as FolioApp
    val config by app.hubConfig.state.collectAsState()
    val active = visible && LocalWindowInfo.current.isWindowFocused
    val now by produceState(Instant.now(), active) {
        while (active) {
            value = Instant.now().truncatedTo(ChronoUnit.MINUTES)
            delay(60_000 - System.currentTimeMillis() % 60_000)
        }
    }
    val day = remember(now, config) { RoutineDay.current(now, config) }
    val phase = day.phase(now)
    val night = phase == Phase.Night
    val tonight = night || phase == Phase.Evening
    val date = day.date
    val store = app.routine.store
    val revision by store.revision.collectAsState()
    val wake = remember(date, revision) { store.wake(date) }
    val ticks = remember(date, revision) { store.ticks(date) }
    val tasks = config?.let { day.tasks(it, wake, ticks) }.orEmpty()
    val shown = if (tonight) tasks.filter { it.tonight } else tasks
    val next = shown.firstOrNull { !it.done && !night }
    var health by remember(date, day.zone) { mutableStateOf(app.healthReader.cachedDay(date)) }
    var timedOut by remember(date, day.zone) { mutableStateOf(false) }
    LaunchedEffect(active, date, day.zone, health == null) {
        if (active && health == null) {
            delay(1_500)
            timedOut = true
        }
    }
    LaunchedEffect(active, date, day.zone) {
        if (!active) return@LaunchedEffect
        if (health == null) health = app.healthReader.cachedDay(date)
        val data = withContext(Dispatchers.IO) { app.healthReader.day(date, day.zone) }
        if (health != data) health = data
    }
    val sleep = health?.nights?.get(date)
    val morning = phase == Phase.Morning && config != null
    LifePage {
        LifeHeader((if (night) nightHeading else heading).format(date))
        if (health == null && !timedOut) return@LifePage
        Spacer(Modifier.height(24.dp))
        when {
            config == null -> LifeLead(title = "Routine comes from your hub", meta = "It arrives with the next sync.")
            morning -> {
                if (sleep != null) SleepLead(sleep)
                else if (wake != null) LifeLead("Up ${clock.format(wake.atZone(day.zone))}")
                else LifeLead(title = if (health == null) "Morning" else "No sleep recorded")
                if (health?.sleepGranted == false) QuietButton("Connect Health", onHealth, active)
            }
            night && config?.routine != null -> NightLead(day, now, "bed" in ticks)
            next != null -> LifeLead(next.time, next.item.label, next.at?.let { relative(now, it) })
            tasks.isNotEmpty() && tasks.all { it.done } ->
                LifeLead("Done", meta = "Everything on today's list is ticked.")
            tonight && shown.isNotEmpty() -> LifeLead("Done", meta = "Everything on tonight's list is ticked.")
        }
        if (config != null) {
            Spacer(Modifier.height(24.dp))
            if (tasks.isEmpty()) DayMeta("No routine yet. Your agents set it on the hub.")
            if (shown.isNotEmpty()) {
                LifeLabel(if (tonight) "Tonight" else "Today")
                LifePlate {
                    for (task in shown) key(date, task.item.id) {
                        CheckRow(task.time, task.item.label, task.done, task == next, active) {
                            app.routine.tick(task.item.id, it, expected = date)
                        }
                    }
                }
            }
            if (tonight && tasks.isNotEmpty()) {
                val early = tasks.filterNot { it.tonight }
                Spacer(Modifier.height(4.dp))
                DayMeta("Morning: ${early.count { it.done }} of ${early.size} done")
            }
        }
        Spacer(Modifier.weight(1f))
        val data = health
        if (data == null) {
            Spacer(Modifier.height(24.dp))
            Box(Modifier.heightIn(min = 48.dp), contentAlignment = Alignment.CenterStart) {
                DayMeta("Loading health…")
            }
        } else {
            val connect = data.connect
            val stats = buildList {
                if (!morning && sleep != null) add(duration(sleep.minutes) to "sleep")
                data.steps?.let { add(String.format(Locale.UK, "%,d", it) to "steps") }
                data.restingHr?.let { add("$it" to "resting bpm") }
            }
            if (connect || stats.isNotEmpty()) Spacer(Modifier.height(24.dp))
            if (connect) QuietButton("Connect Health for sleep, steps and heart rate", onHealth, active)
            else if (stats.isNotEmpty()) {
                val row = Modifier.fillMaxWidth().lifeInset()
                Row(
                    if (onHealthPage == null) row else row.heightIn(min = 48.dp).clickable(
                        enabled = active, role = Role.Button, onClickLabel = "Open Health", onClick = onHealthPage,
                    ),
                ) {
                    for ((value, label) in stats) Stat(value, label, Modifier.weight(1f))
                }
            }
            Bedtimes(data, day)
        }
    }
}

@Composable
private fun DayMeta(text: String) {
    Text(text, Modifier.lifeInset(), style = LifeMetaStyle, color = FrostMute)
}

private fun gap(minutes: Long) = if (minutes < 60) "$minutes min" else "${minutes / 60} h ${minutes % 60} m"

private fun relative(now: Instant, at: Instant): String {
    val minutes = Duration.between(now, at.truncatedTo(ChronoUnit.MINUTES)).toMinutes()
    return when {
        abs(minutes) <= 1 -> "now"
        minutes > 0 -> "in ${gap(minutes)}"
        else -> "${gap(-minutes)} ago"
    }
}

@Composable
private fun NightLead(day: RoutineDay, now: Instant, done: Boolean) {
    val up = day.wakeMiddle?.let { "Up around ${clock.format(it)}" }
    if (done) LifeLead("Lights out", meta = up)
    else {
        val late = gap(Duration.between(day.bed.toInstant(), now).toMinutes())
        val past = "$late past ${clock.format(day.bed)}"
        LifeLead("Bed now", meta = listOfNotNull(past, up?.lowercase(Locale.UK)).joinToString(" · "))
    }
}

private val JsonObject.minutes get() = getValue("minutes").jsonPrimitive.int
private fun duration(minutes: Int) = "${minutes / 60}h ${(minutes % 60).toString().padStart(2, '0')}"

@Composable
private fun SleepLead(sleep: JsonObject) {
    fun time(key: String) = clock.format(OffsetDateTime.parse(sleep.getValue(key).jsonPrimitive.content))
    LifeLead(duration(sleep.minutes), meta = "Bed ${time("start")} → up ${time("end")} · goal 7h")
    val stages = listOf("Deep", "REM", "Light", "Awake").mapIndexedNotNull { index, name ->
        val minutes = sleep["${name.lowercase()}_min"]?.jsonPrimitive?.intOrNull ?: 0
        if (minutes > 0) Triple(name, minutes, 1f - index * .25f) else null
    }
    if (stages.isEmpty()) return
    Spacer(Modifier.height(4.dp))
    Row(Modifier.fillMaxWidth().lifeInset().height(6.dp).clip(CircleShape)) {
        for ((_, minutes, alpha) in stages) {
            Box(Modifier.weight(minutes.toFloat()).fillMaxHeight().background(PrintInk.copy(alpha = alpha)))
        }
    }
    Spacer(Modifier.height(4.dp))
    DayMeta(stages.joinToString(" · ") { (name, n) -> "$name ${if (n < 60) "${n}m" else duration(n)}" })
}

@Composable
private fun Bedtimes(data: HealthReader.Day, day: RoutineDay) {
    val nights = (6L downTo 0L).map { offset ->
        val date = day.date.minusDays(offset)
        val start = data.nights[date]?.get("start")?.jsonPrimitive?.content ?: return@map null
        Instant.parse(start) <= day.bed.minusDays(offset + 1).toInstant()
    }
    val known = nights.count { it != null }
    if (known == 0) return
    val hits = nights.count { it == true }
    val count = if (known == 7) "$hits of the last 7 nights" else "$hits of $known nights so far"
    Spacer(Modifier.height(24.dp))
    DayMeta("In bed by ${clock.format(day.bed)} · $count")
    Spacer(Modifier.height(8.dp))
    Row(Modifier.lifeInset().semantics {
        contentDescription = nights.joinToString(", ", prefix = "Oldest first: ") {
            when (it) { true -> "on time"; false -> "late"; null -> "no data" }
        }
    }, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        for (hit in nights) Box(Modifier.size(10.dp), contentAlignment = Alignment.Center) {
            Box(when (hit) {
                true -> Modifier.fillMaxSize().background(PrintInk, CircleShape)
                false -> Modifier.fillMaxSize().border(1.5.dp, FrostMute, CircleShape)
                null -> Modifier.size(5.dp).background(FrostMute, CircleShape)
            })
        }
    }
}
