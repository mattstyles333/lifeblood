package com.folio.launcher.hub

import com.folio.launcher.handover.Handover
import android.content.Context
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.OneTimeWorkRequest
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.OutOfQuotaPolicy
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import androidx.work.workDataOf
import com.folio.launcher.FolioApp
import com.folio.launcher.telemetry.Telemetry
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/**
 * WorkManager scheduling for the hub link: one unique periodic `hub-sync` every 30 minutes (and
 * `hub-sync-charging` every 15 while charging) with a connected-network constraint and exponential
 * backoff from 30 s, plus one unique one-shot `hub-sync-now` — expedited when Opagent comes to the
 * front, delayed 10 s after a line is tapped or dismissed — and `hub-sync-events`, delayed 2 minutes
 * so a burst of phone events is one sync. No foreground service.
 */
internal object HubScheduler {
    const val WORK_PERIODIC = "hub-sync"
    const val WORK_CHARGING = "hub-sync-charging"
    const val WORK_NOW = "hub-sync-now"
    const val WORK_EVENTS = "hub-sync-events"
    const val KEY_TRIGGER = "trigger"
    const val KEY_EVENTS = "events"
    const val INTERVAL_MS = 30L * 60 * 1000
    const val CHARGING_INTERVAL_MS = 15L * 60 * 1000
    const val EVENTS_DELAY_MS = 2L * 60 * 1000
    const val BACKOFF_MS = 30_000L

    /** Triggers that must never cancel a sync in flight (push wake, future `ack`). */
    private val WAKE_TRIGGERS = setOf("push", "ack")
    private val wakeLock = Any()
    private var wakeDirty = false
    private var wakeTrigger = "push"
    /** A `hub-sync-events` is enqueued and has not started: it takes new events, so no other is appended. */
    private var eventsWaiting = false

    /** Starts or refreshes the background sync; called whenever both address and token are saved. */
    fun configure(context: Context) {
        if (!Handover.mayWork()) return
        periodic(context, WORK_PERIODIC, INTERVAL_MS, charging = false)
        periodic(context, WORK_CHARGING, CHARGING_INTERVAL_MS, charging = true)
    }

    private fun periodic(context: Context, name: String, intervalMs: Long, charging: Boolean) {
        val request = PeriodicWorkRequestBuilder<HubSyncWorker>(intervalMs, TimeUnit.MILLISECONDS)
            .setConstraints(
                Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).setRequiresCharging(charging).build(),
            )
            .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, BACKOFF_MS, TimeUnit.MILLISECONDS)
            .setInputData(workDataOf(KEY_TRIGGER to "periodic"))
            .build()
        runCatching {
            WorkManager.getInstance(context).enqueueUniquePeriodicWork(name, ExistingPeriodicWorkPolicy.UPDATE, request)
        }
    }

    fun cancel(context: Context) {
        synchronized(wakeLock) { eventsWaiting = false }
        for (name in listOf(WORK_PERIODIC, WORK_CHARGING, WORK_NOW, WORK_EVENTS)) {
            runCatching { WorkManager.getInstance(context).cancelUniqueWork(name) }
        }
    }

    /**
     * A phone event that can wait: one sync 2 minutes on takes every event queued by then. Appended, so
     * a sync already running is neither cancelled nor allowed to swallow an event it didn't read.
     */
    fun enqueueEvents(context: Context) {
        if (!Handover.mayWork()) return
        synchronized(wakeLock) {
            if (eventsWaiting) return
            val request = OneTimeWorkRequestBuilder<HubSyncWorker>()
                .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
                .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, BACKOFF_MS, TimeUnit.MILLISECONDS)
                .setInputData(workDataOf(KEY_TRIGGER to "place", KEY_EVENTS to true))
                .setInitialDelay(EVENTS_DELAY_MS, TimeUnit.MILLISECONDS)
                .build()
            runCatching {
                WorkManager.getInstance(context)
                    .enqueueUniqueWork(WORK_EVENTS, ExistingWorkPolicy.APPEND_OR_REPLACE, request)
                eventsWaiting = true
            }
        }
    }

    /**
     * Schedules one `hub-sync-now`: expedited when due immediately (Opagent in front), or delayed
     * (10 s after a line event; expedited work cannot carry a delay). Existing behaviour:
     * REPLACE for the ordinary triggers.
     */
    fun enqueueNow(context: Context, delayMs: Long, trigger: String) {
        if (!Handover.mayWork()) return
        val builder = OneTimeWorkRequestBuilder<HubSyncWorker>()
            .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
            .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, BACKOFF_MS, TimeUnit.MILLISECONDS)
            .setInputData(workDataOf(KEY_TRIGGER to trigger))
        if (delayMs > 0L) {
            builder.setInitialDelay(delayMs, TimeUnit.MILLISECONDS)
        } else {
            builder.setExpedited(OutOfQuotaPolicy.RUN_AS_NON_EXPEDITED_WORK_REQUEST)
        }
        runCatching {
            WorkManager.getInstance(context).enqueueUniqueWork(WORK_NOW, ExistingWorkPolicy.REPLACE, builder.build())
        }
    }

    /**
     * A push wake (`push`) or post-ack sync (`ack`): never cancel a running or queued sync, which
     * may be applying outbox items whose receipts are already claimed. `KEEP` leaves any existing
     * `hub-sync-now` alone; the dirty flag asks `sync()` to enqueue one more expedited sync after
     * the lock is released (`onSyncFinished`), using APPEND_OR_REPLACE so it survives the worker
     * that is still returning.
     */
    fun enqueueWake(context: Context, trigger: String) {
        require(trigger in WAKE_TRIGGERS) { "not a wake trigger" }
        if (!Handover.mayWork()) return
        synchronized(wakeLock) {
            wakeDirty = true
            wakeTrigger = trigger
        }
        enqueueUniqueExpedited(context, trigger, ExistingWorkPolicy.KEEP)
    }

    /** An events run is about to read the queue: events from now on need the next one. */
    fun onEventsStarted() {
        synchronized(wakeLock) { eventsWaiting = false }
    }

    /** A sync is starting: the queued wake it is about to answer is no longer pending. True if it was a push. */
    fun onSyncStarted(): Boolean = synchronized(wakeLock) {
        val push = wakeDirty && wakeTrigger == "push"
        wakeDirty = false
        push
    }

    /**
     * Called by HubSync after the sync lock is released. A wake that arrived while syncing (or was
     * queued behind it) sets the dirty flag again: clear it and enqueue one more expedited sync.
     */
    fun onSyncFinished(context: Context) {
        val trigger = synchronized(wakeLock) {
            if (!wakeDirty) return
            wakeDirty = false
            wakeTrigger
        }
        enqueueUniqueExpedited(context, trigger, ExistingWorkPolicy.APPEND_OR_REPLACE)
    }

    private fun enqueueUniqueExpedited(context: Context, trigger: String, policy: ExistingWorkPolicy) {
        if (!Handover.mayWork()) return
        val request: OneTimeWorkRequest = OneTimeWorkRequestBuilder<HubSyncWorker>()
            .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
            .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, BACKOFF_MS, TimeUnit.MILLISECONDS)
            .setInputData(workDataOf(KEY_TRIGGER to trigger))
            .setExpedited(OutOfQuotaPolicy.RUN_AS_NON_EXPEDITED_WORK_REQUEST)
            .build()
        runCatching { WorkManager.getInstance(context).enqueueUniqueWork(WORK_NOW, policy, request) }
    }
}

/** Runs one hub sync in the background; retries with WorkManager's backoff when it failed for a transient reason. */
internal class HubSyncWorker(
    appContext: Context,
    params: WorkerParameters,
) : CoroutineWorker(appContext, params) {
    override suspend fun doWork(): Result {
        val app = applicationContext as? FolioApp ?: return Result.success()
        val hub = app.hubOrNull ?: return Result.success()
        val trigger = inputData.getString(HubScheduler.KEY_TRIGGER) ?: "periodic"
        val eventsWork = inputData.getBoolean(HubScheduler.KEY_EVENTS, false)
        // First run only: a retry may already have the next one waiting behind it.
        if (eventsWork && runAttemptCount == 0) HubScheduler.onEventsStarted()
        // The latest a ring cap held back by quiet is settled, should its alarm have been lost.
        runCatching { withContext(Dispatchers.Main) { app.ringer.refresh() } }
        // Nothing to say: another sync just succeeded, or the queued events came to nothing.
        if (eventsWork && !hub.eventsNeedSync()) return Result.success()
        if (trigger == "periodic") {
            val status = hub.status.value
            val since = status.lastSyncAtMs?.let { System.currentTimeMillis() - it }
            if (status.result == HubResult.Ok && since != null && since in 0L until RECENT_SYNC_MS) {
                return Result.success()
            }
        }
        val outcome = runCatching { hub.sync(trigger = trigger, background = true) }.getOrNull()
        if (outcome == null) {
            HubScheduler.onSyncFinished(app)
            return Result.success()
        }
        try {
            val fetchedAt = app.feed.state.value.fetchedAt
            val feedDue = trigger != "periodic" || fetchedAt == null ||
                System.currentTimeMillis() - fetchedAt !in 0L until FEED_GAP_MS
            if (outcome != HubSyncOutcome.NotConfigured && feedDue) app.feed.refresh().join()
        } finally {
            // Last, after the feed fetch too: a wake arriving while this worker is still RUNNING
            // sets the dirty flag and must be answered here (KEEP would drop it until WorkManager
            // retires the worker).
            HubScheduler.onSyncFinished(app)
        }
        // The sync's own log goes while the radio is still up.
        withContext(Dispatchers.IO) { Telemetry.flushQueued() }
        // Events work gives up after a few tries: a long backoff would hold the ones appended behind it.
        val retry = outcome.retryable && (!eventsWork || runAttemptCount < EVENTS_RETRIES)
        return if (retry) Result.retry() else Result.success()
    }

    private companion object {
        const val RECENT_SYNC_MS = 10L * 60 * 1000
        const val FEED_GAP_MS = 60L * 60 * 1000
        const val EVENTS_RETRIES = 3
    }
}
