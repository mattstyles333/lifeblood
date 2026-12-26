package com.folio.launcher.notify

import android.Manifest
import android.app.Notification
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import com.folio.launcher.MainActivity
import com.folio.launcher.phone.actions.ApprovalContent
import com.folio.launcher.phone.actions.PhoneAction
import java.io.File
import java.io.FileOutputStream
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.security.SecureRandom
import kotlinx.serialization.json.JsonObject

/**
 * Send approvals (contract v2.3): one notification per outbox id showing the recipient and the
 * exact text or command, with Send and Cancel both opened through `PendingIntent.getActivity`
 * into the no-UI [ApprovalActivity]. Each approval carries a random nonce kept in a small file
 * keyed by outbox id and cleared on finish. Recipient, text and command live only in the
 * PendingIntent extras and the posted notification — never in the receipts file and never logged.
 */
internal object Approvals {
    const val NOTIFICATION_ID = 2
    const val EXTRA_OUTBOX_ID = "outbox_id"
    const val EXTRA_NONCE = "nonce"
    const val EXTRA_DECISION = "decision"
    const val EXTRA_EXPIRES_MS = "expires_ms"
    const val EXTRA_ACTION = "action"
    const val EXTRA_ARGS = "args"

    const val DECISION_SEND = "send"
    const val DECISION_CANCEL = "cancel"

    private const val FILE = "hub_approvals.json"
    private const val ACTION_SEND = "com.folio.launcher.notify.APPROVAL_SEND"
    private const val ACTION_CANCEL = "com.folio.launcher.notify.APPROVAL_CANCEL"
    private val random = SecureRandom()
    private val lock = Any()

    fun tag(outboxId: String): String = "approval:$outboxId"

    fun isShowing(context: Context, outboxId: String): Boolean = runCatching {
        val manager = context.getSystemService(NotificationManager::class.java) ?: return false
        manager.activeNotifications.any { it.tag == tag(outboxId) && it.id == NOTIFICATION_ID }
    }.getOrDefault(false)

    /** True while any Opagent send-approval notification is currently posted. */
    fun anyShowing(context: Context): Boolean = runCatching {
        val manager = context.getSystemService(NotificationManager::class.java) ?: return false
        manager.activeNotifications.any { it.tag?.startsWith("approval:") == true && it.id == NOTIFICATION_ID }
    }.getOrDefault(false)

    /** Posts (or re-posts) one approval notification; false when notifications are unavailable. */
    fun post(
        context: Context,
        outboxId: String,
        action: PhoneAction,
        args: JsonObject,
        content: ApprovalContent,
        expiresMs: Long,
        replay: Boolean = false,
    ): Boolean {
        SoundChannels.ensure(context)
        if (!SoundChannels.enabled(context, SoundRole.AgentNeedsYou)) return false
        if (Build.VERSION.SDK_INT >= 33 &&
            context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            return false
        }
        val nonce = randomNonce()
        storeNonce(context, outboxId, nonce)
        val argsJson = args.toString()
        val sendIntent = approvalIntent(context, outboxId, nonce, DECISION_SEND, expiresMs, action.id, argsJson)
            .setAction(ACTION_SEND)
        val cancelIntent = approvalIntent(context, outboxId, nonce, DECISION_CANCEL, expiresMs, action.id, argsJson)
            .setAction(ACTION_CANCEL)
        val send = PendingIntent.getActivity(
            context,
            requestCode(DECISION_SEND, outboxId),
            sendIntent,
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )
        val cancel = PendingIntent.getActivity(
            context,
            requestCode(DECISION_CANCEL, outboxId),
            cancelIntent,
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )
        val open = PendingIntent.getActivity(
            context,
            outboxId.hashCode(),
            Intent(context, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )
        val channel = SoundChannels.now(context, SoundChannels.id(SoundRole.AgentNeedsYou), replay)
        val notification = Notification.Builder(context, channel)
            .setSmallIcon(android.R.drawable.ic_popup_reminder)
            .setContentTitle("Send to: ${content.recipient}")
            .setContentText(content.text)
            .setStyle(Notification.BigTextStyle().bigText(content.text))
            .setContentIntent(open)
            .setAutoCancel(true)
            .setTimeoutAfter((expiresMs - System.currentTimeMillis()).coerceAtLeast(1L))
            .addAction(Notification.Action.Builder(null, "Send", send).build())
            .addAction(Notification.Action.Builder(null, "Cancel", cancel).build())
            .build()
        return try {
            context.getSystemService(NotificationManager::class.java)
                .notify(tag(outboxId), NOTIFICATION_ID, notification)
            true
        } catch (_: SecurityException) {
            clear(context, outboxId)
            false
        }
    }

    /** True when [nonce] is the stored nonce for [outboxId]. */
    fun checkNonce(context: Context, outboxId: String, nonce: String): Boolean = synchronized(lock) {
        readNonces(context)[outboxId] == nonce
    }

    /** Every waiting approval, for a hand-over's stop; the receipts stay. */
    fun clearAll(context: Context) {
        val ids = synchronized(lock) { readNonces(context).keys.toList() }
        for (id in ids) clear(context, id)
        runCatching {
            val manager = context.getSystemService(NotificationManager::class.java) ?: return
            manager.activeNotifications.filter { it.tag?.startsWith("approval:") == true }
                .forEach { manager.cancel(it.tag, it.id) }
        }
    }

    /** Clears the nonce for [outboxId] and cancels its approval notification. */
    fun clear(context: Context, outboxId: String) {
        synchronized(lock) {
            val nonces = readNonces(context)
            if (nonces.remove(outboxId) != null) writeNonces(context, nonces)
        }
        runCatching {
            context.getSystemService(NotificationManager::class.java)
                .cancel(tag(outboxId), NOTIFICATION_ID)
        }
    }

    private fun approvalIntent(
        context: Context,
        outboxId: String,
        nonce: String,
        decision: String,
        expiresMs: Long,
        actionId: String,
        argsJson: String,
    ): Intent {
        val data = Uri.Builder()
            .scheme("folio")
            .authority("approval")
            .appendPath(decision)
            .appendPath(outboxId)
            .build()
        return Intent(context, ApprovalActivity::class.java)
            .setData(data)
            .putExtra(EXTRA_OUTBOX_ID, outboxId)
            .putExtra(EXTRA_NONCE, nonce)
            .putExtra(EXTRA_DECISION, decision)
            .putExtra(EXTRA_EXPIRES_MS, expiresMs)
            .putExtra(EXTRA_ACTION, actionId)
            .putExtra(EXTRA_ARGS, argsJson)
    }

    private fun requestCode(decision: String, outboxId: String): Int = ("$decision:$outboxId").hashCode()

    private fun randomNonce(): String {
        val bytes = ByteArray(16)
        random.nextBytes(bytes)
        return bytes.joinToString("") { "%02x".format(it) }
    }

    private fun nonceFile(context: Context) = File(context.applicationContext.filesDir, FILE)

    private fun readNonces(context: Context): MutableMap<String, String> {
        val file = nonceFile(context)
        if (Files.notExists(file.toPath())) return linkedMapOf()
        return runCatching {
            val root = org.json.JSONObject(file.readText())
            val map = linkedMapOf<String, String>()
            val keys = root.keys()
            while (keys.hasNext()) {
                val key = keys.next()
                map[key] = root.optString(key)
            }
            map
        }.getOrDefault(linkedMapOf())
    }

    private fun storeNonce(context: Context, outboxId: String, nonce: String) = synchronized(lock) {
        val nonces = readNonces(context)
        nonces[outboxId] = nonce
        writeNonces(context, nonces)
    }

    private fun writeNonces(context: Context, nonces: Map<String, String>) {
        val file = nonceFile(context)
        val temp = File(file.parentFile, "${file.name}.tmp")
        val root = org.json.JSONObject()
        for ((key, value) in nonces) root.put(key, value)
        FileOutputStream(temp).use {
            it.write(root.toString().encodeToByteArray())
            it.fd.sync()
        }
        runCatching { Files.move(temp.toPath(), file.toPath(), StandardCopyOption.ATOMIC_MOVE) }
            .recoverCatching { Files.move(temp.toPath(), file.toPath(), StandardCopyOption.REPLACE_EXISTING) }
    }
}
