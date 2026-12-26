package com.folio.launcher.limit

/*
 * The scroll limit's rules, with nothing of Android in them. Times are elapsed real time, so a changed clock moves
 * nothing.
 */

/** Away this long and the next opening starts from nothing. */
internal const val AWAY_RESET_MS = 5 * 60_000L

/** Between one buzz and the next, in counted time. */
internal const val REPEAT_MS = 60_000L

internal data class Buzz(val ms: Long, val amplitude: Int)

/** Each longer and stronger than the last; the last one repeats. */
private val BUZZES = listOf(
    Buzz(300, 80), Buzz(600, 115), Buzz(1_000, 150), Buzz(1_500, 185), Buzz(2_000, 220), Buzz(3_000, 255),
)

/**
 * One stretch on the counted apps. [spentMs] is counted up to [since], which is set while counting; [awayAt] is when it
 * stopped. [nextMs] is the counted time of the next buzz, null until the first, which is due at the limit.
 */
internal data class Stretch(
    val spentMs: Long = 0,
    val since: Long? = null,
    val awayAt: Long? = null,
    val nextMs: Long? = null,
    val level: Int = 0,
)

/** [Past] only adds up time (history being read back); [Muted] is a call or Do not disturb. */
internal enum class Ring { Yes, Muted, Past }

/** [wakeAt] is when to look again, null while nothing is counting. */
internal data class Step(val stretch: Stretch, val buzz: Buzz? = null, val wakeAt: Long? = null)

/**
 * What [was] becomes at [at], when from now on a counted app is in front with the screen on ([counting]) or isn't.
 * [gapMs], where given, is the longest a live watcher can go without a word while counting: longer and the watching was
 * lost, so nothing is made up.
 */
internal fun step(was: Stretch, counting: Boolean, at: Long, limitMs: Long, ring: Ring, gapMs: Long? = null): Step {
    val lost = gapMs != null && was.since != null && at - was.since > gapMs
    val over = was.awayAt != null && at - was.awayAt >= AWAY_RESET_MS
    val base = if (lost || over) Stretch() else was
    val spent = base.spentMs + (base.since?.let { (at - it).coerceAtLeast(0) } ?: 0)
    if (!counting) {
        if (base.since == null && base.awayAt == null) return Step(Stretch())
        return Step(base.copy(spentMs = spent, since = null, awayAt = base.awayAt ?: at))
    }
    var next = base.copy(spentMs = spent, since = at, awayAt = null)
    var buzz: Buzz? = null
    var due = next.nextMs ?: limitMs
    if (spent >= due && ring != Ring.Past) {
        if (ring == Ring.Yes) {
            buzz = BUZZES[next.level.coerceAtMost(BUZZES.lastIndex)]
            next = next.copy(level = next.level + 1)
        }
        due = spent + REPEAT_MS
        next = next.copy(nextMs = due)
    }
    return Step(next, buzz, at + (due - spent).coerceAtLeast(0))
}

/** What a stretch has come to, for looking only. */
internal data class Standing(val spentMs: Long, val over: Boolean)

/** Null when there is none: nothing counted, away long enough to start over, or counting with no word for too long. */
internal fun Stretch.standing(at: Long, limitMs: Long): Standing? {
    if (awayAt != null && at - awayAt >= AWAY_RESET_MS) return null
    if (since != null && at - since > limitMs + AWAY_RESET_MS) return null
    val spent = spentMs + (since?.let { (at - it).coerceAtLeast(0) } ?: 0)
    return Standing(spent, spent >= limitMs).takeIf { spent > 0 }
}
