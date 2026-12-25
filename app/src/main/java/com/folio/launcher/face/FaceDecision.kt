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

/**
 * A crash for safe mode, and also the process ending itself: native code can `exit()` on a failure,
 * and nothing here does so on purpose with the marker set.
 */
private val DEATH_REASONS = COUNTED_EXIT_REASONS + ApplicationExitInfo.REASON_EXIT_SELF

/** Which home `MainActivity` draws outside safe mode. */
internal enum class Face { CLASSIC, BLOOD }

/** Blood on screen in process [pid] since [atMs]; [quick]: the next start came within a minute. */
internal data class Opened(val pid: Int, val atMs: Long, val quick: Boolean = false)

internal data class Death(val atMs: Long, val quick: Boolean)

/** What `folio_face` holds. The defaults are a first install. */
internal data class FaceState(
    val versionCode: Int = 0,
    /** The owner's own choice. */
    val choice: Face = Face.CLASSIC,
    /** Blood failed: classic until an update or the owner's next choice. */
    val fallback: Boolean = false,
    /** The owner hasn't been told about [fallback] yet. */
    val note: Boolean = false,
    /** The "Blood open" marker. */
    val open: Opened? = null,
    /** Markers with no exit record yet: a record that arrives late is still judged. */
    val pending: List<Opened> = emptyList(),
    val deaths: List<Death> = emptyList(),
)

internal data class Judgement(
    val state: FaceState,
    /** Exits counted here, which safe mode must therefore not count. */
    val claimed: Set<ExitObserved> = emptySet(),
    /** Safe mode's crash mark is one of these deaths, so safe mode must not count it either. */
    val claimsMark: Boolean = false,
    /** The exits this was judged on, for safe mode to judge the same ones; null: it reads its own. */
    val seen: List<ExitObserved>? = null,
)

/**
 * Judge what the previous processes left, pure. A death is a marker still set plus a crash-kind exit
 * of that process (or safe mode's crash mark, which says the same of the last one). Force-stop, a
 * reboot, low memory, "user requested" and a death while Blood wasn't open are none.
 */
internal fun judgeStart(
    saved: FaceState,
    versionCode: Int,
    nowMs: Long,
    exits: List<ExitObserved>,
    crashMarked: Boolean,
): Judgement {
    // An update is a fresh chance; only the owner's choice survives it.
    if (saved.versionCode != versionCode) return Judgement(FaceState(versionCode, saved.choice), seen = exits)
    val claimed = mutableSetOf<ExitObserved>()
    var claimsMark = false
    val deaths = saved.deaths.toMutableList()
    val pending = mutableListOf<Opened>()
    val last = saved.open?.let { it.copy(quick = nowMs - it.atMs in 0..QUICK_MS) }
    for (opened in saved.pending + listOfNotNull(last)) {
        // The pid names the process; the hour of slack keeps out a reused pid and allows a clock change.
        val exit = exits
            .filter { it.pid == opened.pid && it.timestampMs >= opened.atMs - HOUR_MS }
            .filter { it.reason != ApplicationExitInfo.REASON_UNKNOWN }
            .maxByOrNull { it.timestampMs }
        val marked = crashMarked && opened === last
        when {
            marked || (exit != null && exit.reason in DEATH_REASONS) -> {
                val at = exit?.timestampMs ?: nowMs
                deaths += Death(at, quick = if (exit == null) opened.quick else at - opened.atMs <= QUICK_MS)
                if (exit != null) claimed += exit
                if (marked) claimsMark = true
            }
            exit == null && nowMs - opened.atMs <= HOUR_MS -> pending += opened
        }
    }
    val state = saved.copy(open = null, pending = pending.takeLast(UNEXPLAINED), deaths = recent(deaths))
    return Judgement(if (failing(state)) state.fallen() else state, claimed, claimsMark, exits)
}

/** Deaths within an hour of the newest, either way round, so a clock change can't keep old ones. */
private fun recent(deaths: List<Death>): List<Death> {
    val newest = deaths.maxOfOrNull { it.atMs } ?: return emptyList()
    return deaths.filter { abs(newest - it.atMs) <= HOUR_MS }.takeLast(DEATHS_PER_HOUR)
}

private fun failing(state: FaceState): Boolean =
    state.deaths.count { it.quick } >= QUICK_DEATHS ||
        state.deaths.size >= DEATHS_PER_HOUR ||
        state.pending.count { it.quick } >= UNEXPLAINED

private fun FaceState.fallen(): FaceState = if (fallback) this else copy(fallback = true, note = true)

internal fun chooseFace(state: FaceState, vulkan: Boolean, forced: Boolean = FORCE_CLASSIC): Face =
    if (forced || !vulkan || state.fallback) Face.CLASSIC else state.choice

/** Blood left the screen alive. */
internal fun FaceState.left(): FaceState = copy(open = null, pending = pending.map { it.copy(quick = false) })

/** Blood is running but shows nothing or answers nothing: one death, and classic at once. */
internal fun FaceState.silentFailure(nowMs: Long): FaceState =
    copy(open = null, deaths = recent(deaths + Death(nowMs, quick = true))).fallen()

/** The owner's own choice starts over. */
internal fun FaceState.chosen(face: Face): FaceState = FaceState(versionCode, face)
