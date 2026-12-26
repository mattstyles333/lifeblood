package com.folio.launcher.notebook

import com.folio.launcher.handover.Handover
import android.content.Context
import com.folio.launcher.FolioApp
import java.io.File
import java.time.Instant
import java.util.UUID
import java.util.concurrent.atomic.AtomicInteger
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

internal class Pending(val file: File) {
    val id = file.nameWithoutExtension
    val time: Instant = Instant.ofEpochMilli(id.split('_')[1].toLong())
    private val retry = File(file.parentFile, "$id.retry")
    private val state = runCatching { retry.readText().split(',').map(String::toLong) }.getOrNull()
    private val since = state?.getOrNull(0) ?: time.toEpochMilli()
    private val attempt = state?.getOrNull(1)?.toInt() ?: 0
    val due = state?.getOrNull(2) ?: 0
    val failed get() = System.currentTimeMillis() - since >= 7 * 86_400_000L
    fun acknowledge() { if (file.delete()) retry.delete() }
    fun defer(reset: Boolean = false) {
        val now = System.currentTimeMillis()
        val next = now + (60_000L shl attempt.coerceIn(0, 8))
        val tmp = File("$retry.tmp")
        tmp.writeText(if (reset) "$now,0,0" else "$since,${attempt + 1},$next")
        check(tmp.renameTo(retry))
    }
}

/** Payload is the queue entry. Losing retry metadata never loses a note. */
internal class NotesOutbox(private val app: FolioApp, address: String) {
    val api = NotesApi(app, address)
    private val key = UUID.nameUUIDFromBytes(address.toByteArray())
    private val dir = File(app.noBackupFilesDir, "notes/$key")

    companion object {
        /** Held by the drain; the hand-over takes it to stop work. */
        internal val lock = Mutex()
        private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
        val changes = MutableStateFlow(0)
        /** Typed notes being written: the hand-over waits for them before it copies. */
        internal val writes = AtomicInteger()
        @Volatile private var recording: File? = null
        /** A voice note is being taken: a reason not to freeze. */
        val isRecording get() = recording != null
        private var lastRecorder: Pair<UUID, NotesRecorder>? = null

        suspend fun flush(context: Context) = withContext(Dispatchers.IO) {
            val app = context.applicationContext as FolioApp
            val address = app.prefsStore.data.first().hubAddress
            if (address.isNotBlank()) NotesOutbox(app, address).drain()
        }
    }

    // Keep the final result, retry and undo available when the pager recreates Notebook.
    fun recorder(): NotesRecorder {
        lastRecorder?.let { if (it.first == key) return it.second }
        return NotesRecorder(app, this).also { lastRecorder = key to it }
    }

    private fun newFile(ext: String): File {
        dir.mkdirs()
        return File(dir, "n_${System.currentTimeMillis()}_${UUID.randomUUID().toString().take(6)}.$ext")
    }

    fun begin(hex: Boolean): File {
        check(recording == null)
        return newFile(if (hex) "hex" else "aac").also { recording = it }
    }

    fun finish() {
        recording = null
        changed()
    }

    suspend fun write(text: String) = withContext(Dispatchers.IO) {
        // Counted before the gate is asked, so a freeze either waits for this note or refuses it.
        writes.incrementAndGet()
        try {
            if (!Handover.mayWork()) {
                Handover.say()
                return@withContext false
            }
            runCatching {
                val target = newFile("txt")
                val temp = File("$target.tmp")
                temp.outputStream().use { it.write(text.toByteArray()); it.fd.sync() }
                check(temp.renameTo(target))
                changed()
            }.isSuccess
        } finally {
            writes.decrementAndGet()
        }
    }

    fun pending() = dir.listFiles().orEmpty().filter {
        it.extension in setOf("txt", "aac", "hex") && it != recording
    }.map(::Pending).sortedByDescending { it.time }

    fun changed() {
        changes.update { it + 1 }
        scope.launch { drain() }
    }

    fun retry(item: Pending) {
        if (!Handover.mayWork()) return Handover.say()
        scope.launch {
            lock.withLock { runCatching { if (item.file.exists()) item.defer(reset = true) } }
            changed()
        }
    }

    private suspend fun drain() = lock.withLock {
        for (item in pending()) {
            currentCoroutineContext().ensureActive()
            if (!Handover.mayWork()) break
            if (item.failed || item.due > System.currentTimeMillis()) continue
            if (app.prefsStore.data.first().hubAddress != api.address) break
            if (runCatching { api.send(item.file, item.time) }.getOrDefault(false)) item.acknowledge()
            else runCatching { item.defer() }
            changes.update { it + 1 }
        }
    }
}
