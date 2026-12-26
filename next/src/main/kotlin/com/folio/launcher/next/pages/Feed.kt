package com.folio.launcher.next.pages

import com.folio.launcher.FolioApp
import com.folio.launcher.feed.FeedCard
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.channelFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.launch
import kotlinx.serialization.Serializable

@Serializable
internal data class CardRow(
    val id: String, val title: String, val body: String, val meta: String, val new: Boolean,
    /** "" when the card has no button. */
    val action: String,
)

@Serializable
internal data class CardGroup(val label: String, val cards: List<CardRow>)

@Serializable
internal data class FeedLead(val title: String = "", val body: String = "", val meta: String = "", val card: CardRow? = null)

@Serializable
internal data class FeedSlice(
    val why: String = "",
    val heading: String = "",
    val read: String = "",
    val failed: Boolean = false,
    val lead: FeedLead = FeedLead(),
    val groups: List<CardGroup> = emptyList(),
)

private val heading = DateTimeFormatter.ofPattern("EEEE d MMMM", Locale.UK)
private val clock = DateTimeFormatter.ofPattern("HH:mm")

/** Opagent's plates cut a title at three lines and a body at four; these are about as much, so a row stays a row. */
private const val TITLE = 120
private const val BODY = 180

private fun String.short(n: Int) =
    if (length <= n) this else substring(0, if (this[n - 1].isHighSurrogate()) n - 1 else n).trimEnd() + "…"

private fun row(card: FeedCard, whole: Boolean = false) = CardRow(
    card.id, if (whole) card.title else card.title.short(TITLE),
    card.body.orEmpty().let { if (whole) it else it.short(BODY) }, card.meta.orEmpty(), card.state == "new",
    if (card.action != null) card.actionLabel.orEmpty() else "",
)

internal fun feedSlices(app: FolioApp): Flow<FeedSlice> {
    if (trial) return flow { emit(FeedSlice(why = TRIAL_WHY)) }
    return channelFlow {
        val hub = app.hub.saved()
        if (hub.address.isEmpty() || !hub.tokenSet) {
            send(FeedSlice(why = "Feed comes from your hub. Set it in Settings › Hub."))
            return@channelFlow
        }
        val store = app.feed
        launch { Shown.active("feed").collectLatest { if (it) store.refresh() } }
        store.state.collectLatest { state ->
            val groups = state.items.groupBy { it.kind }
            val sales = groups["sales"]?.firstOrNull()
            val you = groups["you"].orEmpty().size
            val failed = state.failedAt != null
            val time = state.fetchedAt?.let { clock.format(Instant.ofEpochMilli(it).atZone(ZoneId.systemDefault())) }
            // Every cached card, as Opagent's page has them: the hub sends at most a hundred.
            val shown = listOf("you" to "Needs you", "update" to "Updates", "learn" to "Learn").mapNotNull { (kind, label) ->
                val cards = groups[kind] ?: return@mapNotNull null
                CardGroup(label, cards.take(if (kind == "learn") 1 else cards.size).map { row(it) })
            }
            send(
                FeedSlice(
                    heading = heading.format(LocalDate.now()),
                    read = time?.let { if (failed) "Couldn't refresh · $it" else it }.orEmpty(),
                    failed = failed,
                    lead = when {
                        failed && time == null -> FeedLead("Couldn't reach your hub")
                        groups.isEmpty() && time == null -> FeedLead("Reading your hub…")
                        groups.isEmpty() -> FeedLead("Nothing new", "Cards arrive from your hub.")
                        sales != null -> FeedLead(sales.title, sales.body.orEmpty(), sales.meta.orEmpty(), row(sales, whole = true))
                        you > 0 -> FeedLead(you.toString(), if (you == 1) "thing needs you" else "things need you")
                        else -> FeedLead("Nothing needs you")
                    },
                    groups = shown,
                ),
            )
        }
    }.distinctUntilChanged()
}
