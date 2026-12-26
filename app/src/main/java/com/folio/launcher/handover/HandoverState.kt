package com.folio.launcher.handover

/**
 * The hand-over between the two apps as a pure function (contract v3). No Android, no clock, no
 * store: state + event + time gives the next saved fields, or why not. [Handover] owns the lock and
 * the file. Only one side works at a time, and only in [HandoverState.ACTIVE].
 */

/** [GIVER] is the app being left (Opagent), [TAKER] the one taking over (Lifeblood). */
enum class HandoverRole { GIVER, TAKER }

enum class HandoverState {
    /** This app does the work. */
    ACTIVE,

    /** Giver: stopped, being copied; ends by commit or unfreezes. */
    FROZEN,

    /** Giver: the other app is in charge. */
    HANDED,

    /** Taker: empty. */
    NEW,

    /** Taker: files are coming over. */
    COPYING,

    /** Taker: everything is in place, waiting for the giver's commit. */
    COPIED,

    /** Taker: stopped, giving the work back. */
    RETURNING,
}

/** Elapsed real time and the boot count, never the wall clock. */
data class HandoverClock(val elapsedMs: Long, val boot: Int)

/**
 * What is saved. [releasedEpoch] is the last epoch given back (so a repeated release answers the
 * same). [callElapsedMs]/[callBoot] are the last call of a freeze. [moved] is the return's hub
 * `server_time`: null never returned, [MOVED_WAITING] until the first successful sync, else the time.
 */
data class HandoverRecord(
    val state: HandoverState,
    val epoch: Long = 0L,
    val releasedEpoch: Long = 0L,
    val callElapsedMs: Long = 0L,
    val callBoot: Int = 0,
    val moved: String? = null,
)

const val MOVED_WAITING = "waiting"

/** A freeze nobody calls about for this long ends itself. */
const val FREEZE_TIMEOUT_MS = 10L * 60 * 1000

sealed interface HandoverEvent {
    // Giver.
    data class Freeze(val epoch: Long) : HandoverEvent

    /** A call of the current freeze, or the end of a file transfer: the timeout starts again. */
    data class Call(val epoch: Long) : HandoverEvent
    data class Commit(val epoch: Long) : HandoverEvent
    data class Release(val epoch: Long) : HandoverEvent

    /** A freeze that failed (a lock or a reason found late): back to work, nothing moved. */
    data class Unfreeze(val epoch: Long) : HandoverEvent
    data class TakeOver(val takerInstalled: Boolean) : HandoverEvent

    /** Only applies the timeout (process start, alarm). */
    data object Check : HandoverEvent

    // Taker.
    /** [empty]: no data of its own yet. [giver]: what its `state()` says; null when none there can hand over. */
    data class StartFresh(val empty: Boolean, val giver: HandoverState?) : HandoverEvent
    data class BeginCopy(val epoch: Long, val empty: Boolean) : HandoverEvent
    data class CopyDone(val epoch: Long) : HandoverEvent

    /** Commit refused, or the import given up: the caller removes what was copied. */
    data class Abandon(val epoch: Long) : HandoverEvent

    /** What the giver's `state()` answers, or that it is not installed (`state` null). */
    data class GiverSeen(val state: HandoverState?, val epoch: Long = 0L) : HandoverEvent
    data class BeginReturn(val giverState: HandoverState?, val giverEpoch: Long) : HandoverEvent

    /** The giver answered `release(epoch)`. */
    data class Released(val epoch: Long) : HandoverEvent
}

enum class HandoverRefusal {
    WRONG_ROLE,
    WRONG_STATE,
    WRONG_EPOCH,
    NOT_EMPTY,

    /** The giver is already handed over: take over there before importing again. */
    HANDED,
    TAKER_INSTALLED,
    GIVER_NOT_HANDED,

    /** The saved file can't be read: no work, and nothing moves it on. */
    UNREADABLE,

    /** The new state could not be saved: nothing changed. */
    NOT_SAVED,
}

sealed interface HandoverStep {
    /** [record] to be saved; equal to the one before when the event is a repeat. */
    data class Next(val record: HandoverRecord) : HandoverStep

    /** [record] is the state after the timeout alone, which still has to be saved. */
    data class Refused(val reason: HandoverRefusal, val record: HandoverRecord) : HandoverStep
}

/** A freeze that has run out: ten minutes without a call, or a reboot. */
fun HandoverRecord.freezeExpired(now: HandoverClock): Boolean =
    state == HandoverState.FROZEN &&
        (now.boot != callBoot || now.elapsedMs < callElapsedMs || now.elapsedMs - callElapsedMs >= FREEZE_TIMEOUT_MS)

fun handoverStep(role: HandoverRole, saved: HandoverRecord, event: HandoverEvent, now: HandoverClock): HandoverStep {
    // The timeout comes first: whatever arrives after it meets an app that is working again.
    val record = if (saved.freezeExpired(now)) saved.copy(state = HandoverState.ACTIVE) else saved
    fun to(next: HandoverRecord) = HandoverStep.Next(next)
    fun no(reason: HandoverRefusal) = HandoverStep.Refused(reason, record)
    fun called(next: HandoverRecord) = next.copy(callElapsedMs = now.elapsedMs, callBoot = now.boot)

    val giverEvent = when (event) {
        is HandoverEvent.Freeze, is HandoverEvent.Call, is HandoverEvent.Commit, is HandoverEvent.Release,
        is HandoverEvent.TakeOver, is HandoverEvent.Unfreeze,
        -> true
        is HandoverEvent.StartFresh, is HandoverEvent.BeginCopy, is HandoverEvent.CopyDone, is HandoverEvent.Abandon,
        is HandoverEvent.GiverSeen, is HandoverEvent.BeginReturn, is HandoverEvent.Released,
        -> false
        HandoverEvent.Check -> return to(record)
    }
    if (giverEvent != (role == HandoverRole.GIVER)) return no(HandoverRefusal.WRONG_ROLE)

    val state = record.state
    return when (event) {
        is HandoverEvent.Freeze -> when {
            state == HandoverState.HANDED -> no(HandoverRefusal.HANDED)
            // An epoch that was already given back would make `release` answer for the wrong freeze.
            event.epoch <= 0L || event.epoch == record.releasedEpoch -> no(HandoverRefusal.WRONG_EPOCH)
            state == HandoverState.FROZEN && record.epoch != event.epoch -> no(HandoverRefusal.WRONG_EPOCH)
            state == HandoverState.ACTIVE || state == HandoverState.FROZEN ->
                to(called(record.copy(state = HandoverState.FROZEN, epoch = event.epoch)))
            else -> no(HandoverRefusal.WRONG_STATE)
        }
        is HandoverEvent.Call -> when {
            state != HandoverState.FROZEN -> no(HandoverRefusal.WRONG_STATE)
            event.epoch != record.epoch -> no(HandoverRefusal.WRONG_EPOCH)
            else -> to(called(record))
        }
        is HandoverEvent.Commit -> when {
            state != HandoverState.FROZEN && state != HandoverState.HANDED -> no(HandoverRefusal.WRONG_STATE)
            event.epoch != record.epoch -> no(HandoverRefusal.WRONG_EPOCH)
            else -> to(record.copy(state = HandoverState.HANDED))
        }
        is HandoverEvent.Release -> when {
            state == HandoverState.ACTIVE && event.epoch == record.releasedEpoch && event.epoch > 0L -> to(record)
            state != HandoverState.HANDED -> no(HandoverRefusal.WRONG_STATE)
            event.epoch != record.epoch -> no(HandoverRefusal.WRONG_EPOCH)
            else -> to(record.returned())
        }
        is HandoverEvent.Unfreeze -> when {
            state != HandoverState.FROZEN && state != HandoverState.ACTIVE -> no(HandoverRefusal.WRONG_STATE)
            event.epoch != record.epoch -> no(HandoverRefusal.WRONG_EPOCH)
            else -> to(record.copy(state = HandoverState.ACTIVE))
        }
        is HandoverEvent.TakeOver -> when {
            event.takerInstalled -> no(HandoverRefusal.TAKER_INSTALLED)
            state != HandoverState.HANDED -> no(HandoverRefusal.WRONG_STATE)
            else -> to(record.returned())
        }
        is HandoverEvent.StartFresh -> when {
            state != HandoverState.NEW -> no(HandoverRefusal.WRONG_STATE)
            // Whatever the epoch: a `do` would run twice, and this app could never go back.
            event.giver == HandoverState.HANDED -> no(HandoverRefusal.HANDED)
            !event.empty -> no(HandoverRefusal.NOT_EMPTY)
            else -> to(record.copy(state = HandoverState.ACTIVE, epoch = 0L))
        }
        is HandoverEvent.BeginCopy -> when {
            state != HandoverState.NEW -> no(HandoverRefusal.WRONG_STATE)
            !event.empty -> no(HandoverRefusal.NOT_EMPTY)
            event.epoch <= 0L -> no(HandoverRefusal.WRONG_EPOCH)
            else -> to(record.copy(state = HandoverState.COPYING, epoch = event.epoch))
        }
        is HandoverEvent.CopyDone -> when {
            state != HandoverState.COPYING && state != HandoverState.COPIED -> no(HandoverRefusal.WRONG_STATE)
            event.epoch != record.epoch -> no(HandoverRefusal.WRONG_EPOCH)
            else -> to(record.copy(state = HandoverState.COPIED))
        }
        is HandoverEvent.Abandon -> when {
            state != HandoverState.COPYING && state != HandoverState.COPIED && state != HandoverState.NEW ->
                no(HandoverRefusal.WRONG_STATE)
            state != HandoverState.NEW && event.epoch != record.epoch -> no(HandoverRefusal.WRONG_EPOCH)
            else -> to(record.copy(state = HandoverState.NEW))
        }
        is HandoverEvent.GiverSeen -> when (state) {
            // COPIED becomes ACTIVE only by the commit we can see, or when there is no giver left.
            HandoverState.COPIED -> when {
                event.state == null -> to(record.copy(state = HandoverState.ACTIVE))
                event.state == HandoverState.HANDED && event.epoch == record.epoch ->
                    to(record.copy(state = HandoverState.ACTIVE))
                else -> no(HandoverRefusal.GIVER_NOT_HANDED)
            }
            HandoverState.RETURNING -> when (event.state) {
                null -> to(record.copy(state = HandoverState.ACTIVE))
                HandoverState.ACTIVE -> to(record.copy(state = HandoverState.NEW))
                // Still handed to us: call release, then Released.
                else -> no(HandoverRefusal.WRONG_STATE)
            }
            else -> no(HandoverRefusal.WRONG_STATE)
        }
        is HandoverEvent.BeginReturn -> when {
            state != HandoverState.ACTIVE && state != HandoverState.RETURNING -> no(HandoverRefusal.WRONG_STATE)
            state == HandoverState.RETURNING -> to(record)
            event.giverState != HandoverState.HANDED || event.giverEpoch != record.epoch || record.epoch <= 0L ->
                no(HandoverRefusal.GIVER_NOT_HANDED)
            else -> to(record.copy(state = HandoverState.RETURNING))
        }
        is HandoverEvent.Released -> when {
            state != HandoverState.RETURNING && state != HandoverState.NEW -> no(HandoverRefusal.WRONG_STATE)
            event.epoch != record.epoch -> no(HandoverRefusal.WRONG_EPOCH)
            else -> to(record.copy(state = HandoverState.NEW))
        }
        HandoverEvent.Check -> to(record)
    }
}

/** HANDED -> ACTIVE: the hub's older items must not run here (the `moved` rule). */
private fun HandoverRecord.returned() =
    copy(state = HandoverState.ACTIVE, releasedEpoch = epoch, moved = MOVED_WAITING)
