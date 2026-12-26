package com.folio.launcher.feed

import com.folio.launcher.handover.Handover
import android.util.AtomicFile
import androidx.core.util.writeBytes
import com.folio.launcher.FolioApp
import com.folio.launcher.hub.*
import java.io.File
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*
import kotlinx.serialization.*
import kotlinx.serialization.json.*

@Serializable
internal data class FeedCard(
    val id: String, val kind: String, val title: String,
    val body: String? = null, val meta: String? = null, val action: String? = null,
    @SerialName("action_label") val actionLabel: String? = null,
    val priority: Int, val at: String, val state: String,
)

@Serializable
internal data class FeedState(
    val items: List<FeedCard> = emptyList(),
    val fetchedAt: Long? = null,
    val failedAt: Long? = null,
)

internal class FeedStore(private val app: FolioApp, private val queue: HubEventsStore) {
    private val file = AtomicFile(File(app.filesDir, "hub_feed.json"))
    private val api = CardsApi(app)
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private var flight: Job? = null
    private val current = MutableStateFlow(runCatching {
        overlay(Json.decodeFromString<FeedState>(file.readFully().decodeToString()))
    }.getOrDefault(FeedState()))
    val state: StateFlow<FeedState> = current.asStateFlow()

    @Synchronized fun refresh(): Job {
        flight?.takeIf { it.isActive }?.let { return it }
        return scope.launch {
            app.hub.readFeed {
                ensureActive()
                accept(api.fetchCards())
            }
        }.also { flight = it }
    }

    @Synchronized private fun accept(result: CardsResult) {
        val now = System.currentTimeMillis()
        publish(when (result) {
            is CardsResult.Success -> overlay(FeedState(result.items, fetchedAt = now))
            is CardsResult.Failed -> current.value.copy(failedAt = now)
        })
    }

    fun dismiss(id: String) = change(id, "dismissed")
    fun markSeen(id: String) = change(id, "seen")

    @Synchronized private fun change(id: String, next: String) {
        val old = current.value
        val card = old.items.firstOrNull { it.id == id } ?: return
        if (card.state == next) return
        if (!Handover.mayWork()) {
            // `seen` happens by itself; only a dismiss is a press.
            if (next == "dismissed") Handover.say()
            return
        }
        app.hub.recordCard(id, next)
        publish(old.copy(items = old.items.mapNotNull {
            if (it.id != id) it else if (next == "dismissed") null else it.copy(state = next)
        }))
    }

    private fun overlay(base: FeedState): FeedState {
        val pending = queue.pending(Int.MAX_VALUE).mapNotNull { event ->
            if (event["type"] != JsonPrimitive("card_state")) return@mapNotNull null
            val data = event.getValue("data").jsonObject
            data.getValue("card_id").jsonPrimitive.content to data.getValue("state").jsonPrimitive.content
        }.toMap()
        return base.copy(items = base.items.mapNotNull {
            when (pending[it.id]) {
                "dismissed" -> null
                "seen" -> it.copy(state = "seen")
                else -> it
            }
        })
    }

    private fun publish(value: FeedState) {
        current.value = value
        scope.launch { persist(value) }
    }

    @Synchronized private fun persist(value: FeedState) {
        if (current.value === value) runCatching {
            file.writeBytes(Json.encodeToString(value).encodeToByteArray())
        }
    }

    @Synchronized fun clear() {
        flight?.cancel()
        current.value = FeedState()
        file.delete()
    }
}
