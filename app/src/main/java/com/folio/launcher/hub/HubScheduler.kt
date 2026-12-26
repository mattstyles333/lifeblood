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
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/**
 * WorkManager scheduling for the hub link: one unique periodic `hub-sync` every 15 minutes with a
 * connected-network constraint and exponential backoff from 30 s, plus one unique one-shot
 * `hub-sync-now` — expedited when Opagent comes to the front, delayed 10 s after a line is tapped
 * or dismissed. No foreground service.
 */
internal object HubScheduler {
    const val WORK_PERIODIC = "hub-sync"
    const val WORK_NOW = "hub-sync-now"
    const val KEY_TRIGGER = "trigger"
    const val INTERVAL_MS = 15L * 60 * 1000
    const val BACKOFF_MS = 30_000L

    /** Triggers that must never cancel a sync in flight (push wake, future `ack`). */
    private val WAKE_TRIGGERS = setOf("push", "ack")
    private val wakeLock = Any()
    private var wakeDirty = false
    private var wakeTrigger = "push"

    /** Starts or refreshes the 15-minute background sync; called whenever both address and token are saved. */
    fun configure(context: Context) {
        if (!Handover.mayWork()) return
        val request = PeriodicWorkRequestBuilder<HubSyncWorker>(INTERVAL_MS, TimeUnit.MILLISECONDS)
            .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
            .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, BACKOFF_MS, TimeUnit.MILLISECONDS)
            .setInputData(workDataOf(KEY_TRIGGER to "periodic"))
            .build()
        runCatching {
            WorkManager.getInstance(context).enqueueUniquePeriodicWork(
                WORK_PERIODIC,
                ExistingPeriodicWorkPolicy.UPDATE,
                request,
            )
        }
    }

    fun cancel(context: Context) {
        runCatching { WorkManager.getInstance(context).cancelUniqueWork(WORK_PERIODIC) }
        runCatching { WorkManager.getInstance(context).cancelUniqueWork(WORK_NOW) }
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

    /** A sync is starting: the queued wake it is about to answer is no longer pending. */
    fun onSyncStarted() {
        synchronized(wakeLock) { wakeDirty = false }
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
        // The latest a ring cap held back by quiet is settled, should its alarm have been lost.
        runCatching { withContext(Dispatchers.Main) { app.ringer.refresh() } }
        val outcome = runCatching { hub.sync(trigger = trigger, background = true) }.getOrNull()
        if (outcome == null) {
            HubScheduler.onSyncFinished(app)
            return Result.success()
        }
        try {
            if (outcome != HubSyncOutcome.NotConfigured) app.feed.refresh().join()
        } finally {
            // Last, after the feed fetch too: a wake arriving while this worker is still RUNNING
            // sets the dirty flag and must be answered here (KEEP would drop it until WorkManager
            // retires the worker).
            HubScheduler.onSyncFinished(app)
        }
        return if (outcome.retryable) Result.retry() else Result.success()
    }
}
