package com.folio.launcher.health

import android.content.Context
import android.os.SystemClock
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.aggregate.AggregateMetric
import androidx.health.connect.client.permission.HealthPermission
import androidx.health.connect.client.records.*
import androidx.health.connect.client.records.Record
import androidx.health.connect.client.request.AggregateGroupByPeriodRequest
import androidx.health.connect.client.request.ReadRecordsRequest
import androidx.health.connect.client.time.TimeRangeFilter
import java.time.*
import java.util.concurrent.ConcurrentHashMap
import kotlin.math.roundToInt
import kotlin.reflect.KClass
import kotlinx.coroutines.*

internal suspend fun <T : Record> HealthConnectClient.pages(type: KClass<T>, start: Instant, end: Instant): List<T> {
    val records = mutableListOf<T>()
    var token: String? = null
    repeat(10) {
        val page = readRecords(ReadRecordsRequest(
            recordType = type, timeRangeFilter = TimeRangeFilter.between(start, end), pageToken = token,
            ascendingOrder = false,
        ))
        records.addAll(page.records)
        token = page.pageToken ?: return records
    }
    return records
}

private fun Instant.inside(night: SleepSessionRecord?) =
    night != null && this >= night.startTime && this < night.endTime

internal fun List<HeartRateVariabilityRmssdRecord>.nightlyHrv(
    night: SleepSessionRecord?, start: Instant, end: Instant,
): Int? = filter { it.time.inside(night) }.ifEmpty { filter { it.time >= start && it.time < end } }
    .takeIf { it.isNotEmpty() }?.map { it.heartRateVariabilityMillis }?.average()?.roundToInt()

internal class HealthHistoryReader(private val context: Context) {
    private val health = HealthReader(context)

    suspend fun read(days: Int = 30, zone: ZoneId): HealthHistory = withContext(Dispatchers.IO) {
        val now = System.currentTimeMillis()
        val deadline = SystemClock.elapsedRealtime() + 10_000
        val today = Instant.ofEpochMilli(now).atZone(zone).toLocalDate()
        val dates = (days.coerceAtLeast(0) - 1 downTo 0).map { today.minusDays(it.toLong()) }
        // A failed permission lookup is not a confirmed revocation.
        val unavailable = HealthHistory(0, dates.map { HealthDayStats(it.toString()) }, emptyList(), emptySet())
        if (dates.isEmpty()) return@withContext unavailable
        val client = part(deadline) { HealthConnectClient.getOrCreate(context) } ?: return@withContext unavailable
        val grants = part(deadline) { client.permissionController.getGrantedPermissions() } ?: return@withContext unavailable
        val names = grants.filter { it.startsWith("android.permission.health.READ_") }
            .mapTo(mutableSetOf()) { it.substringAfter("READ_").lowercase() }
        val first = dates.first()
        val until = today.plusDays(1)
        val start = first.atStartOfDay(zone).toInstant()
        val end = until.atStartOfDay(zone).toInstant()
        val overnight = today.minusDays(days + 1L).atTime(18, 0).atZone(zone).toInstant()
        val origins = ConcurrentHashMap.newKeySet<String>()

        fun <T : Record> records(type: KClass<T>, from: Instant = start) = async {
            if (HealthPermission.getReadPermission(type) !in grants) return@async null
            part(deadline) {
                client.pages(type, from, end).also { rows ->
                    rows.forEach { origins.add(it.metadata.dataOrigin.packageName) }
                }
            }
        }
        fun <T : Any> daily(type: KClass<out Record>, metric: AggregateMetric<T>) = async {
            if (HealthPermission.getReadPermission(type) !in grants) return@async emptyMap()
            part(deadline) {
                client.aggregateGroupByPeriod(AggregateGroupByPeriodRequest(
                    setOf(metric), TimeRangeFilter.between(first.atStartOfDay(), until.atStartOfDay()), Period.ofDays(1),
                )).associate { bucket ->
                    bucket.result.dataOrigins.forEach { origins.add(it.packageName) }
                    bucket.startTime.toLocalDate() to bucket.result[metric]
                }
            }.orEmpty()
        }

        val steps = daily(StepsRecord::class, StepsRecord.COUNT_TOTAL)
        val distance = daily(DistanceRecord::class, DistanceRecord.DISTANCE_TOTAL)
        val active = daily(ActiveCaloriesBurnedRecord::class, ActiveCaloriesBurnedRecord.ACTIVE_CALORIES_TOTAL)
        val total = daily(TotalCaloriesBurnedRecord::class, TotalCaloriesBurnedRecord.ENERGY_TOTAL)
        val sleep = records(SleepSessionRecord::class, overnight)
        val exercise = records(ExerciseSessionRecord::class, first.minusDays(1).atStartOfDay(zone).toInstant())
        val resting = records(RestingHeartRateRecord::class)
        val hrv = records(HeartRateVariabilityRmssdRecord::class, overnight)
        val oxygen = records(OxygenSaturationRecord::class, overnight)
        val breathing = records(RespiratoryRateRecord::class, overnight)
        val weight = records(WeightRecord::class, today.minusDays(90).atStartOfDay(zone).toInstant())
        val fat = records(BodyFatRecord::class)
        val vo2 = records(Vo2MaxRecord::class)

        val stats = dates.map { date ->
            val a = date.atStartOfDay(zone).toInstant()
            val b = date.plusDays(1).atStartOfDay(zone).toInstant()
            fun <T> List<T>?.latest(time: (T) -> Instant) =
                this?.filter { time(it) >= a && time(it) < b }?.maxByOrNull(time)
            val night = health.mainSession(sleep.await().orEmpty(), date, zone)
            val workouts = exercise.await()?.filter { it.startTime < b && it.endTime > a }
                ?.sortedBy { it.startTime }?.map {
                    Workout(it.title?.trim()?.takeIf(String::isNotEmpty), health.exerciseTypeName(it.exerciseType),
                        it.startTime.toEpochMilli(), it.endTime.toEpochMilli())
                }
            HealthDayStats(
                date = date.toString(),
                steps = steps.await()[date],
                distanceM = distance.await()[date]?.inMeters,
                activeKcal = active.await()[date]?.inKilocalories?.roundToInt(),
                totalKcal = total.await()[date]?.inKilocalories?.roundToInt(),
                exerciseMin = workouts?.minutesBetween(a.toEpochMilli(), b.toEpochMilli()),
                restingHr = resting.await().latest { it.time }?.beatsPerMinute?.toInt(),
                hrvMs = hrv.await()?.nightlyHrv(night, a, b),
                sleep = night?.let(::sleepNight),
                spo2Pct = oxygen.await()?.filter { it.time.inside(night) }?.map { it.percentage.value }
                    ?.average()?.takeIf(Double::isFinite),
                respRate = breathing.await()?.filter { it.time.inside(night) }?.map { it.rate }
                    ?.average()?.takeIf(Double::isFinite),
                weightKg = weight.await().latest { it.time }?.weight?.inKilograms,
                bodyFatPct = fat.await().latest { it.time }?.percentage?.value,
                vo2Max = vo2.await().latest { it.time }?.vo2MillilitersPerMinuteKilogram,
                exercise = workouts.orEmpty(),
            )
        }
        val sources = origins.map { name ->
            part(deadline) {
                val pm = context.packageManager
                pm.getApplicationLabel(pm.getApplicationInfo(name, 0)).toString()
            } ?: name
        }.sorted()
        HealthHistory(now, stats, sources, names)
    }

    private fun sleepNight(s: SleepSessionRecord): SleepNight {
        fun minutes(vararg stages: Int) = if (s.stages.isEmpty()) null else health.stageMinutes(s, *stages)
        val awake = minutes(SleepSessionRecord.STAGE_TYPE_AWAKE, SleepSessionRecord.STAGE_TYPE_AWAKE_IN_BED)
        val bed = Duration.between(s.startTime, s.endTime).toMinutes().toInt()
        return SleepNight(s.startTime.toEpochMilli(), s.endTime.toEpochMilli(), bed, (bed - (awake ?: 0)).coerceAtLeast(0),
            minutes(SleepSessionRecord.STAGE_TYPE_DEEP), minutes(SleepSessionRecord.STAGE_TYPE_REM),
            minutes(SleepSessionRecord.STAGE_TYPE_LIGHT), awake, phases(s, bed))
    }

    private fun phases(s: SleepSessionRecord, bed: Int): List<SleepPhase> {
        var edge = 0
        fun minute(at: java.time.Instant) = Duration.between(s.startTime, at).toMinutes().toInt()
        return s.stages.sortedBy { it.startTime }.mapNotNull {
            val name = when (it.stage) {
                SleepSessionRecord.STAGE_TYPE_DEEP -> "deep"
                SleepSessionRecord.STAGE_TYPE_REM -> "rem"
                SleepSessionRecord.STAGE_TYPE_LIGHT -> "light"
                SleepSessionRecord.STAGE_TYPE_AWAKE, SleepSessionRecord.STAGE_TYPE_AWAKE_IN_BED -> "awake"
                else -> return@mapNotNull null
            }
            val from = maxOf(edge, minute(it.startTime))
            val to = minOf(bed, minute(it.endTime))
            if (to <= from) return@mapNotNull null
            edge = to
            SleepPhase(from, to - from, name)
        }
    }

    private suspend fun <T> part(deadline: Long, block: suspend () -> T): T? =
        withTimeoutOrNull(deadline - SystemClock.elapsedRealtime()) {
            try {
                block()
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                null
            }
        }
}
