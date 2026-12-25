package com.folio.launcher.face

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

/**
 * The backstop for a phone that records no exit: this many starts in a row, each within a minute of
 * an open Blood home that never left the screen and that nothing explains, also give classic.
 */
private const val UNEXPLAINED = 4

/** A native crash this soon after Blood left the screen is its teardown's: that runs on a worker thread. */
private const val TEARDOWN_MS = 10_000L
private const val TEARDOWN_SLACK_MS = 1_000L

/**
 * A crash for safe mode, and also the process ending itself: native code can `exit()` on a failure,
 * and nothing here does so on purpose with the marker set.
 */
private val DEATH_REASONS = COUNTED_EXIT_REASONS + ApplicationExitInfo.REASON_EXIT_SELF

/**
 * The system ending the process. One is nobody's fault, but a home killed within a minute of every
 * opening is failing: these count like unexplained restarts, not as deaths.
 */
private val KILL_REASONS = setOf(
    ApplicationExitInfo.REASON_LOW_MEMORY,
    ApplicationExitInfo.REASON_SIGNALED,
    ApplicationExitInfo.REASON_EXCESSIVE_RESOURCE_USAGE,
)

/** Which home a choice that was never made gets. */
private val DEFAULT_CHOICE = Face.CLASSIC

/** Which home `MainActivity` draws outside safe mode. */
internal enum class Face { CLASSIC, BLOOD }

/**
 * Blood on screen in process [pid] since [atMs]. [quick]: part of a run of quick restarts.
 * [killed]: its exit was one of [KILL_REASONS], already judged. [leftMs]: when it left the screen.
 */
internal data class Opened(
    val pid: Int,
    val atMs: Long,
    val quick: Boolean = false,
    val killed: Boolean = false,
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
    /** Markers with no exit record yet (a late one is still judged) and quick kills. */
    val pending: List<Opened> = emptyList(),
    /** The Blood home that last left the screen, until the next start has judged its teardown. */
    val gone: Opened? = null,
    val deaths: List<Death> = emptyList(),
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
 * Judge what the previous processes left, pure. A death is a marker still set plus a crash-kind exit
 * of that process (or safe mode's crash mark, which says the same of the last one), or a native crash
 * just after Blood left the screen. Force-stop, a reboot, "user requested" and any other death while
 * Blood wasn't on screen are none. A kill for memory or resources is none either, unless they repeat.
 *
 * An exit is claimed from safe mode only when the face keeps count of it.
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
    val counted = mutableListOf<Pair<Death, ExitObserved?>>()
    var claimsMark = false
    val pending = mutableListOf<Opened>()
    val last = saved.open?.let { it.copy(quick = nowMs - it.atMs in 0..QUICK_MS) }
    for (opened in saved.pending + listOfNotNull(last)) {
        if (opened.killed) {
            if (nowMs - opened.atMs <= HOUR_MS) pending += opened
            continue
        }
        // The pid names the process; the hour of slack keeps out a reused pid and allows a clock change.
        val exit = exits
            .filter { it.pid == opened.pid && it.timestampMs >= opened.atMs - HOUR_MS }
            .filter { it.reason != ApplicationExitInfo.REASON_UNKNOWN }
            .maxByOrNull { it.timestampMs }
        val marked = crashMarked && opened === last
        when {
            marked || (exit != null && exit.reason in DEATH_REASONS) -> {
                val at = exit?.timestampMs ?: nowMs
                val quick = if (exit == null) opened.quick else at - opened.atMs <= QUICK_MS
                counted += Death(at, quick) to exit
                if (marked) claimsMark = true
            }
            exit != null && exit.reason in KILL_REASONS -> {
                // A waiting marker that has since lost `quick` was followed by a clean leave.
                if (exit.timestampMs - opened.atMs > QUICK_MS) {
                    pending.removeAll { it.killed }
                } else if (opened === last || opened.quick) {
                    pending += opened.copy(quick = true, killed = true)
                }
            }
            exit == null && nowMs - opened.atMs <= HOUR_MS -> pending += opened
        }
    }
    saved.gone?.let { gone ->
        exits
            .filter { it.pid == gone.pid && it.reason == ApplicationExitInfo.REASON_CRASH_NATIVE }
            .filter { it.timestampMs - gone.leftMs in -TEARDOWN_SLACK_MS..TEARDOWN_MS }
            .maxByOrNull { it.timestampMs }
            ?.let { counted += Death(it.timestampMs, quick = it.timestampMs - gone.atMs <= QUICK_MS) to it }
    }
    var state = saved.copy(
        open = null,
        gone = null,
        pending = pending.takeLast(UNEXPLAINED),
        deaths = recent(saved.deaths + counted.map { it.first }),
    )
    if (failing(state)) state = state.fallen()
    // One dropped from the count, and no fallback to show for it, stays safe mode's.
    val claimed = counted.filter { state.fallback || it.first in state.deaths }.mapNotNull { it.second }
    return Judgement(state, claimed.toSet(), claimsMark)
}

/**
 * Deaths within an hour of the one added last, either way round: after a clock change it is the old
 * times that drop out, never the death just seen.
 */
private fun recent(deaths: List<Death>): List<Death> {
    val newest = deaths.lastOrNull()?.atMs ?: return emptyList()
    return deaths.filter { abs(newest - it.atMs) <= HOUR_MS }.takeLast(DEATHS_PER_HOUR)
}

private fun failing(state: FaceState): Boolean =
    state.deaths.count { it.quick } >= QUICK_DEATHS ||
        state.deaths.size >= DEATHS_PER_HOUR ||
        state.pending.count { it.quick } >= UNEXPLAINED

private fun FaceState.fallen(): FaceState = if (fallback) this else copy(fallback = true, note = true)

internal fun chooseFace(state: FaceState, vulkan: Boolean, forced: Boolean = FORCE_CLASSIC): Face =
    if (forced || !vulkan || state.fallback) Face.CLASSIC else state.choice ?: DEFAULT_CHOICE

/** Blood left the screen alive, which ends any run of quick restarts; its teardown is still to come. */
internal fun FaceState.left(nowMs: Long): FaceState = copy(
    open = null,
    gone = open?.copy(leftMs = nowMs),
    pending = pending.filterNot { it.killed }.map { it.copy(quick = false) },
)

/** Blood is running but shows nothing or answers nothing: one death, and classic at once. */
internal fun FaceState.silentFailure(nowMs: Long): FaceState =
    copy(open = null, deaths = recent(deaths + Death(nowMs, quick = true))).fallen()

/** The owner's own choice starts over. */
internal fun FaceState.chosen(face: Face): FaceState = FaceState(versionCode, face)
