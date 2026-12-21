package com.folio.launcher.power.shizuku

import android.content.Context
import android.os.Binder
import android.os.IBinder
import android.os.Parcel
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.io.InputStream
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import kotlin.concurrent.thread
import kotlin.system.exitProcess

/**
 * Shizuku UserService running in a separate shell/root `app_process` (API 13+).
 *
 * Uses a raw [Binder] instead of AIDL so the build needs no `aidl` generation step. Handles:
 * - [TRANSACTION_DESTROY] (16777115, Shizuku's fixed destroy code) → exits the process.
 * - [TRANSACTION_EXEC] → runs `sh -c <cmd>` under `setsid` (falling back to plain `sh -c`) with a
 *   timeout, killing the whole process group on timeout via `kill -KILL -<pgid>`.
 */
class ShellUserService : Binder {
    constructor() : super()

    @Suppress("UNUSED_PARAMETER")
    constructor(context: Context) : super()

    override fun onTransact(code: Int, data: Parcel, reply: Parcel?, flags: Int): Boolean {
        return when (code) {
            TRANSACTION_DESTROY -> {
                reply?.writeNoException()
                thread(start = true, isDaemon = false) {
                    runCatching { Thread.sleep(50) }
                    exitProcess(0)
                }
                true
            }
            TRANSACTION_EXEC -> {
                data.enforceInterface(DESCRIPTOR)
                val cmd = data.readString().orEmpty()
                val timeoutMs = data.readLong().coerceIn(500L, MAX_TIMEOUT_MS)
                val result = execCommand(cmd, timeoutMs)
                reply?.writeNoException()
                reply?.writeInt(if (result.timedOut) 1 else 0)
                reply?.writeInt(result.exit)
                reply?.writeString(result.stdout)
                reply?.writeString(result.stderr)
                true
            }
            else -> super.onTransact(code, data, reply, flags)
        }
    }

    private data class ExecResult(
        val timedOut: Boolean,
        val exit: Int,
        val stdout: String,
        val stderr: String,
    )

    private fun execCommand(cmd: String, timeoutMs: Long): ExecResult {
        var usedSetsid = true
        val process = try {
            // Pass cmd as argv $1 so it is never interpolated into the outer wrapper.
            ProcessBuilder("setsid", "sh", "-c", "echo $PGID_PREFIX$$; exec sh -c \"\$1\"", "--", cmd).start()
        } catch (_: IOException) {
            usedSetsid = false
            try {
                ProcessBuilder("sh", "-c", cmd).start()
            } catch (e: Exception) {
                return ExecResult(false, -1, "", e.javaClass.simpleName)
            }
        }
        val stdout = ByteArrayOutputStream()
        val stderr = ByteArrayOutputStream()
        val pgid = AtomicInteger(-1)
        val outThread = thread(start = true, isDaemon = true, name = "shizuku-stdout") {
            if (usedSetsid) {
                pgid.set(readPgidAndDrain(process.inputStream, stdout, MAX_CAPTURE_BYTES) ?: -1)
            } else {
                drainCapped(process.inputStream, stdout, MAX_CAPTURE_BYTES)
            }
        }
        val errThread = thread(start = true, isDaemon = true, name = "shizuku-stderr") {
            drainCapped(process.errorStream, stderr, MAX_CAPTURE_BYTES)
        }
        val finished = runCatching { process.waitFor(timeoutMs, TimeUnit.MILLISECONDS) }.getOrDefault(false)
        if (!finished) {
            val group = pgid.get()
            if (group > 1) {
                runCatching {
                    ProcessBuilder("kill", "-KILL", "--", "-$group").start().waitFor(500L, TimeUnit.MILLISECONDS)
                }
            }
            runCatching { process.destroyForcibly() }
        }
        runCatching { outThread.join(JOIN_TIMEOUT_MS) }
        runCatching { errThread.join(JOIN_TIMEOUT_MS) }
        val exit = if (finished) runCatching { process.exitValue() }.getOrDefault(-1) else -1
        return ExecResult(
            timedOut = !finished,
            exit = exit,
            stdout = stdout.toString(Charsets.UTF_8.name()),
            stderr = stderr.toString(Charsets.UTF_8.name()),
        )
    }

    /** Reads the leading `PGID_PREFIX<id>\n` sentinel line, then drains remaining stdout capped. */
    private fun readPgidAndDrain(stream: InputStream, target: ByteArrayOutputStream, maxBytes: Int): Int? {
        val firstLine = ByteArrayOutputStream()
        var foundPgid: Int? = null
        try {
            while (firstLine.size() < 64) {
                val b = stream.read()
                if (b < 0) break
                if (b == '\n'.code) {
                    val line = firstLine.toString(Charsets.UTF_8.name())
                    if (line.startsWith(PGID_PREFIX)) {
                        foundPgid = line.removePrefix(PGID_PREFIX).trim().toIntOrNull()
                    } else {
                        target.write(firstLine.toByteArray())
                        if (target.size() < maxBytes) target.write(b)
                    }
                    drainCapped(stream, target, maxBytes)
                    return foundPgid
                }
                firstLine.write(b)
            }
            val leftover = firstLine.toByteArray()
            if (leftover.isNotEmpty()) {
                target.write(leftover, 0, minOf(leftover.size, maxBytes))
            }
            drainCapped(stream, target, maxBytes)
        } catch (_: Exception) {
            // Stream closed or process terminated.
        }
        return foundPgid
    }

    private fun drainCapped(stream: InputStream, target: ByteArrayOutputStream, maxBytes: Int) {
        val buffer = ByteArray(2048)
        try {
            while (true) {
                val read = stream.read(buffer)
                if (read < 0) break
                val remaining = maxBytes - target.size()
                if (remaining > 0) {
                    target.write(buffer, 0, minOf(read, remaining))
                }
            }
        } catch (_: Exception) {
            // Stream closed or process terminated.
        }
    }

    companion object {
        const val DESCRIPTOR = "com.folio.launcher.power.shizuku.ShellUserService"
        const val TRANSACTION_EXEC = IBinder.FIRST_CALL_TRANSACTION + 1
        // Shizuku reserves 16777115 (16777114 in AIDL) for destroying a UserService.
        const val TRANSACTION_DESTROY = 16777115
        private const val PGID_PREFIX = "__OPAGENT_PGID__="
        private const val MAX_TIMEOUT_MS = 20_000L
        private const val JOIN_TIMEOUT_MS = 500L
        private const val MAX_CAPTURE_BYTES = 20 * 1024
    }
}
