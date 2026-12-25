package com.folio.launcher.settings

import android.Manifest
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.Settings
import android.text.format.DateFormat as SystemDateFormat
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.ScrollState
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.folio.launcher.data.HomeUiState
import com.folio.launcher.data.RingerController
import com.folio.launcher.hub.PhoneEventMonitors
import com.folio.launcher.phone.actions.HubControl
import com.folio.launcher.phone.actions.Needs
import com.folio.launcher.phone.actions.PhoneActions
import com.folio.launcher.power.a11y.OpagentAccessibilityService
import com.folio.launcher.power.shizuku.ShizukuState
import com.folio.launcher.search.AppPicker
import com.folio.launcher.ui.PrintInk
import com.folio.launcher.ui.PrintMute
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

private enum class PickerTarget { Protected, Messaging }

/**
 * Settings › Hub control: the phone-local master switch, what the hub can do now with a grant
 * button where one exists, the editable protected and messaging app lists (enforced by p17), and
 * the last 50 actions with time, action id and result code only. Never settable by the hub,
 * `settings_set` or device settings.
 */
@Composable
internal fun SettingsHubControlPage(
    state: HomeUiState,
    accent: Color,
    scroll: ScrollState,
    onOpenPermissions: () -> Unit = {},
    onBackToSettings: () -> Unit,
) {
    val context = LocalContext.current
    val control = remember(context) { HubControl(context) }
    var enabled by remember { mutableStateOf(control.enabled()) }
    var a11yEnabled by remember { mutableStateOf(control.accessibilityEnabled()) }
    var shizukuEnabled by remember { mutableStateOf(control.shizukuEnabled()) }
    val shizukuStatus by ShizukuState.statusFlow.collectAsState()
    var protectedApps by remember { mutableStateOf(control.protectedApps()) }
    var messagingApps by remember { mutableStateOf(control.messagingApps()) }
    var recent by remember { mutableStateOf(control.recent()) }
    var resumeTick by remember { mutableIntStateOf(0) }
    var picker by remember { mutableStateOf<PickerTarget?>(null) }

    val lifecycle = LocalLifecycleOwner.current.lifecycle
    DisposableEffect(lifecycle) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) {
                enabled = control.enabled()
                a11yEnabled = control.accessibilityEnabled()
                shizukuEnabled = control.shizukuEnabled()
                ShizukuState.status()
                protectedApps = control.protectedApps()
                messagingApps = control.messagingApps()
                recent = control.recent()
                resumeTick++
            }
        }
        lifecycle.addObserver(observer)
        onDispose { lifecycle.removeObserver(observer) }
    }

    val permissionLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions(),
    ) { resumeTick++ }
    fun grant(missing: List<String>) {
        val permissions = hubRuntimePermissions(missing)
        if (permissions.isNotEmpty()) {
            permissionLauncher.launch(permissions.toTypedArray())
            return
        }
        val intent = hubSpecialIntent(context, missing.firstOrNull() ?: return) ?: return
        runCatching { context.startActivity(intent) }.recoverCatching {
            context.startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        }
    }

    Box(Modifier.fillMaxSize()) {
        Column(Modifier.fillMaxSize()) {
            Text(
                "Hub control",
                color = PrintInk,
                fontFamily = FontFamily.Serif,
                fontWeight = FontWeight.Light,
                fontSize = 28.sp,
            )
            Spacer(Modifier.height(6.dp))
            Text(
                "Let the hub run actions on this phone: read state, change sound and settings, " +
                    "open apps and pages. The hub's own send actions need your tap for that exact text. With the " +
                    "Accessibility module on, it can also type and press Send in a browser, or in an app not " +
                    "guarded below.",
                color = PrintInk.copy(alpha = 0.45f),
                fontSize = 13.sp,
            )
            Spacer(Modifier.height(18.dp))
            Column(
                Modifier
                    .weight(1f)
                    .verticalScroll(scroll),
            ) {
                SwitchRow(
                    title = "Let the hub control this phone",
                    subtitle = if (enabled) {
                        "On · the hub can run the actions below"
                    } else {
                        "Off · no hub actions; syncs, hub notices and hub settings changes carry on"
                    },
                    checked = enabled,
                    accent = accent,
                    enabled = true,
                    tag = "hubControl",
                    onChange = { on ->
                        enabled = on
                        control.setEnabled(on)
                        PhoneEventMonitors.syncActivityTransitions(context)
                    },
                    onClick = {
                        val next = !enabled
                        enabled = next
                        control.setEnabled(next)
                        PhoneEventMonitors.syncActivityTransitions(context)
                    },
                )
                Text(
                    "Phone-local switch. The hub cannot turn it on; updates keep what you set.",
                    color = PrintMute,
                    fontSize = 12.sp,
                )
                SettingsRow("Permissions", "Every permission the hub can use · Grant all", enabled = true) {
                    onOpenPermissions()
                }
                SectionLabel("POWER MODULES")
                val a11yStatus = remember(resumeTick, a11yEnabled) {
                    OpagentAccessibilityService.statusLabel(context)
                }
                SwitchRow(
                    title = "Accessibility module",
                    subtitle = a11yStatus,
                    checked = a11yEnabled,
                    accent = accent,
                    enabled = true,
                    tag = "hubAccessibility",
                    onChange = { on ->
                        a11yEnabled = on
                        control.setAccessibilityEnabled(on)
                        resumeTick++
                    },
                    onClick = {
                        val next = !a11yEnabled
                        a11yEnabled = next
                        control.setAccessibilityEnabled(next)
                        resumeTick++
                    },
                )
                SettingsRow(
                    "Accessibility settings",
                    "Turn on Opagent in Android's Accessibility settings",
                    enabled = true,
                ) {
                    val intent = Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)
                    runCatching { context.startActivity(intent) }.recoverCatching {
                        context.startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                    }
                }
                Text(
                    "Sideloaded apps on Android 13+ need App info › ⋮ › Allow restricted settings first.",
                    color = PrintMute,
                    fontSize = 12.sp,
                )
                SettingsRow(
                    "App info",
                    "Open App info to allow restricted settings",
                    enabled = true,
                ) {
                    val intent = Intent(
                        Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                        Uri.parse("package:${context.packageName}"),
                    ).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    runCatching { context.startActivity(intent) }
                }
                val shizukuStatusText = remember(resumeTick, shizukuEnabled, shizukuStatus) {
                    if (!shizukuEnabled) "Off (${shizukuStatus.wire})" else ShizukuState.statusLabel()
                }
                SwitchRow(
                    title = "Shizuku module",
                    subtitle = shizukuStatusText,
                    checked = shizukuEnabled,
                    accent = accent,
                    enabled = true,
                    tag = "hubShizuku",
                    onChange = { on ->
                        shizukuEnabled = on
                        control.setShizukuEnabled(on)
                        resumeTick++
                    },
                    onClick = {
                        val next = !shizukuEnabled
                        shizukuEnabled = next
                        control.setShizukuEnabled(next)
                        resumeTick++
                    },
                )
                SettingsRow(
                    "Grant Shizuku",
                    when (shizukuStatus.wire) {
                        "ready" -> "Ready · Shizuku permission is granted"
                        "denied" -> "Tap to ask Shizuku for permission"
                        else -> "Start Shizuku first, then tap to grant"
                    },
                    enabled = true,
                ) {
                    ShizukuState.requestPermission()
                    resumeTick++
                }
                SettingsRow(
                    "Get Shizuku",
                    "https://shizuku.rikka.app/",
                    enabled = true,
                ) {
                    val intent = Intent(Intent.ACTION_VIEW, Uri.parse("https://shizuku.rikka.app/"))
                    runCatching { context.startActivity(intent) }.recoverCatching {
                        context.startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                    }
                }
                Text(
                    "After a reboot, non-root Shizuku needs wireless debugging started again.",
                    color = PrintMute,
                    fontSize = 12.sp,
                )
                SectionLabel("WHAT THE HUB CAN DO")
                val resume = resumeTick
                for (action in PhoneActions.all()) {
                    val missing = remember(resume, action.id) { action.needs(context) }
                    val grantable = missing.isNotEmpty() &&
                        missing.any(::hubGrantable)
                    val status = buildString {
                        append(action.kind.wire)
                        if (missing.isEmpty()) append(" · ready") else {
                            append(" · needs ")
                            append(missing.joinToString(", "))
                        }
                        if (grantable) append(" · tap to allow")
                    }
                    SettingsRow(action.id, status, enabled = true) {
                        if (grantable) grant(missing)
                    }
                }
                SectionLabel("PROTECTED APPS")
                Text(
                    "Google Wallet, Samsung Wallet, Starling, Revolut, HSBC, Barclays, Halifax, NatWest and First " +
                        "Direct at first, and any you add. PayPal, Monzo, Lloyds, Santander, Nationwide and Chase " +
                        "UK may be listed here but aren't recognised: add each one yourself. Accessibility refuses " +
                        "in a protected app, screen_read too, and so does force_stop. A shell command is not checked against this list; it waits for your tap on " +
                        "that exact command. Their notifications can still be read.",
                    color = PrintMute,
                    fontSize = 12.sp,
                )
                for (pkg in protectedApps.sortedBy { control.label(it).lowercase() }) {
                    SettingsRow(control.label(pkg), "Protected · tap to remove", enabled = true) {
                        val next = protectedApps - pkg
                        control.setProtectedApps(next)
                        protectedApps = next
                    }
                }
                SettingsRow("Add app", "Protect another app", enabled = true) {
                    picker = PickerTarget.Protected
                }
                SectionLabel("MESSAGING APPS")
                Text(
                    "The default SMS and dialer roles, WhatsApp, Telegram, Signal, Messenger, Gmail, " +
                        "Slack and Teams. Accessibility tap, type, scroll and global refuse while these are in front. " +
                        "screen_read still works there, and notifications_read still returns their titles and text.",
                    color = PrintMute,
                    fontSize = 12.sp,
                )
                for (pkg in messagingApps.sortedBy { control.label(it).lowercase() }) {
                    SettingsRow(control.label(pkg), "Messaging · tap to remove", enabled = true) {
                        val next = messagingApps - pkg
                        control.setMessagingApps(next)
                        messagingApps = next
                    }
                }
                SettingsRow("Add app", "Add another messaging app", enabled = true) {
                    picker = PickerTarget.Messaging
                }
                SectionLabel("RECENT ACTIONS")
                val entries = recent
                if (entries.isEmpty()) {
                    Text("No actions yet.", color = PrintMute, fontSize = 12.sp)
                } else {
                    for (entry in entries) {
                        SettingsRow(
                            title = entry.id,
                            subtitle = "${actionTimeLabel(context, entry.atMs)} · ${entry.result}",
                            enabled = true,
                        ) {}
                    }
                }
            }
            Spacer(Modifier.height(12.dp))
            SettingsBack(accent, onBackToSettings)
        }
        picker?.let { target ->
            AppPicker(
                title = if (target == PickerTarget.Protected) "Protect app" else "Messaging app",
                placeholder = "Find app",
                empty = "No apps",
                apps = state.apps,
                launches = state.launches,
                accent = accent,
                onPick = { app ->
                    when (target) {
                        PickerTarget.Protected -> {
                            if (app.packageName !in protectedApps) {
                                val next = protectedApps + app.packageName
                                control.setProtectedApps(next)
                                protectedApps = next
                            }
                        }
                        PickerTarget.Messaging -> {
                            if (app.packageName !in messagingApps) {
                                val next = messagingApps + app.packageName
                                control.setMessagingApps(next)
                                messagingApps = next
                            }
                        }
                    }
                    picker = null
                },
                onDismiss = { picker = null },
            )
        }
    }
}

private val hubRuntime = mapOf(
    Needs.READ_CALENDAR to Manifest.permission.READ_CALENDAR,
    "WRITE_CALENDAR" to Manifest.permission.WRITE_CALENDAR,
    "READ_CONTACTS" to Manifest.permission.READ_CONTACTS,
    "READ_CALL_LOG" to Manifest.permission.READ_CALL_LOG,
    "READ_PHONE_STATE" to Manifest.permission.READ_PHONE_STATE,
    "CALL_PHONE" to Manifest.permission.CALL_PHONE,
    "READ_SMS" to Manifest.permission.READ_SMS,
    "RECEIVE_SMS" to Manifest.permission.RECEIVE_SMS,
    "SEND_SMS" to Manifest.permission.SEND_SMS,
    "ACTIVITY_RECOGNITION" to Manifest.permission.ACTIVITY_RECOGNITION,
    "BLUETOOTH_CONNECT" to Manifest.permission.BLUETOOTH_CONNECT,
    "NEARBY_WIFI_DEVICES" to Manifest.permission.NEARBY_WIFI_DEVICES,
    Needs.ACCESS_FINE_LOCATION to Manifest.permission.ACCESS_FINE_LOCATION,
    Needs.ACCESS_COARSE_LOCATION to Manifest.permission.ACCESS_COARSE_LOCATION,
    Needs.POST_NOTIFICATIONS to Manifest.permission.POST_NOTIFICATIONS,
)

private val hubSpecial = setOf(
    Needs.NOTIFICATION_LISTENER,
    Needs.DND_ACCESS,
    Needs.USAGE_ACCESS,
    Needs.HOME_ROLE,
    Needs.WRITE_SETTINGS,
)

/** Whether a missing hub-action need has a grant button. */
internal fun hubGrantable(need: String): Boolean = need in hubRuntime || need in hubSpecial

/** The runtime permissions among a hub action's missing needs. */
internal fun hubRuntimePermissions(missing: List<String>): List<String> = missing.mapNotNull { hubRuntime[it] }

/** The system page for one special need, or null. */
internal fun hubSpecialIntent(context: Context, need: String): Intent? = when (need) {
    Needs.NOTIFICATION_LISTENER -> Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS)
    Needs.DND_ACCESS -> Intent(Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS)
    Needs.USAGE_ACCESS -> Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS)
    Needs.HOME_ROLE -> RingerController.roleIntent(context)
    Needs.WRITE_SETTINGS -> Intent(
        Settings.ACTION_MANAGE_WRITE_SETTINGS,
        Uri.parse("package:${context.packageName}"),
    )
    else -> null
}

/** "14:02" today, "yesterday 18:40", or "12 Dec 18:40", in the phone's locale. */
internal fun actionTimeLabel(context: Context, atMs: Long): String {
    val zone = ZoneId.systemDefault()
    val locale = Locale.getDefault()
    val at = Instant.ofEpochMilli(atMs).atZone(zone)
    val today = LocalDate.now(zone)
    val timePattern = if (SystemDateFormat.is24HourFormat(context)) "HH:mm" else "h:mm a"
    val time = at.format(DateTimeFormatter.ofPattern(timePattern, locale))
    return when (at.toLocalDate()) {
        today -> time
        today.minusDays(1) -> "yesterday $time"
        else -> {
            val date = runCatching {
                val pattern = SystemDateFormat.getBestDateTimePattern(locale, "dMMM")
                at.format(DateTimeFormatter.ofPattern(pattern, locale))
            }.getOrNull()
            if (date != null) "$date $time" else time
        }
    }
}
