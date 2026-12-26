package com.folio.launcher.hub

import com.folio.launcher.handover.Handover
import android.content.Context
import com.folio.launcher.phone.actions.PhoneActions
import java.io.File
import java.io.FileOutputStream
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.time.Instant
import java.util.concurrent.TimeUnit
import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock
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

/** Whether a `running` receipt's action can still be at work at [now] (phone time). */
internal fun Receipt.withinTimeLimit(now: Instant): Boolean {
    val startedAt = runCatching { Instant.parse(at) }.getOrNull() ?: return false
    val timeoutMs = action?.let { PhoneActions.find(it)?.timeoutMs } ?: DEFAULT_ACTION_TIMEOUT_MS
    return now < startedAt.plusMillis(timeoutMs + RUNNING_GRACE_MS)
}

private const val RUNNING_GRACE_MS = 30_000L
private const val DEFAULT_ACTION_TIMEOUT_MS = 10_000L

/** Thread-safe `hub_receipts.json` shared by hub sync and the approval activity. */
internal class OutboxReceipts(context: Context) {
    private val file = File(context.applicationContext.filesDir, "hub_receipts.json")
    private val json = Json { ignoreUnknownKeys = true }
    private val lock = ReentrantLock()

    fun all(): Map<String, Receipt> = lock.withLock { readLocked().toMap() }

    fun get(id: String): Receipt? = lock.withLock { readLocked()[id] }

    fun mutate(transform: (MutableMap<String, Receipt>) -> Unit) {
        lock.withLock {
            val receipts = readLocked()
            transform(receipts)
            saveLocked(receipts)
        }
    }

    /** Atomically moves an `awaiting` receipt; false when it is missing or already resolved. */
    fun resolveAwaiting(id: String, transform: (Receipt) -> Receipt): Boolean = lock.withLock {
        // Inside the lock: a claim either finishes before a freeze looks again, or sees it closed.
        if (!Handover.mayWork()) return false
        val receipts = readLocked()
        val current = receipts[id] ?: return false
        if (current.result != "awaiting") return false
        receipts[id] = transform(current)
        saveLocked(receipts)
        true
    }

    /**
     * True while some action may still be running: a `running` receipt inside its time limit and
     * grace. An older one was left by a process that died.
     */
    fun anyRunning(now: Instant = Instant.now()): Boolean = runCatching {
        all().values.any { it.result == "running" && it.withinTimeLimit(now) }
    }.getOrDefault(false)

    /** True once the lock was free within [ms]: nothing that started earlier is still writing. */
    fun barrier(ms: Long): Boolean {
        if (!lock.tryLock(ms, TimeUnit.MILLISECONDS)) return false
        lock.unlock()
        return true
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
