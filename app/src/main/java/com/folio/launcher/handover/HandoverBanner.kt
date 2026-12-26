package com.folio.launcher.handover

import android.content.Intent
import android.net.Uri
import android.provider.Settings
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.waitForUpOrCancellation
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.onClick
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import com.folio.launcher.ui.PrintInk
import com.folio.launcher.ui.VoidBlack
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

private const val HOLD_MS = 800L

/** Opagent's word on who is in charge, on Home and Settings. Nothing is drawn while Opagent works. */
@Composable
internal fun HandoverBanner(modifier: Modifier = Modifier) {
    if (Handover.role != HandoverRole.GIVER) return
    remember { Handover.record() }
    val record by Handover.records.collectAsState()
    val state = record?.state
    if (state == HandoverState.ACTIVE) return
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var installed by remember { mutableStateOf(Handover.takerInstalled()) }
    LifecycleEventEffect(Lifecycle.Event.ON_RESUME) { installed = Handover.takerInstalled() }

    fun takeOver() {
        scope.launch {
            val outcome = withContext(Dispatchers.IO) {
                Handover.apply(HandoverEvent.TakeOver(Handover.takerInstalled()))
            }
            installed = Handover.takerInstalled()
            if (outcome is HandoverOutcome.Done) {
                HandoverNotice.update(context, false, unreadable = false, takerInstalled = installed)
            } else {
                Handover.say("Couldn't take over")
            }
        }
    }

    val title = when (state) {
        HandoverState.FROZEN -> "Lifeblood is copying"
        null -> "The hand-over record can't be read"
        else -> "Lifeblood is in charge"
    }
    val line = when {
        state == HandoverState.FROZEN -> "This ends by itself within 10 minutes if Lifeblood stops."
        state == null && installed -> "Nothing is running. Uninstall Lifeblood, then take over again here."
        state == null -> "Nothing is running."
        installed -> "To go back: in Lifeblood, open Settings and hold Go back to Opagent."
        else -> "Lifeblood is gone. What it hadn't sent went with it."
    }
    Column(
        modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .background(VoidBlack.copy(alpha = 0.94f))
            .border(1.dp, Color.White.copy(alpha = 0.12f), RoundedCornerShape(14.dp))
            // Presses on the card don't reach the home behind it.
            .pointerInput(Unit) { awaitEachGesture { awaitFirstDown().consume() } }
            .padding(16.dp),
    ) {
        Text(title, color = PrintInk, fontSize = 16.sp)
        if (line != null) {
            Spacer(Modifier.height(4.dp))
            Text(line, color = PrintInk.copy(alpha = 0.7f), fontSize = 13.sp)
        }
        when {
            state == HandoverState.FROZEN -> Unit
            !installed -> HoldAction("Take over again", "Hold to take over again", ::takeOver)
            state == HandoverState.HANDED -> BannerButton(
                "Open Lifeblood",
                Modifier.clickable(role = Role.Button) {
                    runCatching {
                        // Disabled, it has nothing to launch: its App info can enable it again.
                        context.startActivity(
                            context.packageManager.getLaunchIntentForPackage(LIFEBLOOD_PACKAGE)
                                ?: Intent(
                                    Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                                    Uri.fromParts("package", LIFEBLOOD_PACKAGE, null),
                                ).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                        )
                    }
                },
            )
        }
    }
}

/** Held [HOLD_MS] by a finger; TalkBack and Switch Access get a plain action. */
@Composable
private fun HoldAction(label: String, hint: String, act: () -> Unit) {
    val current by rememberUpdatedState(act)
    BannerButton(
        hint,
        Modifier
            .semantics(mergeDescendants = true) {
                role = Role.Button
                onClick(label = label) {
                    current()
                    true
                }
            }
            .pointerInput(Unit) {
                awaitEachGesture {
                    awaitFirstDown().consume()
                    // A lift or a slide off ends the wait; running out of time is the hold.
                    val ended = withTimeoutOrNull(HOLD_MS) {
                        waitForUpOrCancellation()
                        true
                    }
                    if (ended == null) current()
                }
            },
    )
}

@Composable
private fun BannerButton(text: String, modifier: Modifier) {
    Spacer(Modifier.height(10.dp))
    Box(
        modifier
            .fillMaxWidth()
            .heightIn(min = 48.dp)
            .clip(RoundedCornerShape(10.dp))
            .background(Color.White.copy(alpha = 0.10f)),
        contentAlignment = Alignment.Center,
    ) {
        Text(text, color = PrintInk, fontSize = 15.sp)
    }
}
