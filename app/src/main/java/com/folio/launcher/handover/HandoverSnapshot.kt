package com.folio.launcher.handover

import android.Manifest
import android.app.AlarmManager
import android.app.NotificationManager
import android.content.Context
import android.os.PowerManager
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import com.folio.launcher.FolioApp
import com.folio.launcher.data.RingerController
import com.folio.launcher.data.folioPrefs
import com.folio.launcher.data.folioUsage
import com.folio.launcher.notebook.NotesOutbox
import com.folio.launcher.phone.actions.HubControl
import com.folio.launcher.phone.actions.Needs
import com.folio.launcher.power.a11y.OpagentAccessibilityService
import com.folio.launcher.power.shizuku.ShizukuState
import java.io.File
import java.io.FileInputStream
import java.io.FileNotFoundException
import java.io.FileOutputStream
import java.io.InputStream
import java.nio.file.Files
import java.security.MessageDigest
import java.time.Instant
import kotlin.coroutines.CoroutineContext
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.add
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import kotlinx.serialization.json.putJsonObject

private const val FLUSH_WAIT_MS = 10_000L
private const val SPARE_BYTES = 16L * 1024 * 1024

/**
 * What Lifeblood copies: everything to disk first ([flush]), then a copy of it in
 * `noBackupFilesDir/handover_out/<epoch>/` ([take]), so nothing written later changes what is
 * served. It holds keys: [sweep] deletes it on every end. Nothing here is logged.
 */
internal object HandoverSnapshot {
    private const val OUT = "handover_out"
    private const val MANIFEST = "manifest.json"

    /** Every `apply()`-written file that moves, or whose older writes must not be lost. */
    private val PREFS = listOf("gym", "routine", "folio_places", "notebook", "folio_hub_control")
    private val OTHER_PREFS = listOf(
        "folio_dnd", "folio_notices", "folio_push", "folio_weather", "folio_telemetry", "folio_migrations",
        "folio_home_front", "folio_update",
    )
    private val ROUTINE_DAY = Regex("""\d{4}-\d{2}-\d{2}:(wake|ticks|posted)""")
    private val FILES = listOf(
        "wallpaper.jpg", "hub_events.json", "hub_receipts.json", "hub_state.json", "hub_config.json",
        "hub_gym.json", "tidbits.json",
    )

    data class Item(val name: String, val size: Long, val sha256: String)

    /** Why not now; a throw means it can't tell. */
    fun reasons(app: FolioApp): List<String> {
        val reasons = ArrayList<String>()
        if (NotesOutbox.isRecording) reasons += "recording"
        val receipts = app.receipts.all().values
        val now = Instant.now()
        val waiting = receipts.any {
            it.result == "awaiting" && runCatching { Instant.parse(it.expires) > now }.getOrDefault(true)
        }
        if (waiting) reasons += "approval_waiting"
        // Not one left `running` by a process that died: that would block every import.
        if (app.receipts.anyRunning()) reasons += "action_running"
        // Opagent's Silent holds the owner's own DND policy, which doesn't move.
        val stashed = app.getSharedPreferences("folio_dnd", Context.MODE_PRIVATE).contains("saved_policy")
        val filter = app.getSystemService(NotificationManager::class.java).currentInterruptionFilter
        if (stashed && filter != NotificationManager.INTERRUPTION_FILTER_ALL) reasons += "silent_on"
        return reasons
    }

    /**
     * Everything still on its way to disk, store by store. Call with the work locks held and the
     * gate closed. False: something couldn't be saved in time, so nothing may be copied.
     */
    suspend fun flush(app: FolioApp): Boolean {
        if (!app.hubEvents.flush(FLUSH_WAIT_MS)) return false
        if (!app.hub.flushState(FLUSH_WAIT_MS)) return false
        if (!app.tidbitsStore.flush(FLUSH_WAIT_MS)) return false
        app.gym.settle()
        // A store applies its edits in order: an empty one returns once the earlier ones are saved.
        withTimeoutOrNull(FLUSH_WAIT_MS) {
            app.prefsStore.update { it }
            app.folioUsage.edit {}
            app.searchPicks.settle()
        } ?: return false
        // A commit that changes nothing still waits for the writes queued before it.
        return (PREFS + OTHER_PREFS).map {
            app.getSharedPreferences(it, Context.MODE_PRIVATE).edit().commit()
        }.all { it }
    }

    /** The copy and its manifest; null when there isn't the room for it. */
    suspend fun take(app: FolioApp, epoch: Long): Item? {
        // Before the roll is listed: a pick between the two adds a photo, it never loses one named here.
        val prefs = prefsJson(app)
        val sources = sources(app)
        val running = currentCoroutineContext()
        val dir = synchronized(this) {
            sweep(app, keep = null)
            File(app.noBackupFilesDir, "$OUT/$epoch").also { check(it.mkdirs()) }
        }
        if (!fits(dir, sources)) return null
        val items = ArrayList<Item>()
        prefs?.let { items += write(running, dir, "prefs/folio_prefs.json", it) }
        // The print is swapped by rename, outside any store.
        synchronized(app.wallpaper.swapLock) {
            for ((name, file) in sources) {
                if (name == "files/wallpaper.jpg") items += copy(running, dir, name, file)
            }
        }
        for ((name, file) in sources) {
            running.ensureActive()
            if (name == "files/wallpaper.jpg") continue
            try {
                items += copy(running, dir, name, file)
            } catch (e: FileNotFoundException) {
                // A roll photo pruned since it was listed is left out.
                if (!name.startsWith("files/roll/") || file.exists()) throw e
            }
        }
        for (name in PREFS) typed(app, name)?.let { items += write(running, dir, "typed/$name.json", it) }
        items += write(running, dir, "was.json", was(app))
        val manifest = buildJsonObject {
            put("v", 1)
            putJsonArray("items") {
                for (item in items) {
                    add(
                        buildJsonObject {
                            put("name", item.name)
                            put("size", item.size)
                            put("sha256", item.sha256)
                        },
                    )
                }
            }
        }
        return write(running, dir, MANIFEST, manifest)
    }

    fun hasRoom(app: Context): Boolean = fits(app.noBackupFilesDir, sources(app))

    private fun fits(dir: File, sources: List<Pair<String, File>>) =
        dir.usableSpace >= sources.sumOf { it.second.length() } + SPARE_BYTES

    /** The files that move as they are, by manifest name. */
    private fun sources(app: Context): List<Pair<String, File>> {
        val roll = File(app.filesDir, "roll").listFiles().orEmpty().map { "roll/${it.name}" }
        val files = (FILES + roll).map { "files/$it" to File(app.filesDir, it) }
        val stores = listOf("folio_usage", "folio_search_picks").map {
            "datastore/$it.preferences_pb" to File(app.filesDir, "datastore/$it.preferences_pb")
        }
        val notesRoot = File(app.noBackupFilesDir, "notes")
        val notes = notesRoot.listFiles().orEmpty().flatMap { folder ->
            folder.listFiles().orEmpty().filterNot { it.name.endsWith(".tmp") }
                .map { "notes/${folder.name}/${it.name}" to it }
        }
        return (stores + files + notes).filter { (_, file) ->
            file.isFile && !Files.isSymbolicLink(file.toPath())
        }
    }

    /** The file behind a manifest name (or the manifest), and nothing else. */
    fun item(app: Context, epoch: Long, name: String): File? {
        val dir = File(app.noBackupFilesDir, "$OUT/$epoch")
        val listed = name == MANIFEST || runCatching {
            val manifest = Json.parseToJsonElement(File(dir, MANIFEST).readText()) as JsonObject
            (manifest["items"] as JsonArray).any { ((it as JsonObject)["name"] as JsonPrimitive).content == name }
        }.getOrDefault(false)
        return if (listed) File(dir, name).takeIf { it.isFile } else null
    }

    /** Deletes every copy but the one of a freeze that still stands. */
    @Synchronized
    fun sweep(app: Context) {
        // Only Opagent makes copies.
        if (Handover.role != HandoverRole.GIVER) return
        val record = Handover.record()
        sweep(app, keep = record?.takeIf { it.state == HandoverState.FROZEN }?.epoch?.toString())
    }

    private fun sweep(app: Context, keep: String?) {
        File(app.noBackupFilesDir, OUT).listFiles()?.forEach { if (it.name != keep) it.deleteRecursively() }
    }

    private suspend fun prefsJson(app: FolioApp): JsonObject? {
        val raw = app.folioPrefs.data.first()[stringPreferencesKey("prefs_json")] ?: return null
        val all = Json.parseToJsonElement(raw) as JsonObject
        return JsonObject(all - "skippedRole" - "accessOffered")
    }

    private fun typed(app: Context, file: String): JsonObject? {
        val saved = app.getSharedPreferences(file, Context.MODE_PRIVATE).all
            .filterKeys { wanted(file, it) }
        if (saved.isEmpty()) return null
        return buildJsonObject {
            for ((key, value) in saved) {
                val (type, json) = typedValue(value) ?: continue
                putJsonObject(key) {
                    put("t", type)
                    put("v", json)
                }
            }
        }
    }

    private fun wanted(file: String, key: String): Boolean = when (file) {
        "gym" -> key == "lastId"
        "routine" -> key in setOf("enabled", "seen", "pending", "withdrawn") || ROUTINE_DAY.matches(key)
        "folio_places" -> key in setOf("enabled", "home", "work", "gym")
        "notebook" -> key == "hub"
        "folio_hub_control" -> key in setOf("protected_apps", "protected_apps_version", "messaging_apps")
        else -> false
    }

    private fun typedValue(value: Any?): Pair<String, JsonElement>? = when (value) {
        is String -> "string" to JsonPrimitive(value)
        is Int -> "int" to JsonPrimitive(value)
        is Long -> "long" to JsonPrimitive(value)
        is Boolean -> "bool" to JsonPrimitive(value)
        is Float -> "float" to JsonPrimitive(value)
        is Set<*> -> "set" to buildJsonArray { value.forEach { add(it as String) } }
        else -> null
    }

    /** What Opagent holds now, by the ids of Lifeblood's permissions list. Offered there, never turned on. */
    private suspend fun was(app: FolioApp): JsonObject {
        val control = HubControl(app)
        fun held(vararg permissions: String) = permissions.all { Needs.granted(app, it) }
        val health = app.healthReader.status().granted.isNotEmpty()
        fun has(check: () -> Boolean) = runCatching(check).getOrDefault(false)
        val had = listOf(
            "home" to has { RingerController.isDefaultHome(app) },
            "notifications" to has { app.getSystemService(NotificationManager::class.java).areNotificationsEnabled() },
            "notification_access" to Needs.hasNotificationListener(app),
            "dnd" to Needs.hasDndAccess(app),
            "usage" to Needs.hasUsageAccess(app),
            "alarms" to has { app.getSystemService(AlarmManager::class.java).canScheduleExactAlarms() },
            "location" to held(Manifest.permission.ACCESS_FINE_LOCATION),
            "location_always" to held(Manifest.permission.ACCESS_BACKGROUND_LOCATION),
            "phone" to held(
                Manifest.permission.READ_CALL_LOG,
                Manifest.permission.READ_PHONE_STATE,
                Manifest.permission.CALL_PHONE,
            ),
            "sms" to held(
                Manifest.permission.READ_SMS,
                Manifest.permission.RECEIVE_SMS,
                Manifest.permission.SEND_SMS,
            ),
            "contacts" to held(Manifest.permission.READ_CONTACTS),
            "calendar" to held(Manifest.permission.READ_CALENDAR, Manifest.permission.WRITE_CALENDAR),
            "photos" to has { android.os.Build.VERSION.SDK_INT >= 33 && held(Manifest.permission.READ_MEDIA_IMAGES) },
            "microphone" to held(Manifest.permission.RECORD_AUDIO),
            "health" to health,
            "battery" to has {
                app.getSystemService(PowerManager::class.java).isIgnoringBatteryOptimizations(app.packageName)
            },
            "accessibility" to OpagentAccessibilityService.isSystemEnabled(app),
            "shizuku" to has { ShizukuState.isReady() },
            "hub_control" to control.enabled(),
        )
        return buildJsonObject {
            putJsonObject("control") {
                put("hub", control.enabled())
                put("accessibility", control.accessibilityEnabled())
                put("shizuku", control.shizukuEnabled())
            }
            putJsonArray("had") { for ((id, on) in had) if (on) add(id) }
        }
    }

    private fun write(running: CoroutineContext, dir: File, name: String, json: JsonObject): Item =
        store(running, dir, name, json.toString().encodeToByteArray().inputStream())

    private fun copy(running: CoroutineContext, dir: File, name: String, source: File): Item =
        FileInputStream(source).use {
            // The original too: what was copied is what a restart would find.
            it.fd.sync()
            store(running, dir, name, it)
        }

    private fun store(running: CoroutineContext, dir: File, name: String, input: InputStream): Item {
        val target = File(dir, name)
        target.parentFile?.mkdirs()
        val digest = MessageDigest.getInstance("SHA-256")
        var size = 0L
        FileOutputStream(target).use { out ->
            val buffer = ByteArray(64 * 1024)
            while (true) {
                running.ensureActive()
                val read = input.read(buffer)
                if (read < 0) break
                out.write(buffer, 0, read)
                digest.update(buffer, 0, read)
                size += read
            }
            out.fd.sync()
        }
        return Item(name, size, digest.digest().joinToString("") { "%02x".format(it) })
    }
}
