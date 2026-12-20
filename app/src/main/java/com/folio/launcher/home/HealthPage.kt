package com.folio.launcher.home

import androidx.compose.foundation.layout.*
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.HealthConnectFeatures
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.currentStateAsState
import com.folio.launcher.FolioApp
import com.folio.launcher.health.*
import com.folio.launcher.routine.zone
import com.folio.launcher.ui.*
import java.time.*
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.math.roundToInt
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

private val optionalReads = setOf("distance", "total_calories_burned", "weight", "body_fat",
    "oxygen_saturation", "respiratory_rate", "vo2_max")

internal fun Int.healthDuration() = "${this / 60}h ${(this % 60).toString().padStart(2, '0')}"
private fun Long.time(zone: ZoneId, pattern: String = "HH:mm") =
    Instant.ofEpochMilli(this).atZone(zone).format(DateTimeFormatter.ofPattern(pattern, Locale.UK))

@Composable
internal fun HealthPage(visible: Boolean, onHealth: () -> Unit) {
    val app = LocalContext.current.applicationContext as FolioApp
    val repo = app.healthHistory
    val history by repo.history.collectAsState()
    val config by app.hubConfig.state.collectAsState()
    val zone = config?.zone ?: ZoneId.systemDefault()
    val resumed = LocalLifecycleOwner.current.lifecycle.currentStateAsState().value == Lifecycle.State.RESUMED
    var range by rememberSaveable { mutableIntStateOf(7) }
    var available by remember { mutableStateOf(true) }
    var historySupported by remember { mutableStateOf(false) }
    var finished by remember { mutableStateOf(false) }
    var failed by remember { mutableStateOf(false) }
    var request by remember { mutableIntStateOf(0) }
    var handled by remember { mutableIntStateOf(0) }
    var today by remember { mutableStateOf(LocalDate.now()) }
    LaunchedEffect(visible, resumed, request) {
        if (!visible || !resumed) return@LaunchedEffect
        today = LocalDate.now()
        available = withContext(Dispatchers.IO) { app.healthReader.available() }
        if (available) {
            historySupported = withContext(Dispatchers.IO) {
                runCatching {
                    HealthConnectClient.getOrCreate(app).features
                        .getFeatureStatus(HealthConnectFeatures.FEATURE_READ_HEALTH_DATA_HISTORY) ==
                        HealthConnectFeatures.FEATURE_STATUS_AVAILABLE
                }.getOrDefault(false)
            }
            val force = request != handled
            val start = System.currentTimeMillis()
            repo.refresh(force)
            handled = request
            // A failed read leaves the old timestamp; an ordinary cache hit is still fresh.
            failed = repo.history.value?.let {
                it.readAt < start && (force || start - it.readAt >= 900_000L)
            } == true
        }
        finished = true
    }
    LifePage {
        LifeHeader("Health · ${today.format(DateTimeFormatter.ofPattern("EEEE d MMMM", Locale.UK))}") {
            QuietButton("$range days", { range = if (range == 7) 30 else 7 })
        }
        val data = history
        when {
            !available -> LifeLead(title = "Health Connect isn't on this phone")
            data == null && !finished -> Meta("Reading Health Connect…", Modifier.lifeInset())
            data == null -> {
                LifeLead(title = "Connect Health", meta = "Sleep, steps, heart rate and workouts from Google Health")
                Spacer(Modifier.height(24.dp))
                Slab("Connect Health", onHealth)
            }
            else -> {
                val days = remember(data, range, today) {
                    val byDate = data.days.associateBy { it.date }
                    (range - 1 downTo 0).map {
                        val date = today.minusDays(it.toLong()).toString()
                        byDate[date] ?: HealthDayStats(date)
                    }
                }
                val workouts = remember(days) { days.flatMap { it.exercise }.distinct().sortedByDescending { it.start } }
                if (failed) Meta("Couldn't refresh · showing ${data.readAt.time(zone)}", Modifier.lifeInset())
                LastNight(days.last().sleep, zone)
                HealthGrid(days, workouts.size)
                SleepHistory(days, config?.routine?.bedBy, zone)
                if (workouts.isNotEmpty()) Workouts(workouts, zone)
                Body(data.days, days.last().spo2Pct)
                Spacer(Modifier.weight(1f))
                val sources = data.sources
                val names = if (sources.size < 2) sources.firstOrNull()
                    else sources.dropLast(1).joinToString() + " and " + sources.last()
                Meta((names?.let { "From $it · read " } ?: "Read ") + data.readAt.time(zone),
                    Modifier.lifeInset().padding(top = 24.dp))
                QuietButton("Refresh", { request++ }, enabled = request == handled, insetStart = true)
                if (!data.granted.containsAll(optionalReads) ||
                    (historySupported && "health_data_history" !in data.granted)) {
                    QuietButton("Connect more in Settings", onHealth, insetStart = true)
                }
            }
        }
    }
}

@Composable
private fun Meta(text: String, modifier: Modifier = Modifier) =
    Text(text, modifier, style = LifeMetaStyle, color = FrostMute)

@Composable
private fun LastNight(night: SleepNight?, zone: ZoneId) {
    if (night == null) {
        LifeLead(title = "No sleep recorded last night")
        return
    }
    val awake = night.awakeMin?.let { " · $it min awake" }.orEmpty()
    LifeLead(display = night.asleepMin.healthDuration(),
        meta = "${night.start.time(zone)} → ${night.end.time(zone)}$awake · goal 7h")
    val stages = listOfNotNull(night.deepMin?.takeIf { it > 0 }?.let { "Deep ${it.healthDuration()}" },
        night.remMin?.takeIf { it > 0 }?.let { "REM ${it.healthDuration()}" },
        night.lightMin?.takeIf { it > 0 }?.let { "Light ${it.healthDuration()}" })
    Column(Modifier.lifeInset().padding(top = 12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        StageBar(night)
        if (stages.isNotEmpty()) Meta(stages.joinToString(" · "))
    }
}

private data class Tile(val label: String, val values: List<Long?>, val unit: String = "",
    val bars: Boolean = false, val workouts: Int? = null)

@Composable
private fun HealthGrid(days: List<HealthDayStats>, workouts: Int) {
    val rows = remember(days) {
        listOf(
            Tile("Steps", days.map { it.steps }, bars = true),
            Tile("Resting heart rate", days.map { it.restingHr?.toLong() }, " bpm"),
            Tile("HRV", days.map { it.hrvMs?.toLong() }, " ms"),
            Tile("Exercise", days.map { it.exerciseMin?.toLong() }, bars = true, workouts = workouts),
        ).filter { tile -> tile.values.any { it != null } }.chunked(2)
    }
    rows.forEachIndexed { index, row ->
        Row(Modifier.fillMaxWidth().padding(top = if (index == 0) 24.dp else 12.dp),
            horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            for (tile in row) Box(Modifier.weight(1f)) {
                LifePlate {
                    Column(Modifier.padding(vertical = 8.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Meta(tile.label)
                        val known = tile.values.filterNotNull()
                        val value = if (tile.workouts != null) known.sum().toInt().healthDuration()
                            else tile.values.last()?.let { "%,d".format(Locale.UK, it) + tile.unit }
                        if (value != null) Text(value, style = LifeStatStyle, color = PrintInk)
                        Meta(when (tile.workouts) {
                            null -> "${days.size}-day avg " + "%,d".format(Locale.UK, known.average().roundToInt())
                            1 -> "1 workout"
                            else -> "${tile.workouts} workouts"
                        })
                        Trend(tile.label, tile.values, tile.bars)
                    }
                }
            }
            if (row.size == 1) Spacer(Modifier.weight(1f))
        }
    }
}

@Composable
private fun Workouts(items: List<Workout>, zone: ZoneId) {
    var expanded by rememberSaveable(items.size) { mutableStateOf(false) }
    Spacer(Modifier.height(24.dp))
    LifeLabel("Workouts")
    LifePlate {
        for (item in if (expanded) items else items.take(5)) {
            Row(Modifier.fillMaxWidth().heightIn(min = 48.dp), verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(item.title ?: item.type.replace('_', ' ').lowercase(Locale.UK).replaceFirstChar { it.uppercase() },
                    Modifier.weight(1f), style = LifeRowStyle, color = PrintInk, maxLines = 1, overflow = TextOverflow.Ellipsis)
                val duration = ((item.end - item.start) / 60_000).toInt().healthDuration()
                Text("${item.start.time(zone, "EEE")} · $duration", style = LifeTimeStyle, color = FrostMute)
            }
        }
        if (!expanded && items.size > 5) QuietButton("Show ${items.size - 5} more", { expanded = true })
    }
}

@Composable
private fun Body(days: List<HealthDayStats>, oxygen: Double?) {
    val weight = days.lastOrNull { it.weightKg != null }
    val vo2 = days.lastOrNull { it.vo2Max != null }?.vo2Max
    if (weight == null && oxygen == null && vo2 == null) return
    Spacer(Modifier.height(24.dp))
    LifeLabel("Body")
    Row(Modifier.fillMaxWidth().lifeInset(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        if (weight != null) Column(Modifier.weight(1f)) {
            Stat("%.1f kg".format(Locale.UK, weight.weightKg), "Weight")
            Meta(LocalDate.parse(weight.date).format(DateTimeFormatter.ofPattern("d MMM", Locale.UK)))
        }
        if (oxygen != null) Stat("${oxygen.roundToInt()}%", "Blood oxygen", Modifier.weight(1f))
        if (vo2 != null) Stat("${vo2.roundToInt()}", "VO2 max", Modifier.weight(1f))
    }
}
