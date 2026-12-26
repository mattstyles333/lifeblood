package com.folio.launcher.handover

import android.content.ContentProvider
import android.content.ContentValues
import android.content.pm.PackageManager
import android.database.Cursor
import android.net.Uri
import android.os.Binder
import android.os.Bundle
import android.os.ParcelFileDescriptor
import android.os.Process
import android.os.UserHandle
import com.folio.launcher.BuildConfig
import com.folio.launcher.FolioApp
import com.folio.launcher.hub.HubScheduler
import java.io.File
import java.io.FileNotFoundException
import java.io.FileOutputStream
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.concurrent.thread
import kotlin.coroutines.cancellation.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeoutOrNull

/** SHA-256 of Lifeblood's signing certificate (public). */
private const val TAKER_CERT = "61F04A429059842C72376DC5DA221AA10D6CA3218CD68F053320EFC5572E15AD"
private const val VERSION = 1
private const val FREEZE_LIMIT_MS = 30_000L
private const val ASK_LIMIT_MS = 5_000L

/**
 * Opagent's giving side of the hand-over (wire format version 1), and Opagent's only: the manifest
 * turns it off, under another authority, in any other application id. Exported, so every entry
 * first checks that the caller is Lifeblood. Runs on binder threads. Nothing here is logged.
 */
class HandoverProvider : ContentProvider() {
    private val freezing = AtomicBoolean(false)
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    override fun onCreate(): Boolean = true

    override fun call(method: String, arg: String?, extras: Bundle?): Bundle {
        val app = requireTaker()
        if (extras?.getInt("v", 0) != VERSION) return answer(app, "version")
        val epoch = extras.getLong("epoch", 0L)
        if (!app.ready) {
            return answer(app, "busy".takeIf { method != "state" }, listOf("busy"))
        }
        if (method == "state") {
            Handover.apply(HandoverEvent.Call(epoch))
            return answer(app, null, limited { reasonsNow(app) } ?: listOf("busy"))
        }
        if (method !in setOf("freeze", "commit", "release", "unfreeze")) return answer(app, "version")
        if (app.safeMode && method != "release") return answer(app, "safe_mode", listOf("safe_mode"))
        if (epoch <= 0L) return answer(app, HandoverRefusal.WRONG_EPOCH.name)
        return when (method) {
            "freeze" -> freeze(app, epoch)
            "commit" -> commit(app, epoch)
            "release" -> finish(app, Handover.apply(HandoverEvent.Release(epoch)))
            else -> unfreeze(app, epoch)
        }
    }

    private fun finish(app: FolioApp, outcome: HandoverOutcome): Bundle = when (outcome) {
        is HandoverOutcome.Done -> {
            HandoverSnapshot.sweep(app)
            answer(app, null)
        }
        is HandoverOutcome.Refused -> answer(app, outcome.reason.name)
    }

    /**
     * A freeze is committed only once its manifest has been returned (saved, so this process may
     * have died in between); a repeat from `HANDED` with the same epoch is always ok.
     */
    private fun commit(app: FolioApp, epoch: Long): Bundle {
        // Not beside a freeze that is still copying.
        if (!freezing.compareAndSet(false, true)) return answer(app, "busy", listOf("busy"))
        try {
            val record = Handover.record()
            if (record?.state == HandoverState.FROZEN && record.epoch == epoch && Handover.manifestEpoch() != epoch) {
                return answer(app, HandoverRefusal.WRONG_STATE.name)
            }
            return finish(app, Handover.apply(HandoverEvent.Commit(epoch)))
        } finally {
            freezing.set(false)
        }
    }

    /** Ends only the freeze of [epoch]; already working is already so. */
    private fun unfreeze(app: FolioApp, epoch: Long): Bundle {
        val record = Handover.record() ?: return answer(app, HandoverRefusal.UNREADABLE.name)
        return when {
            record.state == HandoverState.ACTIVE -> answer(app, null)
            record.state != HandoverState.FROZEN -> answer(app, HandoverRefusal.WRONG_STATE.name)
            record.epoch != epoch -> answer(app, HandoverRefusal.WRONG_EPOCH.name)
            else -> finish(app, Handover.apply(HandoverEvent.Unfreeze(epoch)))
        }
    }

    private fun freeze(app: FolioApp, epoch: Long): Bundle {
        if (!freezing.compareAndSet(false, true)) return answer(app, "busy", listOf("busy"))
        try {
            // Asked before anything stops: a plain refusal costs Opagent no restart.
            val early = limited { reasonsNow(app) } ?: listOf("busy")
            // So the next try can succeed: the return's first sync is what `busy` waits for.
            if (limited { returnUnsynced(app) } == true) runCatching { HubScheduler.enqueueNow(app, 0L, "unlock") }
            if (Handover.record()?.state == HandoverState.HANDED) return answer(app, "handed", early)
            if (early.isNotEmpty()) return answer(app, early.first(), early)
            // A full phone costs no restart either; the copy checks again.
            if (Handover.record()?.state == HandoverState.ACTIVE && limited { HandoverSnapshot.hasRoom(app) } == false) {
                return answer(app, "space", listOf("space"))
            }
            // An earlier try of this epoch may have returned a manifest; this one hasn't yet.
            if (!Handover.saveManifestEpoch(0L)) return answer(app, HandoverRefusal.NOT_SAVED.name)
            val frozen = Handover.apply(HandoverEvent.Freeze(epoch))
            if (frozen is HandoverOutcome.Refused) return answer(app, frozen.reason.name)
            val job = scope.async { runCatching { prepare(app, epoch) }.getOrElse { Prepared.No("busy") } }
            var prepared = runBlocking { withTimeoutOrNull(FREEZE_LIMIT_MS) { job.await() } } ?: Prepared.No("busy")
            job.cancel()
            // An unfreeze (Stop, the timeout) may have arrived while this ran.
            val still = Handover.apply(HandoverEvent.Call(epoch))
            if (prepared is Prepared.Yes && still is HandoverOutcome.Refused) prepared = Prepared.No(still.reason.name)
            if (prepared is Prepared.Yes && !Handover.saveManifestEpoch(epoch)) prepared = Prepared.No("busy")
            return when (val result = prepared) {
                is Prepared.Yes -> answer(app, null).apply {
                    putString("manifest_sha256", result.manifest.sha256)
                    putLong("manifest_size", result.manifest.size)
                }
                is Prepared.No -> {
                    val record = Handover.record()
                    if (record?.state == HandoverState.FROZEN && record.epoch == epoch) {
                        Handover.apply(HandoverEvent.Unfreeze(epoch))
                    }
                    HandoverSnapshot.sweep(app)
                    answer(app, result.reason, listOf(result.reason))
                }
            }
        } finally {
            freezing.set(false)
        }
    }

    /** [block] on a binder thread, given up on after [ASK_LIMIT_MS] even while it blocks; null then or on a failure. */
    private fun <T> limited(block: suspend () -> T): T? {
        val job = scope.async { runCatching { block() } }
        val result = runBlocking { withTimeoutOrNull(ASK_LIMIT_MS) { job.await() } }
        job.cancel()
        return result?.getOrNull()
    }

    private sealed interface Prepared {
        data class Yes(val manifest: HandoverSnapshot.Item) : Prepared
        data class No(val reason: String) : Prepared
    }

    /** With the work locks held: reasons again, everything to disk, the copy, then the stop. */
    private suspend fun prepare(app: FolioApp, epoch: Long): Prepared = holdingWorkLocks<Prepared>(app) {
        // An unfreeze or the timeout may have landed while the locks were waited for.
        fun frozen() = Handover.apply(HandoverEvent.Call(epoch)) is HandoverOutcome.Done
        val late = reasonsNow(app)
        when {
            !frozen() -> Prepared.No("busy")
            late.isNotEmpty() -> Prepared.No(late.first())
            // Reminders on screen go back to unposted first, so the copy has them as still to show;
            // the flush saves that. An unfreeze posts them here again.
            !run { app.routineOrNull?.replan(); HandoverSnapshot.flush(app) } -> Prepared.No("busy")
            else -> {
                val manifest = HandoverSnapshot.take(app, epoch)
                if (manifest == null) {
                    Prepared.No("space")
                } else {
                    currentCoroutineContext().ensureActive()
                    if (!frozen()) {
                        Prepared.No("busy")
                    } else {
                        stopWork(app)
                        Prepared.Yes(manifest)
                    }
                }
            }
        }
    } ?: Prepared.No("busy")

    /**
     * Back from Lifeblood, a hub pair saved and no sync yet: freezing now could run a hub `do`
     * twice. Disconnecting the hub lifts it.
     */
    private suspend fun returnUnsynced(app: FolioApp): Boolean {
        if (app.safeMode || !Handover.returnPending()) return false
        val prefs = app.prefsStore.data.first()
        return prefs.hubAddress.isNotEmpty() && prefs.hubToken.isNotEmpty()
    }

    private suspend fun reasonsNow(app: FolioApp): List<String> {
        if (app.safeMode) return listOf("safe_mode")
        val reasons = try {
            HandoverSnapshot.reasons(app) + if (returnUnsynced(app)) listOf("busy") else emptyList()
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            listOf("busy")
        }.let { if (Handover.restarting) it + "busy" else it }
        return if (Handover.record()?.state == HandoverState.HANDED) reasons + "handed" else reasons
    }

    private fun answer(app: FolioApp, refusal: String?, reasons: List<String> = emptyList()): Bundle {
        val record = Handover.record()
        return Bundle().apply {
            putInt("v", VERSION)
            putInt("version_code", BuildConfig.VERSION_CODE)
            putString("state", record?.state?.name ?: "UNREADABLE")
            putLong("epoch", record?.epoch ?: 0L)
            putLong("released_epoch", record?.releasedEpoch ?: 0L)
            putStringArray("reasons", reasons.toTypedArray())
            putString("result", if (refusal == null) "ok" else "refused")
            if (refusal != null) putString("refusal", refusal)
        }
    }

    /** A read-only pipe of one manifest item of the current epoch, only while frozen. */
    override fun openFile(uri: Uri, mode: String): ParcelFileDescriptor {
        val app = requireTaker()
        val path = uri.pathSegments
        val epoch = path.firstOrNull()?.toLongOrNull()
        if (mode != "r" || !app.ready || app.safeMode || epoch == null) throw FileNotFoundException()
        // Counts as a call, and is refused unless frozen with this epoch.
        if (Handover.apply(HandoverEvent.Call(epoch)) !is HandoverOutcome.Done) throw FileNotFoundException()
        val file: File = HandoverSnapshot.item(app, epoch, path.drop(1).joinToString("/"))
            ?: throw FileNotFoundException()
        val (read, write) = ParcelFileDescriptor.createReliablePipe()
        thread(name = "handover-item", isDaemon = true) {
            try {
                FileOutputStream(write.fileDescriptor).use { out -> file.inputStream().use { it.copyTo(out) } }
                write.close()
            } catch (_: Exception) {
                runCatching { write.closeWithError("copy failed") }
            }
            Handover.apply(HandoverEvent.Call(epoch))
        }
        return read
    }

    override fun query(
        uri: Uri,
        projection: Array<out String>?,
        selection: String?,
        selectionArgs: Array<out String>?,
        sortOrder: String?,
    ): Cursor? {
        requireTaker()
        return null
    }

    override fun insert(uri: Uri, values: ContentValues?): Uri? {
        requireTaker()
        return null
    }

    override fun update(uri: Uri, values: ContentValues?, selection: String?, selectionArgs: Array<out String>?): Int {
        requireTaker()
        return 0
    }

    override fun delete(uri: Uri, selection: String?, selectionArgs: Array<out String>?): Int {
        requireTaker()
        return 0
    }

    override fun getType(uri: Uri): String? {
        requireTaker()
        return null
    }

    /**
     * The caller is Lifeblood: same user, that uid's one package, the pinned certificate. Anything
     * else gets a [SecurityException] that says nothing.
     */
    private fun requireTaker(): FolioApp {
        val app = context?.applicationContext as? FolioApp ?: throw SecurityException()
        val uid = Binder.getCallingUid()
        val manager = app.packageManager
        val cert = TAKER_CERT.chunked(2).map { it.toInt(16).toByte() }.toByteArray()
        val allowed = app.packageName == OPAGENT_PACKAGE &&
            UserHandle.getUserHandleForUid(uid) == Process.myUserHandle() &&
            manager.getPackagesForUid(uid)?.toList() == listOf(LIFEBLOOD_PACKAGE) &&
            manager.hasSigningCertificate(uid, cert, PackageManager.CERT_INPUT_SHA256)
        if (!allowed) throw SecurityException()
        return app
    }
}
