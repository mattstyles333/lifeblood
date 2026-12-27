package com.folio.launcher.hub

import com.folio.launcher.FolioApp
import com.folio.launcher.feed.FeedCard
import java.net.SocketTimeoutException
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.first
import kotlinx.serialization.json.*
import okhttp3.Request

internal sealed interface CardsResult {
    class Success(val items: List<FeedCard>) : CardsResult
    class Failed(val code: Int) : CardsResult
}

internal class CardsApi(private val app: FolioApp) {
    private val client by lazy { HubClient().http }
    private val json = Json { ignoreUnknownKeys = true }
    private val kinds = setOf("sales", "you", "update", "learn")

    suspend fun fetchCards(limit: Int = 100): CardsResult = withContext(Dispatchers.IO) {
        try {
            val prefs = app.prefsStore.data.first()
            val address = prefs.hubAddress
            if (HubProtocol.parseAddress(address) != address || prefs.hubToken.isBlank()) {
                return@withContext CardsResult.Failed(0)
            }
            val request = Request.Builder().url("$address/v1/cards?limit=${limit.coerceIn(1, 200)}")
                .header("Authorization", "Bearer ${prefs.hubToken}").build()
            client.newCall(request).execute().use { response ->
                if (response.code != 200) return@withContext CardsResult.Failed(response.code)
                val root = json.parseToJsonElement(response.body.string()).jsonObject
                CardsResult.Success(root.getValue("items").jsonArray.mapNotNull { item ->
                    if (item.jsonObject["kind"]?.jsonPrimitive?.content in kinds)
                        json.decodeFromJsonElement<FeedCard>(item) else null
                })
            }
        } catch (e: SocketTimeoutException) {
            CardsResult.Failed(408)
        } catch (e: Exception) {
            currentCoroutineContext().ensureActive()
            CardsResult.Failed(0)
        }
    }
}
