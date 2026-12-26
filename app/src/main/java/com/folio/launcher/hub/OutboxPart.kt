package com.folio.launcher.hub

import com.folio.launcher.handover.Handover
import android.os.SystemClock
import com.folio.launcher.FolioApp
import com.folio.launcher.notify.Approvals
import com.folio.launcher.notify.HubNotices
import com.folio.launcher.phone.AgentHands
import com.folio.launcher.phone.LayoutSetTool
import com.folio.launcher.phone.PhoneTools
import com.folio.launcher.phone.SettingsSetTool
import com.folio.launcher.phone.actions.ActionKind
import com.folio.launcher.phone.actions.ActionModule
import com.folio.launcher.phone.actions.ApprovalPrep
import com.folio.launcher.phone.actions.HubControl
import com.folio.launcher.phone.actions.PhoneActions
import com.folio.launcher.phone.actions.runAction
import java.time.Instant
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/**
 * Hub outbox items and their receipts. Receipts keep result codes and data/error across restarts
 * and reconnect for replay protection; an approval's recipient, text or command lives only in its
 * PendingIntent extras and posted notification, never in the receipt file. `do` items run through
 * [PhoneActions], at most once under NonCancellable with a time limit; send actions wait as
 * `awaiting` until the owner taps Send or Cancel on the phone.
 */
internal class OutboxPart(private val app: FolioApp) : HubSyncPart {
    override val name = "outbox"
    private val validId = Regex("[A-Za-z0-9_.:-]{1,64}")
    private val receipts get() = app.receipts
    private var sent = emptySet<String>()
    @Volatile
    private var ackRequested = false

    override fun takeAckRequest(): Boolean {
        val requested = ackRequested
        ackRequested = false
        return requested
    }

    override fun requestFields(fresh: Boolean): Map<String, JsonArray> {
        sent = emptySet()
        ackRequested = false
        if (fresh) return emptyMap()
        val destination = app.hub.destinationKey
        val phoneNow = Instant.now()
        // Approval expiry and pruning use the hub's server time when an anchor is available.
        val now = app.hub.serverNow() ?: phoneNow
        // An awaiting approval past its expiry is resolved here, on the next sync, as not_approved;
        // a running action past its time limit + 30 s (process death) becomes failed:interrupted.
        val expired = ArrayList<String>()
        val interrupted = ArrayList<String>()
        receipts.mutate { map ->
            for ((id, receipt) in map.toList()) {
                if (receipt.result == "awaiting" || receipt.result == "running") continue
                val expiresAt = runCatching { Instant.parse(receipt.expires) }.getOrNull() ?: continue
                if (expiresAt.plusSeconds(PRUNE_AFTER_EXPIRY_SECONDS) < now) map.remove(id)
            }
            for ((id, receipt) in map.toList()) {
                when (receipt.result) {
                    "awaiting" -> {
                        val expiresAt = runCatching { Instant.parse(receipt.expires) }.getOrNull()
                        if (expiresAt != null && now < expiresAt) continue
                        map[id] = receipt.copy(
                            result = "failed",
                            at = phoneNow.toString(),
                            pendingFor = destination,
                            data = null,
                            error = "not_approved",
                        )
                        expired += id
                    }
                    "running" -> {
                        val startedAt = runCatching { Instant.parse(receipt.at) }.getOrNull()
                        val timeoutMs = receipt.action?.let { PhoneActions.find(it)?.timeoutMs } ?: DEFAULT_ACTION_TIMEOUT_MS
                        if (startedAt != null && phoneNow < startedAt.plusMillis(timeoutMs + RUNNING_GRACE_MS)) continue
                        map[id] = receipt.copy(
                            result = "failed",
                            at = phoneNow.toString(),
                            pendingFor = destination,
                            data = null,
                            error = "failed:interrupted",
                        )
                        interrupted += id
                    }
                    else -> {
                        if (receipt.pendingFor == PENDING_ANY_DESTINATION) {
                            map[id] = receipt.copy(pendingFor = destination)
                        }
                    }
                }
            }
        }
        for (id in expired) {
            Approvals.clear(app, id)
            val action = receipts.get(id)?.action ?: "unknown"
            HubControl(app).recordRecent(action, "not_approved")
        }
        for (id in interrupted) {
            val action = receipts.get(id)?.action ?: "unknown"
            HubControl(app).recordRecent(action, "failed:interrupted")
        }

        val candidates = receipts.all().entries
            .filter { (_, receipt) ->
                receipt.pendingFor == destination &&
                    receipt.result != "awaiting" &&
                    receipt.result != "running"
            }
            .sortedBy { it.value.at }
        val acks = ArrayList<JsonObject>()
        val ids = LinkedHashSet<String>()
        var dataUsed = 0
        var deferred = false
        for ((id, receipt) in candidates) {
            if (acks.size >= MAX_ACKS_PER_REQUEST) {
                deferred = true
                break
            }
            val data = receipt.data?.let(::truncateData)
            val dataBytes = data?.let { utf8Size(it) } ?: 0
            if (data != null && dataUsed + dataBytes > MAX_ACK_DATA_BYTES) {
                deferred = true
                continue
            }
            dataUsed += dataBytes
            acks += buildJsonObject {
                put("id", id)
                put("at", receipt.at)
                put("result", receipt.result)
                if (data != null) put("data", data)
                receipt.error?.let { put("error", it.take(120)) }
            }
            ids += id
        }
        sent = ids
        if (deferred) ackRequested = true
        return mapOf("acks" to JsonArray(acks))
    }

    override suspend fun apply(response: JsonObject, fresh: Boolean) {
        if (sent.isNotEmpty()) {
            receipts.mutate { map ->
                for (id in sent) {
                    val receipt = map[id] ?: continue
                    if (receipt.pendingFor != null) {
                        map[id] = receipt.copy(pendingFor = null, data = null)
                    }
                }
            }
        }
        val server = response.time("server_time") ?: return
        val start = app.hub.requestStartMs
        // Charge the entire round trip to the deadline: a late reply or clock rollback
        // must never buy more time, including while waiting for the preference edit.
        fun upperNow() = maxOf(Instant.now(), server.plusMillis(SystemClock.elapsedRealtime() - start))
        val destination = app.hub.destinationKey
        val control = HubControl(app)
        var didDo = false
        for (element in response["outbox"] as? JsonArray ?: return) {
            val item = element as? JsonObject ?: continue
            // Closed: no receipt at all, so the hub gives the item again.
            if (!Handover.mayWork()) break
            val id = item.text("id")?.takeIf(validId::matches) ?: continue
            val kind = item.text("kind")
            if (kind != SettingsSetTool.NAME && kind != LayoutSetTool.NAME && kind != HubNotices.KIND &&
                kind != DO_KIND
            ) {
                continue
            }
            val expires = item.time("expires_at") ?: continue
            if (item["not_before"] != null && item["not_before"] != JsonNull) {
                if (server < (item.time("not_before") ?: continue)) continue
            }
            val now = upperNow()
            if (now >= expires) continue
            val previous = receipts.get(id)
            // Older than our return: the other app's to do. A finished receipt keeps its result.
            if (kind != HubNotices.KIND && previous?.result != "done" && previous?.result != "failed" &&
                movedAway(item)
            ) {
                receipts.mutate { map ->
                    map[id] = Receipt("failed", now.toString(), expires.toString(), destination, error = "moved")
                }
                Approvals.clear(app, id)
                ackRequested = true
                continue
            }
            if (kind == DO_KIND) {
                if (previous != null) {
                    if (previous.result == "awaiting" || previous.result == "running") {
                        // Re-delivery never re-arms or re-runs; only an awaiting missing notification is posted again.
                        if (previous.result == "awaiting" && now < expires && !Approvals.isShowing(app, id)) {
                            repostApproval(item, id, expires)
                        }
                        continue
                    }
                    receipts.mutate { map ->
                        val current = map[id] ?: return@mutate
                        map[id] = current.copy(pendingFor = destination)
                    }
                    continue
                }
                if (handleNewDo(item, id, expires, destination)) didDo = true
                continue
            }
            // notify, settings_set and layout_set keep their existing behaviour.
            if (previous != null) {
                receipts.mutate { map ->
                    val current = map[id] ?: return@mutate
                    map[id] = current.copy(pendingFor = destination)
                }
                continue
            }
            // A crash after this durable claim leaves an uncertain outcome: fail, never retry.
            receipts.mutate { map ->
                map[id] = Receipt("failed", now.toString(), expires.toString(), destination)
            }
            if (kind == HubNotices.KIND) {
                if (upperNow() >= expires) {
                    receipts.mutate { map ->
                        val current = map[id] ?: return@mutate
                        map[id] = current.copy(pendingFor = null)
                    }
                    continue
                }
                val notice = HubNotices.parse(item["payload"] as? JsonObject)
                val posted = notice != null && HubNotices.post(
                    app, id, notice.title, notice.text, notice.channel, notice.action, notice.sound,
                )
                val pending = destination.takeIf { upperNow() < expires }
                receipts.mutate { map ->
                    val current = map[id] ?: return@mutate
                    map[id] = current.copy(
                        result = if (posted) "done" else "failed",
                        at = Instant.now().toString(),
                        pendingFor = pending,
                    )
                }
                continue
            }
            val args = item["payload"] as? JsonObject ?: continue
            val setter = AgentHands(app, hubLive = { upperNow() < expires })
            val tool = if (kind == SettingsSetTool.NAME) {
                SettingsSetTool(app, passHeld = { PhoneTools.hands?.passHeld?.invoke() ?: false }) { setter }
            } else {
                LayoutSetTool(app) { setter }
            }
            if (upperNow() >= expires) {
                receipts.mutate { map ->
                    val current = map[id] ?: return@mutate
                    map[id] = current.copy(pendingFor = null)
                }
                continue
            }
            val result = tool.call(args)
            val pending = destination.takeIf { upperNow() < expires }
            receipts.mutate { map ->
                val current = map[id] ?: return@mutate
                map[id] = current.copy(
                    result = if (result.isError) "failed" else "done",
                    at = Instant.now().toString(),
                    pendingFor = pending,
                )
            }
        }
        if (didDo) ackRequested = true
    }

    /** `created_at` at or before the return's hub time, and already due then. Same hub clock. */
    private fun movedAway(item: JsonObject): Boolean {
        val returned = Handover.movedBefore() ?: return false
        val due = item.time("not_before")
        if (due != null && due > returned) return false
        val created = item.time("created_at") ?: return true
        return created <= returned
    }

    /** Runs one new `do` item in the contract's check order; true when it resolved (not awaiting). */
    private suspend fun handleNewDo(item: JsonObject, id: String, expires: Instant, destination: String): Boolean {
        val payload = item["payload"] as? JsonObject
        val rawAction = payload?.text("action")
        val actionId = rawAction?.takeIf(PhoneActions.idPattern::matches)
        val argsElement = payload?.get("args")
        val args = when {
            argsElement == null || argsElement is JsonNull -> JsonObject(emptyMap())
            argsElement is JsonObject -> argsElement
            else -> null
        }
        val control = HubControl(app)
        val action = actionId?.let(PhoneActions::find)
        val missing = action?.needs(app).orEmpty()
        val prepared = if (
            control.enabled() && action != null && action.kind == ActionKind.Send &&
            missing.isEmpty() && args != null
        ) {
            action.prepareApproval(app, args)
        } else {
            null
        }
        val failure: Pair<String, String>? = when {
            !control.enabled() -> "failed" to "off:hub_control"
            action == null -> "failed" to "unknown_action"
            action.module == ActionModule.Accessibility && !control.accessibilityEnabled() ->
                "failed" to "off:accessibility"
            action.module == ActionModule.Shizuku && !control.shizukuEnabled() ->
                "failed" to "off:shizuku"
            missing.isNotEmpty() -> "failed" to "needs:${missing.first()}"
            args == null -> "failed" to "bad_args"
            action.kind == ActionKind.Send -> when (prepared) {
                is ApprovalPrep.Refused -> "failed" to prepared.code
                null -> "failed" to "bad_args"
                else -> null
            }
            else -> action.argError(app, args)?.let { "failed" to it }
        }
        val recentId = action?.id ?: actionId ?: rawAction?.take(40) ?: "unknown"
        if (failure != null) {
            val (result, code) = failure
            receipts.mutate { map ->
                map[id] = Receipt(
                    result = result,
                    at = Instant.now().toString(),
                    expires = expires.toString(),
                    pendingFor = destination,
                    error = code,
                    action = recentId,
                )
            }
            control.recordRecent(recentId, code)
            return true
        }
        val chosen = action!!
        val chosenArgs = args!!
        if (chosen.kind == ActionKind.Send) {
            val ready = prepared as ApprovalPrep.Ready
            receipts.mutate { map ->
                map[id] = Receipt(
                    result = "awaiting",
                    at = Instant.now().toString(),
                    expires = expires.toString(),
                    pendingFor = null,
                    action = chosen.id,
                )
            }
            control.recordRecent(chosen.id, "awaiting")
            val posted = Approvals.post(
                app,
                id,
                chosen,
                ready.args,
                ready.content,
                expires.toEpochMilli(),
            )
            if (!posted) {
                receipts.mutate { map ->
                    val current = map[id] ?: return@mutate
                    map[id] = current.copy(
                        result = "failed",
                        at = Instant.now().toString(),
                        pendingFor = destination,
                        error = "failed:notify",
                    )
                }
                Approvals.clear(app, id)
                control.recordRecent(chosen.id, "failed:notify")
                return true
            }
            return false
        }
        // Claim as running (not acked); a sync during the run cannot ack it. Process death leaves
        // running older than its time limit + 30 s, which requestFields resolves as failed:interrupted.
        receipts.mutate { map ->
            map[id] = Receipt(
                result = "running",
                at = Instant.now().toString(),
                expires = expires.toString(),
                pendingFor = null,
                action = chosen.id,
            )
        }
        val result = runAction(app, chosen, chosenArgs)
        val at = Instant.now().toString()
        receipts.mutate { map ->
            val current = map[id] ?: return@mutate
            map[id] = if (result.error != null) {
                current.copy(
                    result = "failed",
                    at = at,
                    pendingFor = destination,
                    data = null,
                    error = result.error,
                )
            } else {
                current.copy(
                    result = "done",
                    at = at,
                    pendingFor = destination,
                    data = result.data,
                    error = null,
                )
            }
        }
        control.recordRecent(chosen.id, result.error ?: "done")
        return true
    }

    private fun repostApproval(item: JsonObject, id: String, expires: Instant): Boolean {
        val payload = item["payload"] as? JsonObject ?: return false
        val actionId = payload.text("action")?.takeIf(PhoneActions.idPattern::matches) ?: return false
        val action = PhoneActions.find(actionId) ?: return false
        if (action.kind != ActionKind.Send) return false
        val argsElement = payload["args"]
        val args = when {
            argsElement == null || argsElement is JsonNull -> JsonObject(emptyMap())
            argsElement is JsonObject -> argsElement
            else -> return false
        }
        val prepared = action.prepareApproval(app, args) as? ApprovalPrep.Ready ?: return false
        return Approvals.post(app, id, action, prepared.args, prepared.content, expires.toEpochMilli())
    }

    /** `data` over 16 KB is cut by UTF-8 bytes of compact JSON and marked `truncated`. */
    private fun truncateData(data: JsonObject): JsonObject {
        if (utf8Size(data) <= MAX_ACK_DATA_ITEM_BYTES) return data
        val out = LinkedHashMap<String, JsonElement>()
        out["truncated"] = JsonPrimitive(true)
        for ((key, value) in data) {
            if (key == "truncated") continue
            out[key] = value
            if (utf8Size(JsonObject(out)) <= MAX_ACK_DATA_ITEM_BYTES) continue
            out.remove(key)
            if (value is JsonPrimitive && value.isString) {
                val text = value.content
                var lo = 0
                var hi = text.length
                var best: String? = null
                while (lo <= hi) {
                    val mid = (lo + hi) / 2
                    val candidate = LinkedHashMap(out).apply { put(key, JsonPrimitive(text.substring(0, mid))) }
                    if (utf8Size(JsonObject(candidate)) <= MAX_ACK_DATA_ITEM_BYTES) {
                        best = text.substring(0, mid)
                        lo = mid + 1
                    } else {
                        hi = mid - 1
                    }
                }
                if (!best.isNullOrEmpty()) out[key] = JsonPrimitive(best)
            } else if (value is JsonArray) {
                var lo = 0
                var hi = value.size
                var best = 0
                while (lo <= hi) {
                    val mid = (lo + hi) / 2
                    val candidate = LinkedHashMap(out).apply { put(key, JsonArray(value.take(mid))) }
                    if (utf8Size(JsonObject(candidate)) <= MAX_ACK_DATA_ITEM_BYTES) {
                        best = mid
                        lo = mid + 1
                    } else {
                        hi = mid - 1
                    }
                }
                if (best > 0) out[key] = JsonArray(value.take(best))
            }
        }
        val result = JsonObject(out)
        return if (utf8Size(result) <= MAX_ACK_DATA_ITEM_BYTES) {
            result
        } else {
            JsonObject(mapOf("truncated" to JsonPrimitive(true)))
        }
    }

    private fun utf8Size(element: JsonElement): Int = element.toString().toByteArray(Charsets.UTF_8).size

    private fun JsonObject.text(key: String) = (get(key) as? JsonPrimitive)?.takeIf { it.isString }?.content
    private fun JsonObject.time(key: String) = runCatching { Instant.parse(text(key)) }.getOrNull()

    private companion object {
        const val DO_KIND = "do"
        const val MAX_ACKS_PER_REQUEST = 50
        const val MAX_ACK_DATA_BYTES = 128 * 1024
        const val MAX_ACK_DATA_ITEM_BYTES = 16 * 1024
        const val PRUNE_AFTER_EXPIRY_SECONDS = 24L * 60 * 60
        const val RUNNING_GRACE_MS = 30_000L
        const val DEFAULT_ACTION_TIMEOUT_MS = 10_000L
    }
}
