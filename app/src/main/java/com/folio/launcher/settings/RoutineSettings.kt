package com.folio.launcher.settings

import com.folio.launcher.hub.HubConfig
import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.net.toUri
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import com.folio.launcher.FolioApp
import com.folio.launcher.notify.SoundChannels
import com.folio.launcher.notify.SoundRole
import com.folio.launcher.routine.todayRows
import com.folio.launcher.ui.PrintInk

@Composable
internal fun ColumnScope.RoutineSettings(accent: Color, connected: Boolean, back: () -> Unit) {
    val context = LocalContext.current
    val app = context.applicationContext as FolioApp
    val engine = app.routine
    val store = engine.store
    val config by app.hubConfig.state.collectAsState()
    val routine = config?.routine
    store.revision.collectAsState().value
    val allowed = engine.allowed()
    val exact = engine.exact()
    val request = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { engine.replan() }
    LifecycleEventEffect(Lifecycle.Event.ON_RESUME) { engine.replan() }
    fun open(intent: Intent) {
        runCatching { context.startActivity(intent) }.onFailure {
            context.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, "package:${app.packageName}".toUri()))
        }
    }

    Text("Routine", color = PrintInk, fontFamily = FontFamily.Serif, fontWeight = FontWeight.Light, fontSize = 28.sp)
    Spacer(Modifier.height(28.dp))
    Column(Modifier.weight(1f).verticalScroll(rememberScrollState())) {
        val exactTimes: @Composable () -> Unit = {
            SettingsRow("Exact times", if (exact) "Allowed" else "Nudges can be up to ~10 min late — tap to allow exact times") {
                open(Intent(Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM, "package:${app.packageName}".toUri()))
            }
        }
        if (!exact) exactTimes()
        val summary = routineSummary(connected, routine)
        SwitchRow("Routine nudges", summary, store.enabled, accent, true, "routine", engine::enable)
        config?.let { current ->
            SectionLabel("Today")
            for ((label, detail) in engine.todayRows(current)) {
                SettingsRow(label, detail, enabled = false) {}
            }
        }
        SectionLabel("Permissions")
        SettingsRow("Notifications", if (allowed) "Allowed" else "Tap to allow") {
            val needsPermission = Build.VERSION.SDK_INT >= 33 &&
                app.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
            if (needsPermission && !store.askedForNotifications) {
                store.askedForNotifications = true
                request.launch(Manifest.permission.POST_NOTIFICATIONS)
            } else if (needsPermission) {
                open(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, app.packageName))
            } else {
                open(Intent(Settings.ACTION_CHANNEL_NOTIFICATION_SETTINGS)
                    .putExtra(Settings.EXTRA_APP_PACKAGE, app.packageName)
                    .putExtra(Settings.EXTRA_CHANNEL_ID, SoundChannels.id(SoundRole.Nudge)))
            }
        }
        if (exact) exactTimes()
    }
    SettingsBack(accent, back)
}

/** The nudge switch's own line. */
internal fun routineSummary(connected: Boolean, routine: HubConfig.Routine?): String = when {
    !connected -> "Routine comes from your hub. Connect your hub in Settings."
    routine == null || routine.items.isEmpty() -> "No routine set."
    else -> "Bed by ${routine.bedBy} · wake ${routine.wakeWindow.joinToString("–")}"
}
