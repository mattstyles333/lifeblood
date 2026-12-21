package com.folio.launcher.power.shizuku

import android.content.ComponentName
import android.content.ServiceConnection
import android.os.IBinder
import android.os.Parcel
import android.os.SystemClock
import com.folio.launcher.BuildConfig
import com.folio.launcher.phone.actions.ActionResult
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import rikka.shizuku.Shizuku

internal data class ShellOutput(
    val timedOut: Boolean,
    val exit: Int,
    val stdout: String,
    val stderr: String,
)

/**
 * Client edge for [ShellUserService]: binds lazily via `Shizuku.bindUserService` and executes
 * shell commands on `Dispatchers.IO`. On bind timeout, clears pending state and unbinds with
 * `remove = true`. Passes only the remaining time budget (minus join margin) to the service.
 */
internal object ShizukuShell {
    private const val BIND_TIMEOUT_MS = 5_000L
    private const val JOIN_MARGIN_MS = 1_500L
    private const val MIN_RUN_MS = 500L
    private const val MAX_RESULT_BYTES = 15 * 1024

    private val lock = Any()

    @Volatile
    private var binder: IBinder? = null

    @Volatile
    private var pending: CompletableDeferred<IBinder?>? = null

    @Volatile
    private var currentArgs: Shizuku.UserServiceArgs? = null

    private val connection = object : ServiceConnection {
        override fun onServiceConnected(name: ComponentName?, service: IBinder?) {
            val usable = service?.takeIf { it.pingBinder() }
            synchronized(lock) {
                binder = usable
                pending?.complete(usable)
                pending = null
            }
        }

        override fun onServiceDisconnected(name: ComponentName?) {
            synchronized(lock) {
                binder = null
                pending?.complete(null)
                pending = null
            }
        }
    }

    fun onBinderDead() {
        synchronized(lock) {
            binder = null
            pending?.complete(null)
            pending = null
            currentArgs = null
        }
    }

    private fun userServiceArgs(): Shizuku.UserServiceArgs =
        currentArgs ?: Shizuku.UserServiceArgs(
            ComponentName(BuildConfig.APPLICATION_ID, ShellUserService::class.java.name),
        )
            .daemon(false)
            .processNameSuffix("shizuku_shell")
            .tag("shell")
            .debuggable(BuildConfig.DEBUG)
            .version(BuildConfig.VERSION_CODE)
            .also { currentArgs = it }

    private suspend fun getBinder(): IBinder? {
        synchronized(lock) {
            binder?.takeIf { it.pingBinder() }?.let { return it }
            binder = null
        }
        val args = synchronized(lock) { userServiceArgs() }
        val deferred = synchronized(lock) {
            pending ?: CompletableDeferred<IBinder?>().also { next ->
                pending = next
                val bound = runCatching {
                    Shizuku.bindUserService(args, connection)
                }.isSuccess
                if (!bound) {
                    next.complete(null)
                    pending = null
                }
            }
        }
        val connected = withTimeoutOrNull(BIND_TIMEOUT_MS) { deferred.await() }?.takeIf { it.pingBinder() }
        if (connected == null) {
            synchronized(lock) {
                if (pending === deferred) pending = null
                if (binder?.pingBinder() != true) binder = null
            }
            runCatching { Shizuku.unbindUserService(args, connection, true) }
        }
        return connected
    }

    suspend fun exec(cmd: String, totalBudgetMs: Long): ShellOutput? = withContext(Dispatchers.IO) {
        val startedMs = SystemClock.elapsedRealtime()
        val service = getBinder() ?: return@withContext null
        val elapsedMs = SystemClock.elapsedRealtime() - startedMs
        val runLimitMs = (totalBudgetMs - elapsedMs - JOIN_MARGIN_MS).coerceAtLeast(0L)
        if (runLimitMs < MIN_RUN_MS) {
            return@withContext ShellOutput(timedOut = true, exit = -1, stdout = "", stderr = "")
        }
        val data = Parcel.obtain()
        val reply = Parcel.obtain()
        try {
            data.writeInterfaceToken(ShellUserService.DESCRIPTOR)
            data.writeString(cmd)
            data.writeLong(runLimitMs)
            val ok = service.transact(ShellUserService.TRANSACTION_EXEC, data, reply, 0)
            if (!ok) return@withContext null
            reply.readException()
            val timedOut = reply.readInt() != 0
            val exit = reply.readInt()
            val stdout = reply.readString().orEmpty()
            val stderr = reply.readString().orEmpty()
            ShellOutput(timedOut = timedOut, exit = exit, stdout = stdout, stderr = stderr)
        } catch (_: Exception) {
            synchronized(lock) { binder = null }
            null
        } finally {
            data.recycle()
            reply.recycle()
        }
    }

    /** Formats `{exit, stdout, stderr}` capped to fit inside the 16 KB ack data limit. */
    fun toActionResult(output: ShellOutput): ActionResult {
        if (output.timedOut) return ActionResult.error("timeout")
        val full = buildJsonObject {
            put("exit", output.exit)
            put("stdout", output.stdout)
            put("stderr", output.stderr)
        }
        if (utf8Size(full) <= MAX_RESULT_BYTES) return ActionResult.ok(full)

        val half = 6 * 1024
        val trimmedOut = trimUtf8(output.stdout, half)
        val trimmedErr = trimUtf8(output.stderr, half)
        val truncated = buildJsonObject {
            put("exit", output.exit)
            put("stdout", trimmedOut)
            put("stderr", trimmedErr)
            put("truncated", true)
        }
        return ActionResult.ok(truncated)
    }

    private fun utf8Size(obj: JsonObject): Int = obj.toString().toByteArray(Charsets.UTF_8).size

    private fun trimUtf8(text: String, maxBytes: Int): String {
        val bytes = text.toByteArray(Charsets.UTF_8)
        if (bytes.size <= maxBytes) return text
        var end = maxBytes
        while (end > 0 && (bytes[end].toInt() and 0xC0) == 0x80) end--
        return String(bytes, 0, end, Charsets.UTF_8)
    }
}
