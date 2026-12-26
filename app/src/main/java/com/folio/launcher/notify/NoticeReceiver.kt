package com.folio.launcher.notify

import com.folio.launcher.handover.Handover
import android.app.NotificationManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import com.folio.launcher.FolioApp
import com.folio.launcher.routine.RoutineDay
import java.time.Instant

/** A hub notification's Done button: ticks today's routine item, then clears the notification. */
class NoticeReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val app = context.applicationContext as FolioApp
        if (app.safeMode || intent.action != ACTION_DONE) return
        if (!Handover.mayWork()) return Handover.say()
        val outboxId = intent.getStringExtra("id") ?: return
        val item = intent.getStringExtra("item")
        val date = intent.getStringExtra("date")
        val config = app.hubConfig.state.value
        if (item != null && date != null && config != null) {
            val atMs = System.currentTimeMillis()
            val day = RoutineDay.current(Instant.ofEpochMilli(atMs), config).date
            if (date == day.toString()) app.routine.tick(item, atMs = atMs, expected = day)
        }
        runCatching {
            context.getSystemService(NotificationManager::class.java)
                .cancel(HubNotices.tag(outboxId), HubNotices.NOTIFICATION_ID)
        }
    }

    companion object {
        const val ACTION_DONE = "com.folio.launcher.notify.DONE"
    }
}
