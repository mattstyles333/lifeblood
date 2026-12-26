package com.folio.launcher.handover

import com.folio.launcher.FolioApp
import com.folio.launcher.hub.HubScheduler
import com.folio.launcher.hub.PhoneEventMonitors
import com.folio.launcher.notebook.NotesOutbox
import com.folio.launcher.notify.Approvals
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.withTimeoutOrNull

private const val LOCK_WAIT_MS = 10_000L

/**
 * Stops what the closed gate alone can't: jobs, the routine alarm and reminders, approvals,
 * geofences, transitions and a ring limit set by a place. Phone-tool links follow [Handover.records]
 * themselves. The hub's unread notices and the unfreeze alarm stay. Safe to repeat; only call it
 * with the gate closed. On return the fences are off (or 10 s have passed and the removal is still
 * running).
 */
internal suspend fun stopWork(app: FolioApp) {
    if (Handover.mayWork()) return
    runCatching { HubScheduler.cancel(app) }
    runCatching { app.routineOrNull?.replan() }
    runCatching { Approvals.clearAll(app) }
    runCatching { app.placesOrNull?.stop() }
    runCatching { PhoneEventMonitors.syncActivityTransitions(app) }
}

/**
 * Runs [block] with the sync lock and the two notes mutexes held, after any receipt claim in progress has
 * finished (later claims see the closed gate, so save that state first). Null when a lock wasn't
 * free within 10 s; nothing ran.
 */
internal suspend fun <T : Any> holdingWorkLocks(app: FolioApp, block: suspend () -> T): T? {
    val sync = app.hubOrNull?.syncLock ?: return null
    if (!sync.lockWithin(LOCK_WAIT_MS)) return null
    try {
        if (!NotesOutbox.lock.lockWithin(LOCK_WAIT_MS)) return null
        try {
            if (!NotesOutbox.editLock.lockWithin(LOCK_WAIT_MS)) return null
            try {
                if (!app.receipts.barrier(LOCK_WAIT_MS)) return null
                return block()
            } finally {
                NotesOutbox.editLock.unlock()
            }
        } finally {
            NotesOutbox.lock.unlock()
        }
    } finally {
        sync.unlock()
    }
}

private suspend fun Mutex.lockWithin(ms: Long): Boolean {
    var held = false
    withTimeoutOrNull(ms) {
        lock()
        held = true
    }
    return held
}
