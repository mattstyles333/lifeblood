package com.folio.launcher.hub

import android.content.Context
import java.io.File
import java.io.FileOutputStream
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import kotlinx.serialization.Serializable
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject

/** Pending destination used when a receipt resolves before this process has synced the hub. */
internal const val PENDING_ANY_DESTINATION = "*"

/**
 * One hub outbox receipt in `hub_receipts.json`. Kept after acknowledgement for replay
 * protection (pruned 24 h after expiry, except `awaiting` and `running`). Result codes are stable
 * (`done`, `failed`, `awaiting`, `running`); `data` and `error` are what the hub stores as
 * `outbox.result_data` / `outbox.result_error` (`data` is nulled once acked). Never the recipient,
 * message text or command of an approval: those live only in its PendingIntent extras and
 * notification.
 */
@Serializable
internal data class Receipt(
    val result: String,
    val at: String,
    val expires: String,
    val pendingFor: String? = null,
    val data: JsonObject? = null,
    val error: String? = null,
    val action: String? = null,
)

/** Thread-safe `hub_receipts.json` shared by hub sync and the approval activity. */
internal class OutboxReceipts(context: Context) {
    private val file = File(context.applicationContext.filesDir, "hub_receipts.json")
    private val json = Json { ignoreUnknownKeys = true }
    private val lock = Any()

    fun all(): Map<String, Receipt> = synchronized(lock) { readLocked().toMap() }

    fun get(id: String): Receipt? = synchronized(lock) { readLocked()[id] }

    fun mutate(transform: (MutableMap<String, Receipt>) -> Unit) {
        synchronized(lock) {
            val receipts = readLocked()
            transform(receipts)
            saveLocked(receipts)
        }
    }

    /** Atomically moves an `awaiting` receipt; false when it is missing or already resolved. */
    fun resolveAwaiting(id: String, transform: (Receipt) -> Receipt): Boolean = synchronized(lock) {
        val receipts = readLocked()
        val current = receipts[id] ?: return false
        if (current.result != "awaiting") return false
        receipts[id] = transform(current)
        saveLocked(receipts)
        true
    }

    private fun readLocked(): MutableMap<String, Receipt> =
        if (Files.notExists(file.toPath())) linkedMapOf() else json.decodeFromString<Map<String, Receipt>>(file.readText()).toMutableMap()

    private fun saveLocked(receipts: Map<String, Receipt>) {
        val temp = File(file.parentFile, "${file.name}.tmp")
        FileOutputStream(temp).use {
            it.write(json.encodeToString(receipts).encodeToByteArray())
            it.fd.sync()
        }
        Files.move(temp.toPath(), file.toPath(), StandardCopyOption.ATOMIC_MOVE)
    }
}
