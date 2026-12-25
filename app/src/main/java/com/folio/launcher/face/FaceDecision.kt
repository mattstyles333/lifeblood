package com.folio.launcher.face

import android.annotation.SuppressLint
import android.app.ApplicationExitInfo
import com.folio.launcher.safemode.COUNTED_EXIT_REASONS
import com.folio.launcher.safemode.ExitObserved
import kotlin.math.abs

/** True until the Blood home ships: every start is classic, and no note about a fallback is shown. */
internal const val FORCE_CLASSIC = true

/** A death this soon after Blood opened is a quick one. */
private const val QUICK_MS = 60_000L
private const val HOUR_MS = 3_600_000L

/** Quick deaths, then all deaths, within an hour of the newest that give classic. */
private const val QUICK_DEATHS = 2
private const val DEATHS_PER_HOUR = 4

/** This many openings in a row that didn't last give classic, whatever the clock and Android's reason say. */
private const val OPENINGS_THAT_FAILED = 4

/** An opening lasted when Blood was visible this long, by `elapsedRealtime`, or was left normally. */
internal const val LASTED_MS = 60_000L

/** Markers kept waiting for a late exit record. */
private const val PENDING_MAX = 4

/** A native crash this soon after Blood left the screen is its teardown's: that runs on a worker thread. */
private const val TEARDOWN_MS = 10_000L
private const val TEARDOWN_SLACK_MS = 1_000L

/**
 * A crash for safe mode, and also the process ending itself: native code can `exit()` on a failure,
 * and nothing here does so on purpose with the marker set.
 */
private val DEATH_REASONS = COUNTED_EXIT_REASONS + ApplicationExitInfo.REASON_EXIT_SELF

/** Ended on purpose, by the owner or an update: such an opening says nothing about Blood. */
@SuppressLint("InlinedApi")
private val EXCUSED_REASONS = setOf(
    ApplicationExitInfo.REASON_USER_REQUESTED,
    ApplicationExitInfo.REASON_USER_STOPPED,
    ApplicationExitInfo.REASON_PACKAGE_UPDATED,
)

/** Which home a choice that was never made gets. */
private val DEFAULT_CHOICE = Face.CLASSIC

/** Which home `MainActivity` draws outside safe mode. */
internal enum class Face { CLASSIC, BLOOD }

/**
 * Blood on screen in process [pid] since [atMs]. [lasted]: it stayed up for [LASTED_MS].
 * [leftMs]: when it left the screen, so only its teardown is left to judge.
 */
internal data class Opened(
    val pid: Int,
    val atMs: Long,
    val lasted: Boolean = false,
    val leftMs: Long = 0L,
)

internal data class Death(val atMs: Long, val quick: Boolean)

/** What `folio_face` holds. The defaults are a first install. */
internal data class FaceState(
    val versionCode: Int = 0,
    /** The owner's own choice; null: never made. */
    val choice: Face? = null,
    /** Blood failed: classic until an update or the owner's next choice. */
    val fallback: Boolean = false,
    /** The owner hasn't been told about [fallback] yet. */
    val note: Boolean = false,
    /** The "Blood open" marker. */
    val open: Opened? = null,
    /** Openings and teardowns with no exit record yet: a late one is still judged. */
    val pending: List<Opened> = emptyList(),
    /** The Blood home that last left the screen, until the next start has judged its teardown. */
    val gone: Opened? = null,
    val deaths: List<Death> = emptyList(),
    /** Openings in a row that didn't last. */
    val unsettled: Int = 0,
)

internal data class Judgement(
    val state: FaceState,
    /** Exits counted here, which safe mode must therefore not count. */
    val claimed: Set<ExitObserved> = emptySet(),
    /** Safe mode's crash mark is one of these deaths, so safe mode must not count it either. */
    val claimsMark: Boolean = false,
    /** Set by the ledger: the exits read, for safe mode to judge the same ones; null: it reads its own. */
    val seen: List<ExitObserved>? = null,
)

/**
 * Judge what the previous processes left, pure, by two rules.
 *
 * Deaths: a marker still set plus a crash-kind exit of that process (or safe mode's crash mark, which
 * says the same of the last one), or a native crash just after Blood left the screen. Two quick ones,
 * or four in an hour, give classic. Only these exits are claimed from safe mode.
 *
 * Openings: a marker that neither lasted nor left counts for every reason and for none, the excused
 * ones apart. No clock is read. It claims nothing, so safe mode judges those exits as it always has.
 */
internal fun judgeStart(
    saved: FaceState,
    versionCode: Int,
    nowMs: Long,
    exits: List<ExitObserved>,
    crashMarked: Boolean,
): Judgement {
    // An update is a fresh chance; only the owner's choice survives it.
    if (saved.versionCode != versionCode) return Judgement(FaceState(versionCode, saved.choice))
    val late = mutableListOf<Pair<Death, ExitObserved?>>()
    val fresh = mutableListOf<Pair<Death, ExitObserved?>>()
    var claimsMark = false
    var unsettled = saved.unsettled
    val pending = mutableListOf<Opened>()
    val last = saved.open
    for (opened in saved.pending + listOfNotNull(saved.gone, last)) {
        // The pid names the process; the hour of slack keeps out a reused pid and allows a clock change.
        val exit = exits
            .filter { it.pid == opened.pid && it.timestampMs >= opened.atMs - HOUR_MS }
            .filter { it.reason != ApplicationExitInfo.REASON_UNKNOWN }
            .maxByOrNull { it.timestampMs }
        val marked = crashMarked && opened === last
        if (opened === last && !opened.lasted && (marked || exit?.reason !in EXCUSED_REASONS)) unsettled++
        val died = if (opened.leftMs > 0) {
            exit?.reason == ApplicationExitInfo.REASON_CRASH_NATIVE &&
                // Its time stamp can lie before the leave, so any one from the opening on.
                exit.timestampMs >= opened.atMs - TEARDOWN_SLACK_MS &&
                exit.timestampMs - opened.leftMs <= TEARDOWN_MS
        } else {
            marked || (exit != null && exit.reason in DEATH_REASONS)
        }
        if (died) {
            val at = exit?.timestampMs ?: nowMs
            val death = Death(at, quick = at - opened.atMs <= QUICK_MS)
            (if (opened === last || opened === saved.gone) fresh else late) += death to exit
            if (marked) claimsMark = true
        } else if (exit == null && nowMs - opened.atMs <= HOUR_MS) {
            pending += opened
        }
    }
    val counted = late + fresh
    val deaths = saved.deaths + counted.map { it.first }
    // The hour is measured from the death just seen; a late record alone must not push newer ones out.
    val anchor = fresh.lastOrNull()?.first?.atMs ?: deaths.maxOfOrNull { it.atMs } ?: 0L
    var state = saved.copy(
        open = null,
        gone = null,
        pending = pending.takeLast(PENDING_MAX),
        deaths = recent(deaths, anchor),
        unsettled = unsettled,
    )
    if (failing(state)) state = state.fallen()
    // One dropped from the count, and no fallback to show for it, stays safe mode's.
    val claimed = counted.filter { state.fallback || it.first in state.deaths }.mapNotNull { it.second }
    return Judgement(state, claimed.toSet(), claimsMark)
}

/**
 * Deaths within an hour of [anchorMs], either way round: after a clock change it is the old times
 * that drop out, never the death just seen.
 */
private fun recent(deaths: List<Death>, anchorMs: Long): List<Death> =
    deaths.filter { abs(anchorMs - it.atMs) <= HOUR_MS }.takeLast(DEATHS_PER_HOUR)

private fun failing(state: FaceState): Boolean =
    state.deaths.count { it.quick } >= QUICK_DEATHS ||
        state.deaths.size >= DEATHS_PER_HOUR ||
        state.unsettled >= OPENINGS_THAT_FAILED

private fun FaceState.fallen(): FaceState = if (fallback) this else copy(fallback = true, note = true)

internal fun chooseFace(state: FaceState, vulkan: Boolean, forced: Boolean = FORCE_CLASSIC): Face =
    if (forced || !vulkan || state.fallback) Face.CLASSIC else state.choice ?: DEFAULT_CHOICE

/** Blood has been visible for [LASTED_MS]. */
internal fun FaceState.lasted(): FaceState = copy(open = open?.copy(lasted = true), unsettled = 0)

/** Blood left the screen alive; its teardown is still to come. */
internal fun FaceState.left(nowMs: Long): FaceState =
    copy(open = null, gone = open?.copy(leftMs = nowMs), unsettled = 0)

/** Blood is running but shows nothing or answers nothing: one death, and classic at once. */
internal fun FaceState.silentFailure(nowMs: Long): FaceState =
    copy(open = null, deaths = recent(deaths + Death(nowMs, quick = true), nowMs)).fallen()

/** The owner's own choice starts over. */
internal fun FaceState.chosen(face: Face): FaceState = FaceState(versionCode, face)
