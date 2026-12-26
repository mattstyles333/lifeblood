package com.folio.launcher.notify

import com.folio.launcher.handover.Handover
import android.app.Activity
import android.os.Bundle
import com.folio.launcher.FolioApp
import com.folio.launcher.hub.HubScheduler
import com.folio.launcher.hub.PENDING_ANY_DESTINATION
import com.folio.launcher.phone.actions.ActionKind
import com.folio.launcher.phone.actions.ActionResult
import com.folio.launcher.phone.actions.CallStartAction
import com.folio.launcher.phone.actions.HubControl
import com.folio.launcher.phone.actions.PhoneActions
import com.folio.launcher.phone.actions.runAction
import java.time.Instant
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject

/**
 * No-UI approval handler (`exported=false`, translucent). Started only through the
 * notification's nonce-checked PendingIntent.getActivity. Send claims the awaiting receipt and
 * runs the action at most once (NonCancellable, its time limit); Cancel or a tap at/after expiry
 * records failed `not_approved`. `argError` runs off the main thread and is skipped for Cancel.
 * For `call_start`, ACTION_CALL starts from this foreground activity and then it finishes; any
 * other send hands off to a process-lifetime coroutine and finishes at once. Never logs
 * recipient, text or command.
 */
class ApprovalActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val app = application as? FolioApp
        // A closed gate just closes: no refusal is written.
        if (app == null || app.safeMode || !Handover.mayWork()) {
            if (Handover.restarting) Handover.say()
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

        fun refuseSync(code: String) {
            recordFailure(app, outboxId, destination, nowIso, control, receiptAction(app, outboxId) ?: recentId, code)
            Approvals.clear(this, outboxId)
            finish()
        }

        // Cancel and expiry need no argError; skip it entirely.
        if (decision != Approvals.DECISION_SEND || hubNowMs >= expiresMs) {
            refuseSync("not_approved")
            return
        }
        val chosen = action?.takeIf { it.kind == ActionKind.Send }
        val syncRefusal: String? = when {
            chosen == null -> "unknown_action"
            !control.enabled() -> "off:hub_control"
            chosen.needs(this).isNotEmpty() -> "needs:${chosen.needs(this).first()}"
            args == null -> "bad_args"
            else -> null
        }
        if (syncRefusal != null || chosen == null || args == null) {
            refuseSync(syncRefusal ?: "bad_args")
            return
        }

        if (chosen.id == CallStartAction.id) {
            // ACTION_CALL needs this foreground activity, so it stays alive only until the call
            // starts; validation, argError and receipt writes happen off the main thread.
            CoroutineScope(SupervisorJob() + Dispatchers.IO).launch {
                var result: ActionResult? = null
                try {
                    val argError = chosen.argError(app.applicationContext, args)
                    if (argError != null) {
                        recordFailure(app, outboxId, destination, nowIso, control, chosen.id, argError)
                        Approvals.clear(app, outboxId)
                        return@launch
                    }
                    if (!claimRunning(app, outboxId, nowIso)) {
                        if (!Handover.mayWork()) Handover.say()
                        Approvals.clear(app, outboxId)
                        return@launch
                    }
                    Approvals.clear(app, outboxId)
                    result = withContext(Dispatchers.Main.immediate) {
                        runAction(this@ApprovalActivity, chosen, args)
                    }
                } finally {
                    runOnUiThread { finish() }
                }
                result?.let { recordResult(app, outboxId, destination, chosen.id, it) }
            }
            return
        }

        // Other sends: hand off to a process-lifetime coroutine and finish straight away.
        Approvals.clear(this, outboxId)
        finish()
        val appContext = app.applicationContext
        CoroutineScope(SupervisorJob() + Dispatchers.IO).launch {
            val argError = chosen.argError(appContext, args)
            if (argError != null) {
                recordFailure(app, outboxId, destination, nowIso, control, chosen.id, argError)
                Approvals.clear(app, outboxId)
                return@launch
            }
            if (!claimRunning(app, outboxId, nowIso)) {
                if (!Handover.mayWork()) Handover.say()
                Approvals.clear(app, outboxId)
                return@launch
            }
            val result = runAction(appContext, chosen, args)
            recordResult(app, outboxId, destination, chosen.id, result)
        }
    }

    private fun claimRunning(app: FolioApp, outboxId: String, nowIso: String): Boolean =
        app.receipts.resolveAwaiting(outboxId) { receipt ->
            receipt.copy(
                result = "running",
                at = nowIso,
                pendingFor = null,
                data = null,
                error = null,
            )
        }

    private fun recordFailure(
        app: FolioApp,
        outboxId: String,
        destination: String,
        nowIso: String,
        control: HubControl,
        actionId: String,
        code: String,
    ) {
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
            control.recordRecent(actionId, code)
            requestAck(app)
        }
    }

    private fun recordResult(
        app: FolioApp,
        outboxId: String,
        destination: String,
        actionId: String,
        result: ActionResult,
    ) {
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
        HubControl(app.applicationContext).recordRecent(actionId, result.error ?: "done")
        requestAck(app)
    }

    private fun receiptAction(app: FolioApp, outboxId: String): String? =
        runCatching { app.receipts.get(outboxId)?.action }.getOrNull()

    private fun requestAck(app: FolioApp) {
        runCatching { HubScheduler.enqueueWake(app.applicationContext, "ack") }
    }
}
