package com.folio.launcher.handover

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import com.folio.launcher.MainActivity

/** Handed over (or unreadable) with the other app gone: nothing works until the owner takes over. */
internal object HandoverNotice {
    private const val CHANNEL = "handover"
    private const val TAG = "handover"
    private const val ID = 3

    fun update(context: Context, show: Boolean) {
        runCatching {
            val manager = context.getSystemService(NotificationManager::class.java) ?: return
            if (!show) return manager.cancel(TAG, ID)
            manager.createNotificationChannel(
                NotificationChannel(CHANNEL, "Hand-over", NotificationManager.IMPORTANCE_DEFAULT),
            )
            val open = PendingIntent.getActivity(
                context, 0, Intent(context, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE,
            )
            manager.notify(
                TAG, ID,
                Notification.Builder(context, CHANNEL)
                    .setSmallIcon(android.R.drawable.ic_popup_reminder)
                    .setContentTitle("Lifeblood is gone · nothing is running")
                    .setContentText("Open Opagent and choose Take over again.")
                    .setContentIntent(open)
                    .setOnlyAlertOnce(true)
                    .build(),
            )
        }
    }
}
