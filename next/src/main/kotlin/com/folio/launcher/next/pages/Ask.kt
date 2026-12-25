package com.folio.launcher.next.pages

import com.folio.launcher.HomeViewModel
import com.folio.launcher.data.AiApps
import com.folio.launcher.data.AskOutcome
import com.folio.launcher.data.AskStart
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.serialization.Serializable

@Serializable
internal data class AskProjectRow(val directory: String, val label: String)

@Serializable
internal data class AskChip(val label: String, val prompt: String)

@Serializable
internal data class AskDone(val token: String, val started: Boolean, val text: String, val result: String)

/** What came of a send, so the interface never has to read it from the line's words. */
internal val AskStart.result: String
    get() = when (this) {
        is AskStart.Started -> "sent"
        is AskStart.EmptyLost, AskStart.Unknown -> "unknown"
        is AskStart.Refused, is AskStart.EmptyRefused -> "refused"
        else -> "not_sent"
    }

@Serializable
internal data class DoubtRow(val words: String, val line: String)

/**
 * The latest questions that may or may not have arrived, shared by Ask and Search, and the one of Search's whose line
 * stays up. Kept in memory only: never logged or saved. Main thread.
 */
internal object Doubts {
    data class Memory(val rows: List<DoubtRow> = emptyList(), val standing: DoubtRow? = null)

    val state = MutableStateFlow(Memory())
    private val pending = HashMap<Long, Pair<String, Boolean>>()

    /**
     * A press is about to go. It replaces whatever this number held: an answer equal to the last one is never heard,
     * so older words can be left behind. Gives them back for [undo].
     */
    fun sending(token: Long, words: String, search: Boolean): Pair<String, Boolean>? =
        pending.put(token, words.trim() to search)

    /** The press was not taken: the number holds what it did before. */
    fun undo(token: Long, before: Pair<String, Boolean>?) {
        if (before == null) pending.remove(token) else pending[token] = before
    }

    fun take(outcome: AskOutcome?) {
        if (outcome == null) return
        val (words, search) = pending.remove(outcome.token) ?: return
        val now = state.value
        val others = now.rows.filter { it.words != words }
        when (outcome.start.result) {
            // Something arrived: Search's line has had its day.
            "sent" -> state.value = Memory(others)
            "unknown" -> {
                val row = DoubtRow(words, outcome.start.line)
                state.value = Memory((listOf(row) + others).take(KEPT), if (search) row else now.standing)
            }
        }
    }

    /** The owner has cleared Search's line: they have looked, so its words are no longer in doubt. */
    fun clear() {
        val now = state.value
        state.value = Memory(now.rows.filter { it.words != now.standing?.words })
    }

    private const val KEPT = 3
}

@Serializable
internal data class AskSlice(
    /** "" when no AI app is installed: then only [why] shows. */
    val ai: String,
    val why: String,
    val chips: List<AskChip>,
    val openCode: Boolean,
    val projects: List<AskProjectRow>,
    val more: Boolean,
    val ticket: String,
    val sending: Boolean,
    val outcome: AskDone?,
    val doubts: List<DoubtRow>,
)

private const val PROJECTS = 30

/**
 * The answer to the last `ask_start`, kept while Ask is closed and past any send from Search, so Blood can still read it.
 * Its token says which press it answers, so Blood never takes it for another's. Main thread.
 */
internal object AskDesk {
    private val sent = HashSet<Long>()
    val answer = MutableStateFlow<AskOutcome?>(null)

    /** The last press the shell did not pass on. The next real answer takes its place. */
    val refused = MutableStateFlow<AskDone?>(null)

    fun refuse(token: String, started: Boolean) {
        val line = if (started) "Already started. It's in Sessions." else "Not sent. Try again."
        refused.value = AskDone(token, started, line, if (started) "sent" else "not_sent")
    }

    fun sent(token: Long) {
        refused.value = null
        sent.add(token)
    }

    fun take(outcome: AskOutcome?) {
        if (outcome != null && outcome.token in sent) {
            refused.value = null
            answer.value = outcome
        }
    }
}

internal fun askSlices(model: HomeViewModel, tokenOf: (Long) -> String?): Flow<AskSlice> =
    combine(model.state, AskDesk.answer, AskDesk.refused, Doubts.state) { s, answer, refused, memory ->
        AskSlice(
            ai = s.aiLabel,
            why = if (s.aiLabel.isEmpty()) {
                "Install Grok, ChatGPT, Gemini, Claude or OpenCode, then pick it in Settings."
            } else {
                ""
            },
            chips = if (s.aiLabel.isEmpty()) emptyList() else {
                AiApps.suggestions(s.aiLabel, s.quote).map { AskChip(it.first, it.second) }
            },
            openCode = s.askOpenCode,
            projects = s.askProjects.take(PROJECTS).map { AskProjectRow(it.directory, it.label) },
            more = s.askProjects.size > PROJECTS,
            ticket = s.askTicket.toString(),
            sending = s.askSending,
            outcome = refused ?: answer?.let { done ->
                tokenOf(done.token)?.let { AskDone(it, done.start is AskStart.Started, done.start.line, done.start.result) }
            },
            doubts = memory.rows,
        )
    }
