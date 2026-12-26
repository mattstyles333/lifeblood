package com.folio.launcher.handover.take

import android.content.ContentProviderClient
import android.content.Context
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Bundle
import android.os.ParcelFileDescriptor
import com.folio.launcher.handover.OPAGENT_PACKAGE
import java.io.Closeable
import java.util.concurrent.TimeUnit
import java.util.concurrent.CompletableFuture

private const val AUTHORITY = "com.folio.launcher.handover"
private const val GIVER_CERT = "c3bda2a10ca2660bd236420639943aa77f0216c47184eee7a5674413953174b4"

/** 2.24.5, the first Opagent with a giving side. */
private const val GIVER_MIN_VERSION = 101L
private const val CALL_LIMIT_S = 20L

/** `freeze` may take 30 s. */
private const val FREEZE_LIMIT_S = 60L

internal class GiverAnswer(
    val state: String,
    val epoch: Long,
    val reasons: List<String>,
    val ok: Boolean,
    val refusal: String,
    val manifestSha256: String,
    val manifestSize: Long,
)

internal sealed interface GiverReply {
    class Answer(val answer: GiverAnswer) : GiverReply

    /** Not installed. */
    data object Gone : GiverReply

    /** Installed, but older than the first Opagent that can hand over. */
    data object Old : GiverReply

    /** Not signed by the pinned certificate, or the authority belongs to someone else. */
    data object Wrong : GiverReply

    /** Turned off on this phone. */
    data object Disabled : GiverReply

    /** Installed and the right one, but no answer: dead or too slow. */
    data object Dead : GiverReply
}

/**
 * Lifeblood's calls to Opagent (wire format 1). Who is asked is checked before every call and file; the
 * provider client is unstable, so that Android doesn't end this process with Opagent's. Blocking: never on main.
 */
internal class GiverClient(context: Context) {
    private val app = context.applicationContext

    /** Null when the right Opagent is there to be asked. */
    fun refusedBy(): GiverReply? = try {
        val packages = app.packageManager
        val info = packages.getPackageInfo(OPAGENT_PACKAGE, 0)
        val version = info.longVersionCode
        val cert = GIVER_CERT.chunked(2).map { it.toInt(16).toByte() }.toByteArray()
        when {
            !packages.hasSigningCertificate(OPAGENT_PACKAGE, cert, PackageManager.CERT_INPUT_SHA256) -> GiverReply.Wrong
            version < GIVER_MIN_VERSION -> GiverReply.Old
            info.applicationInfo?.enabled == false -> GiverReply.Disabled
            else -> when (packages.resolveContentProvider(AUTHORITY, 0)?.packageName) {
                OPAGENT_PACKAGE -> null
                null -> GiverReply.Dead
                else -> GiverReply.Wrong
            }
        }
    } catch (_: PackageManager.NameNotFoundException) {
        GiverReply.Gone
    } catch (_: Exception) {
        GiverReply.Dead
    }

    fun call(method: String, epoch: Long = 0L): GiverReply {
        refusedBy()?.let { return it }
        val extras = Bundle().apply {
            putInt("v", 1)
            putLong("epoch", epoch)
        }
        val bundle = limited(if (method == "freeze") FREEZE_LIMIT_S else CALL_LIMIT_S) {
            withProvider { it.call(AUTHORITY, method, null, extras) }
        } ?: return GiverReply.Dead
        return runCatching {
            GiverReply.Answer(
                GiverAnswer(
                    state = bundle.getString("state").orEmpty(),
                    epoch = bundle.getLong("epoch"),
                    reasons = bundle.getStringArray("reasons")?.toList().orEmpty(),
                    ok = bundle.getString("result") == "ok",
                    refusal = bundle.getString("refusal").orEmpty(),
                    manifestSha256 = bundle.getString("manifest_sha256").orEmpty(),
                    // An Int or a Long, as the giver put it.
                    manifestSize = @Suppress("DEPRECATION") (bundle.get("manifest_size") as? Number)?.toLong() ?: -1L,
                ),
            )
        }.getOrDefault(GiverReply.Dead)
    }

    /** One item of the frozen snapshot, or null when it can't be had. */
    fun open(epoch: Long, name: String): ParcelFileDescriptor? {
        if (refusedBy() != null) return null
        val uri = Uri.Builder().scheme("content").authority(AUTHORITY)
            .appendPath(epoch.toString())
            .apply { name.split('/').forEach { appendPath(it) } }
            .build()
        return limited(CALL_LIMIT_S) { withProvider { it.openFile(uri, "r") } }
    }

    private fun <T> withProvider(block: (ContentProviderClient) -> T): T? {
        val client = app.contentResolver.acquireUnstableContentProviderClient(AUTHORITY) ?: return null
        return try {
            block(client)
        } finally {
            client.close()
        }
    }

    /** A binder call can't be interrupted: it is left behind on its own thread when it takes too long. */
    private fun <T> limited(seconds: Long, block: () -> T?): T? {
        val result = CompletableFuture<T?>()
        Thread({
            val value = runCatching(block).getOrNull()
            // Too late for the caller: a descriptor nobody will read is closed here.
            if (!result.complete(value)) runCatching { (value as? Closeable)?.close() }
        }, "handover-call").apply { isDaemon = true }.start()
        return runCatching { result.get(seconds, TimeUnit.SECONDS) }
            // Either this ends the wait for good, or the value got in first and is taken.
            .getOrElse { if (result.complete(null)) null else result.getNow(null) }
    }
}
