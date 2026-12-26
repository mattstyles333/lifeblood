package com.folio.launcher.push

import com.folio.launcher.handover.Handover
import com.folio.launcher.FolioApp
import com.folio.launcher.hub.HubScheduler
import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage

/**
 * FCM push wake only. The hub sends data `{"t":"sync"}` with no notification payload; a sync
 * message asks for one expedited hub sync now. Never posts a notification and never logs the
 * message contents. A refreshed token is stored in [PushSetup] and sent with the next sync.
 */
class WakeService : FirebaseMessagingService() {
    override fun onMessageReceived(message: RemoteMessage) {
        if (message.data["t"] == "sync" && Handover.mayWork()) {
            runCatching { HubScheduler.enqueueWake(applicationContext, "push") }
        }
    }

    @Suppress("DEPRECATION", "OVERRIDE_DEPRECATION")
    override fun onNewToken(token: String) {
        val app = applicationContext as? FolioApp ?: return
        runCatching { app.pushOrNull?.onNewToken(token) }
    }
}
