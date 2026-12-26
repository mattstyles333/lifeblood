package com.folio.launcher.handover.take

import android.content.Context
import android.system.Os
import android.system.OsConstants
import androidx.core.content.edit
import com.folio.launcher.data.PrefsStore
import java.io.File
import java.io.FileOutputStream
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import kotlinx.coroutines.runBlocking
import org.json.JSONArray
import org.json.JSONObject

private const val PREFS_ITEM = "prefs/folio_prefs.json"
private val DATASTORES = setOf(
    "datastore/folio_usage.preferences_pb",
    "datastore/folio_search_picks.preferences_pb",
)
private val FILES = setOf(
    "files/wallpaper.jpg", "files/hub_events.json", "files/hub_receipts.json", "files/hub_state.json",
    "files/hub_config.json", "files/hub_gym.json", "files/tidbits.json",
)
private val TYPED = setOf("gym", "routine", "folio_places", "notebook", "folio_hub_control")

private val ROUTINE_DAY = Regex("""\d{4}-\d{2}-\d{2}:(wake|ticks|posted)""")

/** The keys of each typed file that may arrive, as the giver picks them. The hub-control switches never move. */
private fun typedKey(file: String, key: String): Boolean = when (file) {
    "gym" -> key == "lastId"
    "routine" -> key in setOf("enabled", "seen", "pending", "withdrawn") || ROUTINE_DAY.matches(key)
    "folio_places" -> key in setOf("enabled", "home", "work", "gym")
    "notebook" -> key == "hub"
    "folio_hub_control" -> key in setOf("protected_apps", "protected_apps_version", "messaging_apps")
    else -> false
}
private val SEGMENT = Regex("[A-Za-z0-9._ -]{1,160}")

internal const val WAS_ITEM = "was.json"

/** Only names of the contract: anything else refuses the whole import. */
internal fun knownItem(name: String): Boolean {
    val parts = name.split('/')
    if (parts.any { !SEGMENT.matches(it) || it == "." || it == ".." }) return false
    return name == PREFS_ITEM || name == WAS_ITEM || name in DATASTORES || name in FILES ||
        (parts.size == 3 && parts[0] == "files" && parts[1] == "roll") ||
        (parts.size == 3 && parts[0] == "notes" && !parts[2].endsWith(".tmp")) ||
        (parts.size == 2 && parts[0] == "typed" && parts[1].removeSuffix(".json") in TYPED && parts[1].endsWith(".json"))
}

/** Which of the four lines on the screen an item counts towards. */
internal fun partOf(name: String): String = when {
    name.startsWith("notes/") -> "notes"
    name == "files/wallpaper.jpg" || name.startsWith("files/roll/") -> "pictures"
    name == "files/hub_gym.json" || name == "typed/gym.json" || name == "typed/routine.json" -> "gym"
    else -> "settings"
}

/** What the staged import has reached; written atomically and synced, so a death at any point is read back. */
internal class Journal(val epoch: Long, val stage: String, val items: List<String>, val why: String = "")

internal const val STAGED = "staged"
internal const val PLACED = "placed"
internal const val REMOVE = "remove"

/**
 * The staging folder in `noBackupFilesDir` (it holds keys: deleted at every end), the journal beside it, and
 * putting the staged items in place or taking them away again. Every step can be repeated.
 */
internal class Staging(context: Context) {
    private val app = context.applicationContext
    private val root = File(app.noBackupFilesDir, "handover_in")
    private val journalFile = File(app.noBackupFilesDir, "handover_journal.json")

    /** Opagent's grants as they were, kept for the permissions list after the staging is gone. */
    private val wasFile = File(app.noBackupFilesDir, "handover_was.json")

    fun file(name: String) = File(root, name)

    fun usableSpace(): Long = app.noBackupFilesDir.usableSpace

    fun exists(): Boolean = root.exists()

    fun clear() {
        root.deleteRecursively()
    }

    /** A journal is there but can't be read: what it listed may be half in place. */
    fun journalUnreadable(): Boolean = journalFile.exists() && journal() == null

    fun journal(): Journal? = runCatching {
        val json = JSONObject(journalFile.readText())
        val items = json.getJSONArray("items")
        Journal(
            json.getLong("epoch"), json.getString("stage"),
            (0 until items.length()).map { items.getString(it) }.filter(::knownItem), json.optString("why"),
        )
    }.getOrNull()

    fun write(journal: Journal) {
        val json = JSONObject()
            .put("epoch", journal.epoch)
            .put("stage", journal.stage)
            .put("items", JSONArray(journal.items))
            .put("why", journal.why)
        val temp = File("${journalFile.path}.tmp")
        FileOutputStream(temp).use {
            it.write(json.toString().toByteArray())
            it.fd.sync()
        }
        Files.move(temp.toPath(), journalFile.toPath(), StandardCopyOption.ATOMIC_MOVE)
        syncDir(journalFile.parentFile!!)
    }

    fun forget() {
        journalFile.delete()
    }

    /** The ids Opagent had on. */
    fun had(): Set<String> = runCatching {
        val had = JSONObject(wasFile.readText()).getJSONArray("had")
        (0 until had.length()).map { had.getString(it) }.toSet()
    }.getOrDefault(emptySet())

    /**
     * Only in a process where no store is open yet. The prefs blob, which holds the hub pair, goes last.
     * Throws when something can't be put; the caller then removes.
     */
    fun place(items: List<String>) {
        if (WAS_ITEM in items && file(WAS_ITEM).exists()) move(file(WAS_ITEM), wasFile)
        for (name in items) {
            if (name == PREFS_ITEM || name == WAS_ITEM) continue
            if (name.startsWith("typed/")) {
                putTyped(name)
            } else {
                val from = file(name)
                val to = target(name)
                if (from.exists()) move(from, to) else check(to.exists())
            }
        }
        if (PREFS_ITEM in items) {
            val raw = file(PREFS_ITEM).readText()
            check(PrefsStore.read(raw) != null)
            runBlocking { PrefsStore.putStored(app, raw) }
        }
    }

    /**
     * Every name an import can have put here, for a journal that can't be read. Lifeblood was empty before the
     * import and Opagent keeps its own copy, so taking all of them away loses nothing.
     */
    fun everything(): List<String> {
        val roll = File(app.filesDir, "roll").listFiles().orEmpty().map { "files/roll/${it.name}" }
        val notes = File(app.noBackupFilesDir, "notes").listFiles().orEmpty().flatMap { dir ->
            dir.listFiles().orEmpty().map { "notes/${dir.name}/${it.name}" }
        }
        return (listOf(PREFS_ITEM, WAS_ITEM) + DATASTORES + FILES + TYPED.map { "typed/$it.json" } + roll + notes)
            .filter(::knownItem)
    }

    /** Takes away exactly what [place] puts, in the same kind of process: the prefs blob, with the hub pair, first. */
    fun remove(items: List<String>) {
        for (name in items.sortedByDescending { it == PREFS_ITEM }) {
            when {
                name == PREFS_ITEM -> File(app.filesDir, "datastore/folio_prefs.preferences_pb").delete()
                name == WAS_ITEM -> wasFile.delete()
                name.startsWith("typed/") -> check(typed(name).edit().clear().commit())
                else -> {
                    val target = target(name)
                    target.delete()
                    check(!target.exists())
                    // The note's and the roll's own folders, once empty.
                    if (name.startsWith("notes/") || name.startsWith("files/roll/")) target.parentFile?.delete()
                }
            }
        }
        check(!File(app.filesDir, "datastore/folio_prefs.preferences_pb").exists() || PREFS_ITEM !in items)
    }

    private fun target(name: String): File = when {
        name.startsWith("notes/") -> File(app.noBackupFilesDir, name)
        name.startsWith("files/") -> File(app.filesDir, name.removePrefix("files/"))
        else -> File(app.filesDir, name)
    }

    private fun move(from: File, to: File) {
        val parent = to.parentFile!!
        parent.mkdirs()
        Files.move(from.toPath(), to.toPath(), StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING)
        syncDir(parent)
    }

    private fun typed(name: String) =
        app.getSharedPreferences(name.removePrefix("typed/").removeSuffix(".json"), Context.MODE_PRIVATE)

    private fun putTyped(name: String) {
        val json = JSONObject(file(name).readText())
        val prefs = typed(name)
        val file = name.removePrefix("typed/").removeSuffix(".json")
        prefs.edit(commit = false) {
            for (key in json.keys()) {
                if (!typedKey(file, key)) continue
                val value = json.getJSONObject(key)
                when (value.getString("t")) {
                    "string" -> putString(key, value.getString("v"))
                    "int" -> putInt(key, value.getInt("v"))
                    "long" -> putLong(key, value.getLong("v"))
                    "bool" -> putBoolean(key, value.getBoolean("v"))
                    "float" -> putFloat(key, value.getDouble("v").toFloat())
                    "set" -> value.getJSONArray("v").let { set ->
                        putStringSet(key, (0 until set.length()).map { set.getString(it) }.toSet())
                    }
                    else -> error("type")
                }
            }
        }
        check(prefs.edit().commit())
    }

    private fun syncDir(dir: File) {
        runCatching {
            val fd = Os.open(dir.path, OsConstants.O_RDONLY, 0)
            try {
                Os.fsync(fd)
            } finally {
                Os.close(fd)
            }
        }
    }
}
