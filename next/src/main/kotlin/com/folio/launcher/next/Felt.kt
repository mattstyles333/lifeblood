package com.folio.launcher.next

import com.folio.launcher.quiet.quiet
import android.content.Context
import com.folio.launcher.HomeViewModel
import com.folio.launcher.data.FolioBuzz
import com.folio.launcher.data.HomeLink
import com.folio.launcher.data.HomeUiState
import com.folio.launcher.home.PASS_STALE_MS
import com.folio.launcher.next.pages.answerMark
import com.folio.launcher.next.pages.answeredSince
import java.time.LocalDate
import java.time.ZoneId

/**
 * The classic pass's two buzzes for what changes by itself (`home/PassMotion.kt`, `home/SessionsHome.kt`): a waiting
 * request that left without the owner's answer, and the day's first clear. Only while the Sessions page or its docket is
 * in front; coming to it, a first read, a gap or a link that was down starts again from what is there. Main thread only.
 */
internal class Felt(private val context: Context, private val model: HomeViewModel) {
    /** The waiting sessions at the last read, each with the answer mark of when it was first seen. Null: no baseline. */
    private var waiting: Map<String, Pair<String, Long>>? = null
    private var readAt = 0L
    /** The read in hand when the baseline was dropped: it may be from before the owner left, so it is no baseline. */
    private var old = 0L
    private var hadLive = false
    /** The answer mark at coming to the page: an answer given before the first read counts. */
    private var arrived: Long? = null
    /** The requests waiting when anything was last live, with their marks. */
    private var asked: Collection<Pair<String, Long>> = emptyList()

    /** The sessions at work or waiting at the last read in view, and when that was. Null: no baseline. */
    private var busy: Set<String>? = null
    private var busyAt = 0L

    fun see(s: HomeUiState, screen: String, away: Boolean) {
        val live = s.homeLink == HomeLink.Live && !s.boardPreRead
        val finished = finished(s, live && !away && (screen == "home" || screen == "sessions" || screen == "docket"))
        if (away || !live || (screen != "sessions" && screen != "docket")) {
            waiting = null
            old = s.openCodeReadAtMs
            hadLive = false
            arrived = null
            asked = emptyList()
            if (finished && !quiet(context)) Feel.of(context).play(Moment.DONE)
            return
        }
        if (arrived == null) arrived = answerMark()
        val left = departed(s)
        // One buzz: the day's clear stands for a request that left, and the owner's last answer has had its own.
        val cleared = cleared(s)
        // Asked only when there is something to say: most reads have nothing.
        if (!(cleared || left || finished) || quiet(context)) return
        when {
            cleared -> FolioBuzz.serviceClear(context)
            left -> FolioBuzz.tear(context)
            finished -> Feel.of(context).play(Moment.DONE)
        }
    }

    /** True if a session that was at work or waiting is finished at this read. */
    private fun finished(s: HomeUiState, inView: Boolean): Boolean {
        if (!inView) {
            busy = null
            busyAt = s.openCodeReadAtMs
            return false
        }
        // The read in hand on coming back is no baseline: it may be from before.
        if (s.openCodeReadAtMs == busyAt) return false
        val before = busy?.takeIf { s.openCodeReadAtMs - busyAt < PASS_STALE_MS }
        busyAt = s.openCodeReadAtMs
        busy = (s.sessionGroups.running + s.sessionGroups.waiting).mapTo(HashSet()) { it.rootId }
        return before != null && s.sessionGroups.finished.any { it.rootId in before }
    }

    /** True if a waiting request left without the owner's answer. */
    private fun departed(s: HomeUiState): Boolean {
        if (s.openCodeReadAtMs == old || (s.openCodeReadAtMs == readAt && waiting != null)) return false
        val mark = arrived?.takeIf { waiting == null } ?: answerMark()
        val before = waiting?.takeIf { s.openCodeReadAtMs - readAt < PASS_STALE_MS }
        readAt = s.openCodeReadAtMs
        val now = if (s.passHeld) emptyMap() else s.sessionGroups.waiting.associate {
            it.rootId to (before?.get(it.rootId)?.takeIf { had -> had.first == it.openId } ?: (it.openId to mark))
        }
        waiting = now
        // Held asks are put away by the owner, not gone.
        if (before == null || s.passHeld) return false
        return before.any { (id, had) -> id !in now && !answeredSince(had.first, had.second) }
    }

    /** True at the day's first clear, unless the owner's answer is what made it. */
    private fun cleared(s: HomeUiState): Boolean {
        if (s.sessionGroups.waiting.isNotEmpty() || s.sessionGroups.running.isNotEmpty()) {
            hadLive = true
            // Before the first read after arriving there is no baseline: what is up counts from the arrival.
            val mark = arrived ?: answerMark()
            asked = s.sessionGroups.waiting.mapNotNull { waiting?.get(it.rootId) ?: (it.openId to mark).takeIf { waiting == null } }
            return false
        }
        if (!hadLive) return false
        hadLive = false
        val today = LocalDate.now(ZoneId.systemDefault()).toEpochDay().toInt()
        if (s.serviceDay == today) return false
        model.markServicePlayed()
        return asked.none { answeredSince(it.first, it.second) }
    }
}
