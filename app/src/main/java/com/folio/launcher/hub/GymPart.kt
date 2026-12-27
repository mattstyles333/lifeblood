package com.folio.launcher.hub

import com.folio.launcher.handover.Handover
import com.folio.launcher.gym.GymStore
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

internal class GymPart(made: Lazy<GymStore>) : HubSyncPart {
    private val store by made
    override val name = "gym"
    override fun requestFields(fresh: Boolean) =
        mapOf("gym_version" to JsonPrimitive(if (fresh || Handover.returnPending() || store.hasPending()) null else store.state.value?.version))

    override fun beforeAck(response: JsonObject, sent: List<JsonObject>) {
        if (sent.any { (it["type"] as? JsonPrimitive)?.content?.startsWith("gym_") == true }) {
            store.cache(response.getValue("gym") as JsonObject)
        }
    }

    override suspend fun apply(response: JsonObject, fresh: Boolean) {
        (response["gym"] as? JsonObject)?.let(store::replace)
    }
}
