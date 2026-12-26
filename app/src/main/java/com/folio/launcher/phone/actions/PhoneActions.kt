package com.folio.launcher.phone.actions

import com.folio.launcher.quiet.quiet
import android.content.Context
import com.folio.launcher.power.a11y.GlobalAction
import com.folio.launcher.power.a11y.ScreenReadAction
import com.folio.launcher.power.a11y.ScrollAction
import com.folio.launcher.power.a11y.TapAction
import com.folio.launcher.power.a11y.TypeAction
import com.folio.launcher.power.shizuku.BtSetAction
import com.folio.launcher.power.shizuku.ForceStopAction
import com.folio.launcher.power.shizuku.ShellAction
import com.folio.launcher.power.shizuku.WifiSetAction
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.TimeoutCancellationException
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeout
import kotlinx.serialization.json.JsonObject

/** The one registry of hub actions: later slices add a line each. */
internal object PhoneActions {
    val idPattern = Regex("[a-z0-9_]{1,40}")

    private val registry: List<PhoneAction> = listOf(
        StateAction,
        LocationAction,
        NotificationsReadAction,
        AppsListAction,
        UsageTodayAction,
        CalendarReadAction,
        RingerSetAction,
        DndSetAction,
        VolumeSetAction,
        OpenPageAction,
        OpenAppAction,
        OpenUrlAction,
        NotifyAction,
        VibrateAction,
        TorchAction,
        SpeakAction,
        MediaAction,
        TimerStartAction,
        AlarmSetAction,
        NotificationReplyAction,
        ContactsFindAction,
        CallsRecentAction,
        SmsRecentAction,
        BtDevicesAction,
        WifiInfoAction,
        BrightnessSetAction,
        CalendarAddAction,
        SmsSendAction,
        CallStartAction,
        ScreenReadAction,
        TapAction,
        TypeAction,
        ScrollAction,
        GlobalAction,
        ShellAction,
        ForceStopAction,
        WifiSetAction,
        BtSetAction,
    )

    fun all(): List<PhoneAction> = registry

    fun find(id: String): PhoneAction? = registry.firstOrNull { it.id == id }
}

/**
 * Runs one action at most once: NonCancellable with the action's own time limit (10 s, or 20 s
 * for Shizuku's shell). A timeout is `timeout`; any thrown failure is a short `failed:<short>` code.
 */
internal suspend fun runAction(context: Context, action: PhoneAction, args: JsonObject): ActionResult = try {
    withContext(NonCancellable) {
        withTimeout(action.timeoutMs) {
            if (action.loud(context, args) && quiet(context)) ActionResult.error("refused:quiet") else action.run(context, args)
        }
    }
} catch (e: TimeoutCancellationException) {
    ActionResult.error("timeout")
} catch (e: CancellationException) {
    throw e
} catch (e: Exception) {
    ActionResult.error("failed:" + shortName(e))
}

private fun shortName(error: Throwable): String =
    error.javaClass.simpleName.lowercase()
        .filter { it.isLetterOrDigit() }
        .take(24)
        .ifEmpty { "error" }
