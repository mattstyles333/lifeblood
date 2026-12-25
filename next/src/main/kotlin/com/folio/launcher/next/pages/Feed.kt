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
    val more: Boolean = false,
)

private const val CARDS = 30
private val heading = DateTimeFormatter.ofPattern("EEEE d MMMM", Locale.UK)
private val clock = DateTimeFormatter.ofPattern("HH:mm")

private fun row(card: FeedCard) = CardRow(
    card.id, card.title, card.body.orEmpty(), card.meta.orEmpty(), card.state == "new",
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
            var left = CARDS
            val shown = listOf("you" to "Needs you", "update" to "Updates", "learn" to "Learn").mapNotNull { (kind, label) ->
                val cards = groups[kind] ?: return@mapNotNull null
                val part = cards.take(minOf(left, if (kind == "learn") 1 else cards.size))
                left -= part.size
                if (part.isEmpty()) null else CardGroup(label, part.map(::row))
            }
            send(
                FeedSlice(
                    heading = heading.format(LocalDate.now()),
                    read = time?.let { if (failed) "Couldn't refresh · $it" else it }.orEmpty(),
                    failed = failed,
                    lead = when {
                        failed && time == null -> FeedLead("Couldn't reach your hub")
                        groups.isEmpty() -> FeedLead("Nothing new", "Cards arrive from your hub.")
                        sales != null -> FeedLead(sales.title, sales.body.orEmpty(), sales.meta.orEmpty(), row(sales))
                        you > 0 -> FeedLead(you.toString(), "things need you")
                        else -> FeedLead("Nothing needs you")
                    },
                    groups = shown,
                    more = (groups["you"].orEmpty().size + groups["update"].orEmpty().size) > CARDS,
                ),
            )
        }
    }.distinctUntilChanged()
}
