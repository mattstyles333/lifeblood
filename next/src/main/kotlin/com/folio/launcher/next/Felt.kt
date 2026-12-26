package com.folio.launcher.next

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

    fun see(s: HomeUiState, screen: String, away: Boolean) {
        val live = s.homeLink == HomeLink.Live && !s.boardPreRead
        if (away || !live || (screen != "sessions" && screen != "docket")) {
            waiting = null
            old = s.openCodeReadAtMs
            hadLive = false
            return
        }
        departed(s)
        cleared(s)
    }

    private fun departed(s: HomeUiState) {
        if (s.openCodeReadAtMs == old || (s.openCodeReadAtMs == readAt && waiting != null)) return
        val before = waiting?.takeIf { s.openCodeReadAtMs - readAt < PASS_STALE_MS }
        readAt = s.openCodeReadAtMs
        val now = if (s.passHeld) emptyMap() else s.sessionGroups.waiting.associate {
            it.rootId to (before?.get(it.rootId)?.takeIf { had -> had.first == it.openId } ?: (it.openId to answerMark()))
        }
        waiting = now
        // Held asks are put away by the owner, not gone.
        if (before == null || s.passHeld) return
        if (before.any { (id, had) -> id !in now && !answeredSince(had.first, had.second) }) FolioBuzz.tear(context)
    }

    private fun cleared(s: HomeUiState) {
        if (s.sessionGroups.waiting.isNotEmpty() || s.sessionGroups.running.isNotEmpty()) {
            hadLive = true
        } else if (hadLive) {
            hadLive = false
            val today = LocalDate.now(ZoneId.systemDefault()).toEpochDay().toInt()
            if (s.serviceDay != today) {
                model.markServicePlayed()
                FolioBuzz.serviceClear(context)
            }
        }
    }
}
