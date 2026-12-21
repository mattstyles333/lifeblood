package com.folio.launcher.home

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.tween
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.currentStateAsState
import com.folio.launcher.FolioApp
import com.folio.launcher.feed.FeedCard
import com.folio.launcher.ui.*
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

private const val CollapseMs = 200

@Composable
internal fun FeedPage(visible: Boolean, open: (String) -> Unit) {
    val app = LocalContext.current.applicationContext as FolioApp
    val store = app.feed
    val state by store.state.collectAsState()
    val lifecycle by LocalLifecycleOwner.current.lifecycle.currentStateAsState()
    val active = visible && lifecycle == Lifecycle.State.RESUMED
    val connected by produceState(true, active) {
        val hub = app.hub.saved()
        value = hub.address.isNotEmpty() && hub.tokenSet
        if (active && value) store.refresh()
    }
    val list = rememberLazyListState()
    val scope = rememberCoroutineScope()
    val closing = remember { mutableStateListOf<String>() }
    // The hub supplies priority descending, newest first within each priority.
    val groups = remember(state.items, connected) {
        if (connected) state.items.groupBy { it.kind } else emptyMap()
    }
    val sales = groups["sales"]?.firstOrNull()
    val count = groups["you"].orEmpty().size
    val failed = connected && state.failedAt != null
    val time = state.fetchedAt?.let {
        Instant.ofEpochMilli(it).atZone(ZoneId.systemDefault()).format(DateTimeFormatter.ofPattern("HH:mm"))
    }
    val date = LocalDate.now().format(DateTimeFormatter.ofPattern("EEEE d MMMM", Locale.UK))
    LazyColumn(Modifier.fillMaxSize().safeDrawingPadding().padding(16.dp, 24.dp, 16.dp, 16.dp), state = list) {
        item("header") {
            LifeHeader(date) {
                if (connected && time != null) Text(if (failed) "Couldn't refresh · $time" else time,
                    Modifier.lifeInset(), style = LifeMetaStyle, color = FrostMute)
            }
            Spacer(Modifier.height(24.dp))
        }
        item("lead") {
            when {
                !connected -> LifeLead(title = "Feed comes from your hub", meta = "Set it in Settings › Hub.")
                failed && time == null -> LifeLead(title = "Couldn't reach your hub")
                groups.isEmpty() -> LifeLead(title = "Nothing new", meta = "Cards arrive from your hub.")
                sales != null -> {
                    SeenWhenVisible(sales, "lead", list, active, store::markSeen)
                    val tap = sales.action?.let { Modifier.clickable(onClickLabel = sales.actionLabel) { open(it) } }
                    Box(Modifier.fillMaxWidth().then(tap ?: Modifier)) {
                        LifeLead(sales.title, sales.body, sales.meta)
                    }
                }
                count > 0 -> LifeLead(count.toString(), "things need you")
                else -> LifeLead(title = "Nothing needs you")
            }
        }
        if (failed) item("retry") { QuietButton("Retry", { store.refresh() }) }
        for ((kind, label) in listOf("you" to "Needs you", "update" to "Updates", "learn" to "Learn")) {
            val cards = groups[kind] ?: continue
            item("label:$kind") {
                Spacer(Modifier.height(24.dp))
                LifeLabel(label)
            }
            for ((index, card) in cards.take(if (kind == "learn") 1 else cards.size).withIndex()) {
                val key = "card:${card.id}"
                if (index > 0) item("gap:${card.id}") { Spacer(Modifier.height(12.dp)) }
                item(key) {
                    val done = card.id in closing
                    SeenWhenVisible(card, key, list, active && !done, store::markSeen)
                    AnimatedVisibility(!done, exit = shrinkVertically(tween(CollapseMs), shrinkTowards = Alignment.Top)) {
                        FeedPlate(card, open) {
                            if (card.id in closing) return@FeedPlate
                            closing.add(card.id)
                            scope.launch {
                                try {
                                    delay(CollapseMs.toLong())
                                } finally {
                                    // A page change during collapse still honours the press.
                                    store.dismiss(card.id)
                                    closing.remove(card.id)
                                }
                            }
                        }
                    }
                }
            }
        }
        if (groups.isNotEmpty()) item("end") {
            Text("That's everything.", Modifier.lifeInset().padding(top = 24.dp),
                style = LifeMetaStyle, color = FrostMute)
        }
    }
}

@Composable
private fun SeenWhenVisible(card: FeedCard, key: String, list: LazyListState, active: Boolean, seen: (String) -> Unit) {
    if (!active || card.state != "new") return
    val fullyVisible by remember(list, key) {
        derivedStateOf {
            val layout = list.layoutInfo
            layout.visibleItemsInfo.any {
                it.key == key && it.offset >= layout.viewportStartOffset &&
                    it.offset + it.size <= layout.viewportEndOffset
            }
        }
    }
    if (fullyVisible) LaunchedEffect(card.id) {
        delay(1000)
        seen(card.id)
    }
}

@Composable
private fun FeedPlate(card: FeedCard, open: (String) -> Unit, dismiss: () -> Unit) {
    LifePlate {
        Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            if (card.meta != null || card.state == "new") Row(
                horizontalArrangement = Arrangement.spacedBy(4.dp), verticalAlignment = Alignment.CenterVertically,
            ) {
                if (card.state == "new") Box(Modifier.size(6.dp).background(PrintInk, CircleShape)
                    .semantics { stateDescription = "New" })
                card.meta?.let { Text(it, style = LifeMetaStyle, color = FrostMute) }
            }
            Text(card.title, style = LifeRowStyle, color = PrintInk, maxLines = 3, overflow = TextOverflow.Ellipsis)
            card.body?.let {
                Text(it, style = LifeMetaStyle, color = FrostMute, maxLines = 4, overflow = TextOverflow.Ellipsis)
            }
            Row(Modifier.fillMaxWidth()) {
                Box(Modifier.weight(1f)) {
                    if (card.action != null && card.actionLabel != null) {
                        QuietButton(card.actionLabel, { open(card.action) }, insetStart = true)
                    }
                }
                QuietButton("Done", dismiss)
            }
        }
    }
}
