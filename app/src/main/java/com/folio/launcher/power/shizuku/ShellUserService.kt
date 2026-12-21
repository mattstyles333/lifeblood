package com.folio.launcher.power.shizuku

import android.content.Context
import android.os.Binder
import android.os.IBinder
import android.os.Parcel
import java.io.ByteArrayOutputStream
import java.io.InputStream
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread
import kotlin.system.exitProcess

/**
 * Shizuku UserService running in a separate shell/root `app_process` (API 13+).
 *
 * Uses a raw [Binder] instead of AIDL so the build needs no `aidl` generation step. Handles:
 * - [TRANSACTION_DESTROY] (16777115, Shizuku's fixed destroy code) → exits the process.
 * - [TRANSACTION_EXEC] → runs `sh -c <cmd>` with a timeout and returns exit, stdout and stderr.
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
                val timeoutMs = data.readLong().coerceIn(1_000L, MAX_TIMEOUT_MS)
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
        val process = try {
            ProcessBuilder("sh", "-c", cmd).start()
        } catch (e: Exception) {
            return ExecResult(false, -1, "", e.javaClass.simpleName)
        }
        val stdout = ByteArrayOutputStream()
        val stderr = ByteArrayOutputStream()
        val outThread = thread(start = true, isDaemon = true, name = "shizuku-stdout") {
            drainCapped(process.inputStream, stdout, MAX_CAPTURE_BYTES)
        }
        val errThread = thread(start = true, isDaemon = true, name = "shizuku-stderr") {
            drainCapped(process.errorStream, stderr, MAX_CAPTURE_BYTES)
        }
        val finished = runCatching { process.waitFor(timeoutMs, TimeUnit.MILLISECONDS) }.getOrDefault(false)
        if (!finished) {
            runCatching { process.destroyForcibly() }
        }
        runCatching { outThread.join(1_000L) }
        runCatching { errThread.join(1_000L) }
        val exit = if (finished) runCatching { process.exitValue() }.getOrDefault(-1) else -1
        return ExecResult(
            timedOut = !finished,
            exit = exit,
            stdout = stdout.toString(Charsets.UTF_8.name()),
            stderr = stderr.toString(Charsets.UTF_8.name()),
        )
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
        private const val MAX_TIMEOUT_MS = 20_000L
        private const val MAX_CAPTURE_BYTES = 20 * 1024
    }
}
