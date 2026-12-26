package com.folio.launcher.notify

import android.app.NotificationChannel
import android.app.NotificationChannelGroup
import android.app.NotificationManager
import android.content.ContentResolver
import android.content.Context
import android.media.AudioAttributes
import android.net.Uri
import com.folio.launcher.BuildConfig

object SoundChannels {
    private const val GROUP = "sounds"

    fun id(role: SoundRole): String = "snd_${role.wire}_v$SOUND_SET_VERSION"

    fun enabled(context: Context, role: SoundRole): Boolean {
        val manager = context.getSystemService(NotificationManager::class.java)
        val channel = manager.getNotificationChannel(id(role)) ?: return false
        return manager.areNotificationsEnabled() && channel.importance != NotificationManager.IMPORTANCE_NONE &&
            manager.getNotificationChannelGroup(GROUP)?.isBlocked != true
    }

    @Synchronized
    fun ensure(context: Context) {
        val manager = context.getSystemService(NotificationManager::class.java)
        manager.createNotificationChannelGroup(NotificationChannelGroup(GROUP, "Sounds"))
        val audio = AudioAttributes.Builder()
            .setUsage(AudioAttributes.USAGE_NOTIFICATION)
            .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
            .build()
        val channels = SoundRole.entries.map { role ->
            NotificationChannel(id(role), "${BuildConfig.APP_NAME} · ${role.label}", role.importance).apply {
                group = GROUP
                setSound(Uri.parse("${ContentResolver.SCHEME_ANDROID_RESOURCE}://${context.packageName}/${role.raw}"), audio)
                enableVibration(true)
            }
        }
        manager.createNotificationChannels(channels)
        val current = channels.map { it.id }.toSet()
        for (channel in manager.notificationChannels) {
            if (channel.id.startsWith("snd_") && channel.id !in current) {
                manager.deleteNotificationChannel(channel.id)
            }
        }
        // Android cancels all outstanding reminders on deletion, including old bare tags.
        manager.deleteNotificationChannel("routine")
    }
}
