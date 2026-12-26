package com.folio.launcher.health

import android.content.Context
import java.io.File
import java.time.ZoneId
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.serialization.json.Json

internal class HealthHistoryRepo(context: Context, private val reader: HealthHistoryReader) {
    private val cache by lazy { File(context.filesDir, "health_history.json") }
    private val mutex = Mutex()
    private val current = MutableStateFlow<HealthHistory?>(null)
    val history: StateFlow<HealthHistory?> = current
    private val loaded = CoroutineScope(Dispatchers.IO).launch {
        current.value = runCatching { Json.decodeFromString<HealthHistory>(cache.readText()) }.getOrNull()
    }

    /** False when Health Connect didn't answer, so what it gives is still unknown. */
    suspend fun refresh(force: Boolean = false, maxAgeMs: Long = 900_000L): Boolean = withContext(Dispatchers.IO) {
        loaded.join()
        mutex.withLock {
            val previous = current.value
            if (!force && previous != null && System.currentTimeMillis() - previous.readAt in 0 until maxAgeMs) {
                return@withLock true
            }
            val result = reader.read(zone = ZoneId.systemDefault())
            if (result.readAt == 0L) return@withLock false
            val temp = File(cache.parentFile, "${cache.name}.tmp")
            if (result.granted.none { it != "health_data_history" && it != "health_data_in_background" }) {
                current.value = null
                cache.delete()
                temp.delete()
                return@withLock true
            }
            current.value = result
            try {
                temp.writeText(Json.encodeToString(HealthHistory.serializer(), result))
                temp.renameTo(cache)
            } catch (_: Exception) {
                // Keep the in-memory result if the disk is full.
            } finally {
                temp.delete()
            }
            true
        }
    }
}
