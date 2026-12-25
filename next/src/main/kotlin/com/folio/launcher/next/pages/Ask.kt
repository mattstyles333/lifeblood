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
internal data class AskDone(val token: String, val started: Boolean, val text: String)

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
        refused.value = AskDone(token, started, if (started) "Already started. It's in Sessions." else "Not sent. Try again.")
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
    combine(model.state, AskDesk.answer, AskDesk.refused) { s, answer, refused ->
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
                tokenOf(done.token)?.let { AskDone(it, done.start is AskStart.Started, done.start.line) }
            },
        )
    }
