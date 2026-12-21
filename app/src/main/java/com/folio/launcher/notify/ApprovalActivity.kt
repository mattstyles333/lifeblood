package com.folio.launcher.notify

import android.app.Activity
import android.os.Bundle
import com.folio.launcher.FolioApp
import com.folio.launcher.hub.HubScheduler
import com.folio.launcher.hub.PENDING_ANY_DESTINATION
import com.folio.launcher.phone.actions.ActionKind
import com.folio.launcher.phone.actions.HubControl
import com.folio.launcher.phone.actions.PhoneActions
import com.folio.launcher.phone.actions.runAction
import java.time.Instant
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject

/**
 * No-UI approval handler (`exported=false`, translucent). Started only through the
 * notification's nonce-checked PendingIntent.getActivity. Send claims the awaiting receipt,
 * runs the action at most once (NonCancellable, its time limit; call_start starts ACTION_CALL
 * from this foreground activity) and records done/failed with data; Cancel or a tap at/after
 * expiry records failed `not_approved`. Never logs recipient, text or command.
 */
class ApprovalActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val app = application as? FolioApp
        if (app == null || app.safeMode) {
            finish()
            return
        }
        val outboxId = intent?.getStringExtra(Approvals.EXTRA_OUTBOX_ID)
        val nonce = intent?.getStringExtra(Approvals.EXTRA_NONCE)
        if (outboxId == null || nonce == null || !Approvals.checkNonce(this, outboxId, nonce)) {
            finish()
            return
        }
        val decision = intent.getStringExtra(Approvals.EXTRA_DECISION)
        val expiresMs = intent.getLongExtra(Approvals.EXTRA_EXPIRES_MS, 0L)
        val actionId = intent.getStringExtra(Approvals.EXTRA_ACTION)
        val argsJson = intent.getStringExtra(Approvals.EXTRA_ARGS)
        val action = actionId?.let { PhoneActions.find(it) }
        val args = runCatching {
            Json.parseToJsonElement(argsJson ?: "{}") as? JsonObject
        }.getOrNull()
        val phoneNowMs = System.currentTimeMillis()
        val nowIso = Instant.ofEpochMilli(phoneNowMs).toString()
        val hubNowMs = app.hubOrNull?.serverNow()?.toEpochMilli() ?: phoneNowMs
        val destination = app.hub.destinationKey.ifBlank { PENDING_ANY_DESTINATION }
        val control = HubControl(this)
        val recentId = action?.id ?: actionId?.take(40) ?: "unknown"

        val chosen = action?.takeIf { it.kind == ActionKind.Send }
        val argError = if (args == null) "bad_args" else chosen?.argError(this, args)
        val refusal: String? = when {
            decision != Approvals.DECISION_SEND -> "not_approved"
            hubNowMs >= expiresMs -> "not_approved"
            chosen == null -> "unknown_action"
            !control.enabled() -> "off:hub_control"
            chosen.needs(this).isNotEmpty() -> "needs:${chosen.needs(this).first()}"
            argError != null -> argError
            else -> null
        }

        if (refusal != null || chosen == null || args == null) {
            val code = refusal ?: "not_approved"
            val resolved = app.receipts.resolveAwaiting(outboxId) { receipt ->
                receipt.copy(
                    result = "failed",
                    at = nowIso,
                    pendingFor = destination,
                    data = null,
                    error = code,
                )
            }
            if (resolved) {
                control.recordRecent(receiptAction(app, outboxId) ?: recentId, code)
                requestAck(app)
            }
            Approvals.clear(this, outboxId)
            finish()
            return
        }

        // Claim as running (not acked): a sync during the run cannot ack it; process death turns
        // running older than the action's time limit + 30 s into failed:interrupted.
        val claimed = app.receipts.resolveAwaiting(outboxId) { receipt ->
            receipt.copy(
                result = "running",
                at = nowIso,
                pendingFor = null,
                data = null,
                error = null,
            )
        }
        if (!claimed) {
            Approvals.clear(this, outboxId)
            finish()
            return
        }
        Approvals.clear(this, outboxId)
        // Run on an application-lifetime coroutine; the activity stays alive until the action
        // resolves so call_start starts ACTION_CALL from a foreground activity.
        CoroutineScope(SupervisorJob() + Dispatchers.IO).launch {
            try {
                val result = runAction(this@ApprovalActivity, chosen, args)
                val at = Instant.now().toString()
                app.receipts.mutate { receipts ->
                    val current = receipts[outboxId] ?: return@mutate
                    receipts[outboxId] = if (result.error != null) {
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
                HubControl(app.applicationContext).recordRecent(chosen.id, result.error ?: "done")
                requestAck(app)
            } finally {
                runOnUiThread { finish() }
            }
        }
    }

    private fun receiptAction(app: FolioApp, outboxId: String): String? =
        runCatching { app.receipts.get(outboxId)?.action }.getOrNull()

    private fun requestAck(app: FolioApp) {
        runCatching { HubScheduler.enqueueWake(app.applicationContext, "ack") }
    }
}
