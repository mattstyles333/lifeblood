package com.folio.launcher.notify

import android.Manifest
import android.app.Notification
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import com.folio.launcher.FolioApp
import com.folio.launcher.MainActivity
import com.folio.launcher.routine.RoutineDay
import java.time.Instant
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/** The hub's `notify` outbox items: validated, posted on a role's sound channel, never logged. */
internal object HubNotices {
    const val KIND = "notify"
    const val NOTIFICATION_ID = 1
    private const val TIMEOUT_MS = 12 * 60 * 60 * 1000L
    private val CHANNELS = setOf("routine", "gym", "agent")

    internal data class Notice(
        val title: String,
        val text: String,
        val channel: String?,
        val action: String?,
        val sound: String?,
    )

    fun tag(outboxId: String) = "hub:$outboxId"

    fun parse(payload: JsonObject?): Notice? {
        if (payload == null) return null
        val title = (payload["title"] as? JsonPrimitive)?.takeIf { it.isString }?.content
        if (title == null || title.length !in 1..60) return null
        val text = when (val raw = payload["text"]) {
            null, JsonNull -> ""
            is JsonPrimitive -> if (raw.isString && raw.content.length <= 160) raw.content else return null
            else -> return null
        }
        var invalid = false
        fun optional(key: String): String? {
            val value = payload[key]
            if (value == null || value is JsonNull) return null
            val primitive = value as? JsonPrimitive
            if (primitive == null || !primitive.isString) {
                invalid = true
                return null
            }
            return primitive.content
        }
        val channel = optional("channel")
        val action = optional("action")
        val sound = optional("sound")
        if (invalid) return null
        if (channel != null && channel !in CHANNELS) return null
        return Notice(title, text, channel, action?.takeIf { it.isNotEmpty() }, sound?.takeIf { it.isNotEmpty() })
    }

    fun post(
        context: Context,
        outboxId: String,
        title: String,
        text: String,
        channel: String?,
        action: String?,
        sound: String?,
        /** What a tap opens instead of Opagent. */
        view: Intent? = null,
    ): Boolean {
        SoundChannels.ensure(context)
        val role = SoundRole.fromWire(sound) ?: SoundRole.forChannel(channel)
        if (!SoundChannels.enabled(context, role)) return false
        if (Build.VERSION.SDK_INT >= 33 &&
            context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) return false
        val requestCode = outboxId.hashCode()
        val open = NoticeOnce.mark(Intent(context, MainActivity::class.java).putExtra("hub_action", action.orEmpty()))
        val content = PendingIntent.getActivity(
            context, requestCode, view ?: open,
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )
        val builder = Notification.Builder(context, SoundChannels.now(context, SoundChannels.id(role)))
            .setSmallIcon(android.R.drawable.ic_popup_reminder)
            .setContentTitle(title)
            .setContentIntent(content)
            .setAutoCancel(true)
            .setTimeoutAfter(TIMEOUT_MS)
        if (text.isNotEmpty()) builder.setContentText(text).setStyle(Notification.BigTextStyle().bigText(text))
        if (action != null && action.startsWith("check:")) {
            val item = action.removePrefix("check:")
            if (item.isNotEmpty()) {
                val app = context.applicationContext as FolioApp
                val date = RoutineDay.current(Instant.now(), app.hubConfig.state.value).date.toString()
                val done = Intent(context, NoticeReceiver::class.java)
                    .setAction(NoticeReceiver.ACTION_DONE)
                    .putExtra("id", outboxId)
                    .putExtra("item", item)
                    .putExtra("date", date)
                val pending = PendingIntent.getBroadcast(
                    context, requestCode, done,
                    PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
                )
                builder.addAction(Notification.Action.Builder(null, "Done", pending).build())
            }
        }
        return try {
            context.getSystemService(NotificationManager::class.java)
                .notify(tag(outboxId), NOTIFICATION_ID, builder.build())
            true
        } catch (_: SecurityException) {
            false
        }
    }
}
