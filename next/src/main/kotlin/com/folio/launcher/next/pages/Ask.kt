package com.folio.launcher.next.pages

import com.folio.launcher.HomeViewModel
import com.folio.launcher.data.AiApps
import com.folio.launcher.data.AskStart
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map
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

internal fun askSlices(model: HomeViewModel, tokenOf: (Long) -> String?): Flow<AskSlice> = model.state.map { s ->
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
        outcome = s.askOutcome?.let { done ->
            tokenOf(done.token)?.let { AskDone(it, done.start is AskStart.Started, done.start.line) }
        },
    )
}
