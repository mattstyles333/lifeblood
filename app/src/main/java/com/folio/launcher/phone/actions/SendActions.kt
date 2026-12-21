package com.folio.launcher.phone.actions

import android.app.RemoteInput
import android.content.Context
import android.content.Intent
import android.os.Bundle
import com.folio.launcher.data.FolioSessionListener
import com.folio.launcher.phone.NotificationsTool
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.JsonObject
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
