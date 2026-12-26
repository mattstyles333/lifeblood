package com.folio.launcher.next.pages

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.SystemClock
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.HealthConnectFeatures
import androidx.health.connect.client.PermissionController
import com.folio.launcher.FolioApp
import com.folio.launcher.health.HealthDayStats
import com.folio.launcher.health.HealthHistory
import com.folio.launcher.health.HealthReader
import com.folio.launcher.health.SleepNight
import com.folio.launcher.health.SleepPhase
import com.folio.launcher.routine.zone
import java.time.Instant
import java.time.LocalDate
import java.time.LocalTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.math.roundToInt
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.channelFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable

@Serializable
internal data class NightRow(
    val title: String, val meta: String, val stages: List<Stage>,
    /** Bedtime and waking, and the minutes between them. */
    val from: String = "", val to: String = "", val span: Int = 0,
    /** Last night as it went. Stays on the phone. */
    val phases: List<SleepPhase> = emptyList(),
)

@Serializable
internal data class TileRow(
    val label: String, val value: String, val sub: String, val bars: Boolean,
    /** One per day, oldest first; -1 is a day with nothing. */
    val series: List<Long>,
)

@Serializable
internal data class SleepBar(
    val label: String,
    /** Minutes asleep, 0 when none; the four stages are in minutes. */
    val asleep: Int, val deep: Int, val rem: Int, val light: Int, val awake: Int,
    /** In bed on time: "yes", "no" or "". */
    val mark: String,
)

@Serializable
internal data class WorkoutRow(val title: String, val whenText: String)

@Serializable
internal data class HealthSlice(
    /** "unavailable", "reading", "connect" or "ready". */
    val state: String,
    val why: String = "",
    val heading: String = "",
    val range: Int = 7,
    val error: String = "",
    val refreshing: Boolean = false,
    val night: NightRow? = null,
    val tiles: List<TileRow> = emptyList(),
    val sleep: List<SleepBar> = emptyList(),
    val sleepSummary: String = "",
    val goal: Int = 420,
    val workouts: List<WorkoutRow> = emptyList(),
    val more: Boolean = false,
    val body: List<StatRow> = emptyList(),
    val source: String = "",
    /** Offer "Connect more": command `health_connect`. */
    val connectMore: Boolean = false,
    /** Background reading for the hub is all that is missing. */
    val backgroundOnly: Boolean = false,
    /** The ISO date of each day in the range, oldest first. */
    val dates: List<String> = emptyList(),
)

/** Health's choices and permissions. Reads its own grant, so it works in the trial. Nothing read is logged. */
internal object HealthDesk {
    const val REQUEST = 3
    private const val WORKOUTS = 40

    private val optional = listOf(
        "distance", "total_calories_burned", "weight", "body_fat", "oxygen_saturation", "respiratory_rate", "vo2_max",
    )

    private val range = MutableStateFlow(7)
    private val asked = MutableStateFlow(0)
    private var requestedAt = 0L
    /** What `connect` last asked for and has not had an answer to. Gone with the process. */
    private var wanted: Set<String>? = null

    /** Bumped when a permission dialog closes, so both Health and Day read again. */
    val granted = MutableStateFlow(0)

    fun range(days: Int) {
        if (days == 7 || days == 30) range.value = days
    }

    fun refresh() = asked.update { it + 1 }

    fun connect(activity: Activity) {
        // A second press before the dialog is up is answered at once and empty: it must not look like a refusal.
        if (this.wanted != null && SystemClock.elapsedRealtime() - requestedAt < 500) return
        val wanted = HealthReader.PERMISSIONS.toMutableSet()
        // Asked with the data, as Android wants, so that hub syncs in the background can send readings too.
        if (!offersBackground(activity)) wanted.remove(HealthReader.BACKGROUND_PERMISSION)
        optional.forEach { wanted.add("android.permission.health.READ_${it.uppercase(Locale.ROOT)}") }
        // Only where Health Connect has it: elsewhere it can never be granted and would always count as missing.
        if (offersHistory(activity)) wanted.add("android.permission.health.READ_HEALTH_DATA_HISTORY")
        this.wanted = wanted
        requestedAt = SystemClock.elapsedRealtime()
        request(activity, wanted, REQUEST)
    }

    /** Whether this app's manifest declares background reading and Health Connect has it here. */
    private fun offersBackground(context: Context): Boolean =
        HealthReader.BACKGROUND_PERMISSION in SettingsDesk.declared(context) &&
            offers(context, HealthConnectFeatures.FEATURE_READ_HEALTH_DATA_IN_BACKGROUND)

    private fun offersHistory(context: Context): Boolean =
        offers(context, HealthConnectFeatures.FEATURE_READ_HEALTH_DATA_HISTORY)

    private fun offers(context: Context, feature: Int): Boolean = runCatching {
        HealthConnectClient.getOrCreate(context).features.getFeatureStatus(feature) ==
            HealthConnectFeatures.FEATURE_STATUS_AVAILABLE
    }.getOrDefault(false)

    /** The platform's own dialog from Android 14, the Health Connect app's screen below it. */
    fun request(activity: Activity, wanted: Set<String>, code: Int) {
        runCatching {
            if (Build.VERSION.SDK_INT >= 34) {
                activity.requestPermissions(wanted.toTypedArray(), code)
            } else {
                @Suppress("DEPRECATION")
                activity.startActivityForResult(
                    PermissionController.createRequestPermissionResultContract().createIntent(activity, wanted), code,
                )
            }
        }
    }

    fun answered(activity: Activity) {
        granted.update { it + 1 }
        asked.update { it + 1 }
        val set = wanted ?: return
        wanted = null
        // Refused twice, Android answers without asking: then only Health Connect's own screen can grant.
        if (Build.VERSION.SDK_INT < 34 || SystemClock.elapsedRealtime() - requestedAt >= 500) return
        val declared = SettingsDesk.declared(activity)
        if (set.any { it in declared && activity.checkSelfPermission(it) != PackageManager.PERMISSION_GRANTED }) {
            try {
                activity.startActivity(Intent(HealthConnectClient.ACTION_HEALTH_CONNECT_SETTINGS))
            } catch (_: ActivityNotFoundException) {
            }
        }
    }

    fun slices(app: FolioApp): Flow<HealthSlice> = channelFlow {
        val repo = app.healthHistory
        val available = withContext(Dispatchers.IO) { app.healthReader.available() }
        if (!available) {
            send(HealthSlice("unavailable", "Health Connect isn't on this phone"))
            return@channelFlow
        }
        val historySupported = withContext(Dispatchers.IO) { offersHistory(app) }
        val background = withContext(Dispatchers.IO) { offersBackground(app) }
        val read = MutableStateFlow(Read())
        launch {
            var handled = asked.value
            combine(Shown.active("health"), asked) { active, n -> active to n }.collectLatest { (active, n) ->
                if (!active) return@collectLatest
                val force = n != handled
                val start = System.currentTimeMillis()
                read.update { it.copy(refreshing = true) }
                repo.refresh(force)
                handled = n
                // A failed read leaves the old time; an ordinary cache hit is still fresh.
                val failed = repo.history.value?.let {
                    it.readAt < start && (force || start - it.readAt >= 900_000L)
                } == true
                read.value = Read(finished = true, failed = failed)
            }
        }
        val config = if (trial) flowOf(null) else app.hubConfig.state
        // Background reading only matters to a connected hub.
        val hub = if (trial) flowOf(false) else app.hub.status.map { it.configured }
        combine(repo.history, config, range, read, hub) { history, c, days, now, connected ->
            slice(history, c?.zone ?: ZoneId.systemDefault(), c?.routine?.bedBy, days, now, historySupported, background && connected)
        }.collect { send(it) }
    }.distinctUntilChanged()

    private data class Read(val finished: Boolean = false, val failed: Boolean = false, val refreshing: Boolean = false)

    private fun time(at: Long, zone: ZoneId, pattern: String = "HH:mm") =
        Instant.ofEpochMilli(at).atZone(zone).format(DateTimeFormatter.ofPattern(pattern, Locale.UK))

    /** `home/HealthPage.kt` as values. */
    private fun slice(
        data: HealthHistory?, zone: ZoneId, bedBy: String?, range: Int, read: Read, historySupported: Boolean,
        background: Boolean,
    ): HealthSlice {
        val today = LocalDate.now()
        val heading = "Health · ${today.format(DateTimeFormatter.ofPattern("EEEE d MMMM", Locale.UK))}"
        if (data == null) {
            return if (!read.finished) HealthSlice("reading", heading = heading)
            else HealthSlice("connect", "Sleep, steps, heart rate and workouts from Google Health", heading)
        }
        val byDate = data.days.associateBy { it.date }
        val days = (range - 1 downTo 0).map {
            val date = today.minusDays(it.toLong()).toString()
            byDate[date] ?: HealthDayStats(date)
        }
        val workouts = days.flatMap { it.exercise }.distinct().sortedByDescending { it.start }
        val sources = data.sources
        val names = if (sources.size < 2) sources.firstOrNull()
        else sources.toList().dropLast(1).joinToString() + " and " + sources.last()
        val (bars, summary) = sleep(days, bedBy, zone)
        val dataMissing = !data.granted.containsAll(optional) ||
            (historySupported && "health_data_history" !in data.granted)
        val backgroundMissing = background && "health_data_in_background" !in data.granted
        return HealthSlice(
            state = "ready",
            dates = days.map { it.date },
            heading = heading,
            range = range,
            error = if (read.failed) "Couldn't refresh · showing ${time(data.readAt, zone)}" else "",
            refreshing = read.refreshing,
            night = night(days.last().sleep, zone),
            tiles = listOfNotNull(
                tile("Steps", days.map { it.steps }, bars = true),
                tile("Resting heart rate", days.map { it.restingHr?.toLong() }, " bpm"),
                tile("HRV", days.map { it.hrvMs?.toLong() }, " ms"),
                tile("Exercise", days.map { it.exerciseMin?.toLong() }, bars = true, workouts = workouts.size),
            ),
            sleep = bars,
            sleepSummary = summary,
            workouts = workouts.take(WORKOUTS).map {
                WorkoutRow(
                    it.title ?: it.type.replace('_', ' ').lowercase(Locale.UK).replaceFirstChar { c -> c.uppercase() },
                    "${time(it.start, zone, "EEE")} · ${duration(((it.end - it.start) / 60_000).toInt())}",
                )
            },
            more = workouts.size > WORKOUTS,
            body = body(data.days, days.last().spo2Pct),
            source = (names?.let { "From $it · read " } ?: "Read ") + time(data.readAt, zone),
            connectMore = dataMissing || backgroundMissing,
            backgroundOnly = backgroundMissing && !dataMissing,
        )
    }

    private fun night(night: SleepNight?, zone: ZoneId): NightRow {
        if (night == null) return NightRow("No sleep recorded last night", "", emptyList())
        val awake = night.awakeMin?.let { " · $it min awake" }.orEmpty()
        return NightRow(
            duration(night.asleepMin),
            "${time(night.start, zone)} → ${time(night.end, zone)}$awake · goal 7h",
            listOf("Deep" to night.deepMin, "REM" to night.remMin, "Light" to night.lightMin, "Awake" to night.awakeMin)
                .mapNotNull { (name, n) ->
                    if (n == null || n <= 0) null else Stage(name, n, if (name == "Awake") "" else "$name ${duration(n)}")
                },
            from = time(night.start, zone),
            to = time(night.end, zone),
            span = ((night.end - night.start) / 60_000).toInt(),
            phases = night.phases,
        )
    }

    private fun tile(
        label: String, values: List<Long?>, unit: String = "", bars: Boolean = false, workouts: Int? = null,
    ): TileRow? {
        val known = values.filterNotNull()
        if (known.isEmpty()) return null
        val value = if (workouts != null) duration(known.sum().toInt())
        else values.last()?.let { "%,d".format(Locale.UK, it) + unit }.orEmpty()
        val sub = when (workouts) {
            null -> "${values.size}-day avg " + "%,d".format(Locale.UK, known.average().roundToInt())
            1 -> "1 workout"
            else -> "$workouts workouts"
        }
        return TileRow(label, value, sub, bars, values.map { it ?: -1 })
    }

    private fun sleep(days: List<HealthDayStats>, bedBy: String?, zone: ZoneId): Pair<List<SleepBar>, String> {
        val minutes = days.mapNotNull { it.sleep?.asleepMin }
        if (minutes.isEmpty()) return emptyList<SleepBar>() to ""
        val bed = bedBy?.let { runCatching { LocalTime.parse(it) }.getOrNull() }
        val bars = days.mapIndexed { i, day ->
            val date = LocalDate.parse(day.date)
            val night = day.sleep
            val mark = if (bed == null || night == null) "" else {
                val evening = if (bed.hour < 12) date else date.minusDays(1)
                val limit = evening.atTime(bed).atZone(zone).plusMinutes(15).toInstant().toEpochMilli()
                if (night.start <= limit) "yes" else "no"
            }
            val label = when {
                days.size == 7 -> date.dayOfWeek.name.take(1)
                i % 7 == 3 -> date.dayOfMonth.toString()
                else -> ""
            }
            SleepBar(
                label, night?.asleepMin ?: 0, night?.deepMin ?: 0, night?.remMin ?: 0, night?.lightMin ?: 0,
                night?.awakeMin ?: 0, mark,
            )
        }
        val average = duration(minutes.average().roundToInt())
        val summary = "Avg $average asleep" + if (bed == null) "" else
            " · in bed by $bed on ${bars.count { it.mark == "yes" }} of ${bars.count { it.mark != "" }} nights"
        return bars to summary
    }

    private fun body(days: List<HealthDayStats>, oxygen: Double?): List<StatRow> = listOfNotNull(
        days.lastOrNull { it.weightKg != null }?.let {
            val date = LocalDate.parse(it.date).format(DateTimeFormatter.ofPattern("d MMM", Locale.UK))
            StatRow("%.1f kg".format(Locale.UK, it.weightKg), "Weight · $date")
        },
        oxygen?.let { StatRow("${it.roundToInt()}%", "Blood oxygen") },
        days.lastOrNull { it.vo2Max != null }?.vo2Max?.let { StatRow("${it.roundToInt()}", "VO2 max") },
    )
}
