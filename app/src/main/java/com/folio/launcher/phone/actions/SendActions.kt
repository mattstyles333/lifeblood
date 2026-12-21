package com.folio.launcher.phone.actions

import android.Manifest
import android.app.Activity
import android.app.RemoteInput
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.telephony.SmsManager
import com.folio.launcher.data.FolioSessionListener
import com.folio.launcher.phone.NotificationsTool
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/**
 * Reply to a notification through its own RemoteInput reply action. A send action: it runs only
 * after the owner taps Send on the approval notification, which shows the recipient and exact text.
 */
internal object NotificationReplyAction : PhoneAction {
    override val id = "notification_reply"
    override val kind = ActionKind.Send
    override val module = ActionModule.Core

    override fun needs(context: Context): List<String> = buildList {
        if (!Needs.hasNotificationListener(context)) add(Needs.NOTIFICATION_LISTENER)
        Needs.postNotificationsMissing(context)?.let { add(it) }
    }

    override fun argsOk(context: Context, args: JsonObject): Boolean {
        val key = args.stringArg("key") ?: return false
        val text = args.stringArg("text") ?: return false
        return key.isNotBlank() && key.length <= 600 && text.isNotBlank() && text.length <= 2000
    }

    override fun approval(context: Context, args: JsonObject): ApprovalContent? {
        val key = args.stringArg("key") ?: return null
        val text = args.stringArg("text") ?: return null
        val recipient = NotificationsTool(context).replyRecipient(key) ?: "Notification"
        return ApprovalContent(recipient, text)
    }

    override suspend fun run(context: Context, args: JsonObject): ActionResult = withContext(Dispatchers.IO) {
        val key = args.stringArg("key") ?: return@withContext ActionResult.error("bad_args")
        val text = args.stringArg("text") ?: return@withContext ActionResult.error("bad_args")
        val sbn = FolioSessionListener.activeNotificationsSnapshot()
            ?.firstOrNull { it.key == key }
            ?: return@withContext ActionResult.error("failed:not_found")
        val notification = sbn.notification
            ?: return@withContext ActionResult.error("failed:not_found")
        for (action in notification.actions.orEmpty()) {
            val inputs = action.remoteInputs ?: continue
            val input = inputs.firstOrNull { it.allowFreeFormInput } ?: inputs.firstOrNull() ?: continue
            val pending = action.actionIntent ?: continue
            val resultIntent = Intent()
            val results = Bundle().apply { putCharSequence(input.resultKey, text) }
            RemoteInput.addResultsToIntent(inputs, resultIntent, results)
            RemoteInput.setResultsSource(resultIntent, RemoteInput.SOURCE_FREE_FORM_INPUT)
            val sent = runCatching { pending.send(context, 0, resultIntent) }.isSuccess
            if (!sent) return@withContext ActionResult.error("failed:reply")
            return@withContext ActionResult.ok(buildJsonObject { put("sent", true) })
        }
        ActionResult.error("failed:no_reply")
    }
}

/**
 * Send an SMS to a number or a contact name. A send action: only the owner's tap on the approval
 * notification runs it, and the approval shows the resolved name and number plus the exact text.
 * Long text goes through `sendMultipartTextMessage`. Never logs the recipient or text.
 */
internal object SmsSendAction : PhoneAction {
    override val id = "sms_send"
    override val kind = ActionKind.Send
    override val module = ActionModule.Core

    override fun needs(context: Context): List<String> = buildList {
        Needs.missing(context, Manifest.permission.SEND_SMS)?.let(::add)
        Needs.postNotificationsMissing(context)?.let(::add)
    }

    override fun argsOk(context: Context, args: JsonObject): Boolean {
        val to = args.stringArg("to") ?: return false
        val text = args.stringArg("text") ?: return false
        return to.isNotBlank() && to.length <= 100 && text.isNotBlank() && text.length <= 5000
    }

    override fun prepareApproval(context: Context, args: JsonObject): ApprovalPrep {
        if (!argsOk(context, args)) return ApprovalPrep.Refused("bad_args")
        val to = args.stringArg("to") ?: return ApprovalPrep.Refused("bad_args")
        val text = args.stringArg("text") ?: return ApprovalPrep.Refused("bad_args")
        return when (val resolved = PhoneContacts.resolve(context, to)) {
            is RecipientResolution.Ok -> {
                val recipient = resolved.recipient
                val resolvedArgs = JsonObject(args + mapOf("to" to JsonPrimitive(recipient.number)))
                ApprovalPrep.Ready(
                    resolvedArgs,
                    ApprovalContent(displayRecipient(recipient), text),
                )
            }
            is RecipientResolution.Err -> ApprovalPrep.Refused(resolved.code)
        }
    }

    override suspend fun run(context: Context, args: JsonObject): ActionResult = withContext(Dispatchers.IO) {
        val to = args.stringArg("to")?.trim() ?: return@withContext ActionResult.error("bad_args")
        val text = args.stringArg("text") ?: return@withContext ActionResult.error("bad_args")
        if (!PhoneContacts.looksLikeNumber(to)) return@withContext ActionResult.error("bad_args")
        if (!Needs.granted(context, Manifest.permission.SEND_SMS)) {
            return@withContext ActionResult.error("needs:SEND_SMS")
        }
        val sms = runCatching { context.getSystemService(SmsManager::class.java) }
            .getOrNull()
            ?: runCatching { SmsManager.getDefault() }.getOrNull()
            ?: return@withContext ActionResult.error("failed:sms")
        val parts = ArrayList(runCatching { sms.divideMessage(text) }.getOrNull().orEmpty())
        if (parts.isEmpty()) return@withContext ActionResult.error("failed:sms")
        val sent = runCatching {
            if (parts.size > 1) {
                sms.sendMultipartTextMessage(to, null, parts, null, null)
            } else {
                sms.sendTextMessage(to, null, text, null, null)
            }
        }.isSuccess
        if (!sent) return@withContext ActionResult.error("failed:sms")
        ActionResult.ok(buildJsonObject {
            put("sent", true)
            put("parts", parts.size)
        })
    }
}

/** Start a call to a number or a contact name after the owner taps Send on the approval. */
internal object CallStartAction : PhoneAction {
    override val id = "call_start"
    override val kind = ActionKind.Send
    override val module = ActionModule.Core

    override fun needs(context: Context): List<String> = buildList {
        Needs.missing(context, Manifest.permission.CALL_PHONE)?.let(::add)
        Needs.postNotificationsMissing(context)?.let(::add)
    }

    override fun argsOk(context: Context, args: JsonObject): Boolean {
        val to = args.stringArg("to") ?: return false
        return to.isNotBlank() && to.length <= 100
    }

    override fun prepareApproval(context: Context, args: JsonObject): ApprovalPrep {
        if (!argsOk(context, args)) return ApprovalPrep.Refused("bad_args")
        val to = args.stringArg("to") ?: return ApprovalPrep.Refused("bad_args")
        return when (val resolved = PhoneContacts.resolve(context, to)) {
            is RecipientResolution.Ok -> {
                val recipient = resolved.recipient
                val resolvedArgs = JsonObject(args + mapOf("to" to JsonPrimitive(recipient.number)))
                val display = displayRecipient(recipient)
                ApprovalPrep.Ready(resolvedArgs, ApprovalContent(display, "Call $display"))
            }
            is RecipientResolution.Err -> ApprovalPrep.Refused(resolved.code)
        }
    }

    override suspend fun run(context: Context, args: JsonObject): ActionResult {
        val to = args.stringArg("to")?.trim() ?: return ActionResult.error("bad_args")
        if (!PhoneContacts.looksLikeNumber(to)) return ActionResult.error("bad_args")
        if (!Needs.granted(context, Manifest.permission.CALL_PHONE)) {
            return ActionResult.error("needs:CALL_PHONE")
        }
        val intent = Intent(Intent.ACTION_CALL, Uri.fromParts("tel", to, null))
        if (context !is Activity) intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        return withContext(Dispatchers.Main.immediate) {
            try {
                context.startActivity(intent)
                ActionResult.ok(buildJsonObject { put("called", true) })
            } catch (_: ActivityNotFoundException) {
                ActionResult.error("failed:dialer")
            } catch (_: SecurityException) {
                ActionResult.error("needs:CALL_PHONE")
            }
        }
    }
}

private fun displayRecipient(recipient: ResolvedRecipient): String =
    if (recipient.name != null) "${recipient.name} · ${recipient.number}" else recipient.number
