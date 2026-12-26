package com.folio.launcher.handover.take

import com.folio.launcher.notify.SoundChannels
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import com.folio.launcher.MainActivity

/** Up while a move in either direction isn't finished. */
internal object TakeNotice {
    private const val CHANNEL = "handover"
    private const val TAG = "handover_take"
    private const val ID = 4

    fun show(context: Context, title: String) {
        runCatching {
            val manager = context.getSystemService(NotificationManager::class.java) ?: return
            manager.createNotificationChannel(
                NotificationChannel(CHANNEL, "Hand-over", NotificationManager.IMPORTANCE_DEFAULT),
            )
            val open = PendingIntent.getActivity(
                context, 0, Intent(context, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE,
            )
            manager.notify(
                TAG, ID,
                Notification.Builder(context, SoundChannels.now(context, CHANNEL))
                    .setSmallIcon(android.R.drawable.ic_popup_reminder)
                    .setContentTitle(title)
                    .setContentText("Open Lifeblood to see it. It carries on by itself.")
                    .setContentIntent(open)
                    .setOngoing(true)
                    .setOnlyAlertOnce(true)
                    .build(),
            )
        }
    }

    fun clear(context: Context) {
        runCatching { context.getSystemService(NotificationManager::class.java)?.cancel(TAG, ID) }
    }
}
