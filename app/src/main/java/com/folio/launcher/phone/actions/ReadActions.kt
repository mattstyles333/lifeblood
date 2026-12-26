package com.folio.launcher.phone.actions

import android.Manifest
import android.app.NotificationManager
import android.app.usage.UsageStatsManager
import android.content.Context
import android.media.AudioManager
import com.folio.launcher.FolioApp
import com.folio.launcher.data.OwnApps
import com.folio.launcher.data.RingerVisual
import com.folio.launcher.phone.AppsTool
import com.folio.launcher.phone.CalendarTool
import com.folio.launcher.phone.LocationTool
import com.folio.launcher.phone.NotificationsTool
import com.folio.launcher.phone.PhoneToolResult
import com.folio.launcher.phone.StatusTool
import java.time.Instant
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.temporal.ChronoUnit
import kotlin.math.roundToInt
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.put

private val EMPTY_ARGS = JsonObject(emptyMap())

private fun PhoneToolResult.objectOrNull(): JsonObject? =
    if (isError) null else runCatching { Json.parseToJsonElement(text) as? JsonObject }.getOrNull()

internal object StateAction : PhoneAction {
    override val id = "state"
    override val kind = ActionKind.Read
    override val module = ActionModule.Core

    override fun needs(context: Context): List<String> = emptyList()

    override suspend fun run(context: Context, args: JsonObject): ActionResult {
        val data = LinkedHashMap<String, JsonElement>()
        StatusTool(context).call(EMPTY_ARGS).objectOrNull()?.let { status ->
            (status["battery_percent"] as? JsonPrimitive)?.intOrNull?.let { data["battery_pct"] = JsonPrimitive(it) }
            status["charging"]?.let { data["charging"] = it }
            status["network"]?.let { data["network"] = it }
            status["screen_on"]?.let { data["screen_on"] = it }
            status["ringer"]?.let { data["ringer"] = it }
        }
        (context.applicationContext as? FolioApp)?.ringer?.visual?.value?.let { visual ->
            val wire = when (visual) {
                RingerVisual.Sound -> "sound"
                RingerVisual.Vibrate -> "vibrate"
                RingerVisual.Silent -> "silent"
            }
            data["ringer"] = JsonPrimitive(wire)
        }
        runCatching {
            val manager = context.getSystemService(NotificationManager::class.java)
            manager != null && manager.currentInterruptionFilter != NotificationManager.INTERRUPTION_FILTER_ALL
        }.getOrNull()?.let { data["dnd"] = JsonPrimitive(it) }
        (context.applicationContext as? FolioApp)?.places?.current?.value?.let { data["place"] = JsonPrimitive(it) }
        context.getSystemService(AudioManager::class.java)?.let { audio ->
            data["volumes"] = buildJsonObject {
                val streams = listOf(
                    "ring" to AudioManager.STREAM_RING,
                    "media" to AudioManager.STREAM_MUSIC,
                    "alarm" to AudioManager.STREAM_ALARM,
                    "notification" to AudioManager.STREAM_NOTIFICATION,
                )
                for ((name, stream) in streams) {
                    val volume = runCatching { audio.getStreamVolume(stream) }.getOrNull() ?: continue
                    val max = runCatching { audio.getStreamMaxVolume(stream) }.getOrNull() ?: continue
                    val pct = if (max > 0) ((volume * 100.0) / max).roundToInt().coerceIn(0, 100) else 0
                    put(name, pct)
                }
            }
        }
        if (Needs.hasUsageAccess(context)) {
            foregroundApp(context)?.let { data["foreground_app"] = it }
        }
        return ActionResult.ok(JsonObject(data))
    }

    private suspend fun foregroundApp(context: Context): JsonObject? {
        val folio = context.applicationContext as? FolioApp ?: return null
        val now = System.currentTimeMillis()
        val dayStart = com.folio.launcher.data.Ranking.startOfDay(now)
        val stats = withContext(Dispatchers.IO) {
            runCatching {
                context.getSystemService(UsageStatsManager::class.java)
                    ?.queryUsageStats(UsageStatsManager.INTERVAL_DAILY, dayStart, now)
                    .orEmpty()
            }.getOrDefault(emptyList())
        }
        var newestAt = 0L
        var newestPackage: String? = null
        for (stat in stats) {
            val pkg = stat.packageName ?: continue
            if (OwnApps.has(pkg)) continue
            if (stat.lastTimeUsed > newestAt) {
                newestAt = stat.lastTimeUsed
                newestPackage = pkg
            }
        }
        val pkg = newestPackage ?: return null
        val label = folio.appRepository.apps.value.firstOrNull { it.packageName == pkg }?.label ?: pkg
        return buildJsonObject {
            put("package", pkg)
            put("label", label)
        }
    }
}

internal object LocationAction : PhoneAction {
    override val id = "location"
    override val kind = ActionKind.Read
    override val module = ActionModule.Core

    override fun needs(context: Context): List<String> {
        val tool = LocationTool(context)
        return tool.needs.mapNotNull { permission -> Needs.missing(context, permission) }
    }

    override suspend fun run(context: Context, args: JsonObject): ActionResult {
        // A fresh fix capped at 8 s, reusing the phone `location` reader.
        val result = LocationTool(context, fixTimeoutMs = 8_000L).call(EMPTY_ARGS)
        val data = result.objectOrNull() ?: return ActionResult.error("failed:location")
        return ActionResult.ok(data)
    }
}

internal object NotificationsReadAction : PhoneAction {
    override val id = "notifications_read"
    override val kind = ActionKind.Read
    override val module = ActionModule.Core

    override fun needs(context: Context): List<String> =
        if (Needs.hasNotificationListener(context)) emptyList() else listOf(Needs.NOTIFICATION_LISTENER)

    override fun argsOk(context: Context, args: JsonObject): Boolean {
        if (args.hasArg("app")) {
            val app = args.stringArg("app") ?: return false
            if (app.isBlank() || app.length > 200) return false
        }
        if (args.hasArg("limit")) {
            val limit = args.intArg("limit") ?: return false
            if (limit !in 1..50) return false
        }
        return true
    }

    override suspend fun run(context: Context, args: JsonObject): ActionResult {
        val limit = (args.intArg("limit") ?: 20).coerceIn(1, 50)
        val filter = args.stringArg("app")?.takeIf { it.isNotBlank() }
        val rows = NotificationsTool(context).detailRows(filter, limit)
            ?: return ActionResult.error("failed:notifications")
        val out = buildJsonArray {
            rows.forEach { row ->
                add(buildJsonObject {
                    put("app", row.packageName)
                    put("label", row.label)
                    row.title?.let { put("title", it) }
                    row.text?.let { put("text", it) }
                    put("key", row.key)
                    val posted = runCatching {
                        OffsetDateTime.ofInstant(Instant.ofEpochMilli(row.postTimeMs), ZoneId.systemDefault())
                            .truncatedTo(ChronoUnit.SECONDS)
                            .format(DateTimeFormatter.ISO_OFFSET_DATE_TIME)
                    }.getOrNull()
                    posted?.let { put("posted", it) }
                    put("has_reply", row.hasReply)
                })
            }
        }
        return ActionResult.ok(buildJsonObject {
            put("count", rows.size)
            put("notifications", out)
        })
    }
}

internal object AppsListAction : PhoneAction {
    override val id = "apps_list"
    override val kind = ActionKind.Read
    override val module = ActionModule.Core

    override fun needs(context: Context): List<String> = emptyList()

    override suspend fun run(context: Context, args: JsonObject): ActionResult {
        val apps = AppsTool(context).installed()
        return ActionResult.ok(buildJsonObject {
            put("count", apps.size)
            put("apps", buildJsonArray {
                apps.forEach { (pkg, label) ->
                    add(buildJsonObject {
                        put("package", pkg)
                        put("label", label)
                    })
                }
            })
        })
    }
}

internal object UsageTodayAction : PhoneAction {
    override val id = "usage_today"
    override val kind = ActionKind.Read
    override val module = ActionModule.Core

    override fun needs(context: Context): List<String> =
        if (Needs.hasUsageAccess(context)) emptyList() else listOf(Needs.USAGE_ACCESS)

    override suspend fun run(context: Context, args: JsonObject): ActionResult {
        val data = AppsTool(context).usageToday(limit = 20) ?: return ActionResult.error("failed:usage")
        return ActionResult.ok(data)
    }
}

internal object CalendarReadAction : PhoneAction {
    override val id = "calendar_read"
    override val kind = ActionKind.Read
    override val module = ActionModule.Core

    override fun needs(context: Context): List<String> =
        listOfNotNull(Needs.missing(context, Manifest.permission.READ_CALENDAR))

    override fun argsOk(context: Context, args: JsonObject): Boolean {
        if (args.hasArg("days")) {
            val days = args.intArg("days") ?: return false
            if (days !in 1..14) return false
        }
        return true
    }

    override suspend fun run(context: Context, args: JsonObject): ActionResult {
        val days = args.intArg("days") ?: 1
        val result = CalendarTool(context).readWindow(days * 24)
        val data = result.objectOrNull() ?: return ActionResult.error("failed:calendar")
        return ActionResult.ok(data)
    }
}
