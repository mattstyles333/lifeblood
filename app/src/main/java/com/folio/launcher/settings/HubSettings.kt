package com.folio.launcher.settings

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.PowerManager
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.core.net.toUri
import androidx.compose.foundation.clickable
import androidx.compose.foundation.selection.selectable
import androidx.compose.ui.semantics.Role
import androidx.core.content.edit
import com.folio.launcher.BuildConfig
import com.folio.launcher.notebook.voiceSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.folio.launcher.FolioApp
import com.folio.launcher.handover.Handover
import com.folio.launcher.handover.HandoverRole
import com.folio.launcher.handover.MOVED_WAITING
import com.folio.launcher.hub.HubConnectResult
import com.folio.launcher.hub.HubResult
import com.folio.launcher.hub.HubSaved
import com.folio.launcher.hub.HubStatus
import com.folio.launcher.hub.HubText
import com.folio.launcher.ui.PrintInk
import com.folio.launcher.ui.PrintMute
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * Settings › Hub: the owner's own hub — https address and device token, a Connect that checks
 * /health then one sync and says what happened, Sync now, the last sync's status line, the
 * background-location row and Disconnect. The token typed here lives only in this composition;
 * neither it nor the saved token is ever shown, logged or returned by a tool.
 */
@Composable
internal fun HubSettingsPage(
    accent: Color,
    status: HubStatus,
    onLoad: suspend () -> HubSaved,
    onConnect: suspend (address: String, token: String) -> HubConnectResult,
    onSyncNow: () -> Unit,
    onDisconnect: () -> Unit,
    onHubControl: () -> Unit = {},
    onBackToSettings: () -> Unit,
) {
    val context = LocalContext.current
    val app = context.applicationContext as FolioApp
    val pushState by app.push.state.collectAsState()
    val record by Handover.records.collectAsState()
    var address by remember { mutableStateOf("") }
    var token by remember { mutableStateOf("") }
    var tokenSaved by remember { mutableStateOf(false) }
    var savedAnything by remember { mutableStateOf(false) }
    var revealed by remember { mutableStateOf(false) }
    var checking by remember { mutableStateOf(false) }
    var addressError by remember { mutableStateOf<String?>(null) }
    var notice by remember { mutableStateOf<String?>(null) }
    var noticeOk by remember { mutableStateOf(false) }
    var tick by remember { mutableIntStateOf(0) }
    val addressFocus = remember { FocusRequester() }
    val tokenFocus = remember { FocusRequester() }
    val scope = rememberCoroutineScope()
    val pageScroll = rememberScrollState()

    LaunchedEffect(Unit) {
        val saved = onLoad()
        address = saved.address
        tokenSaved = saved.tokenSet
        savedAnything = saved.address.isNotEmpty() || saved.tokenSet
    }
    // The "3 min ago" line moves while the page stays open.
    LaunchedEffect(Unit) {
        while (true) {
            delay(30_000)
            tick++
        }
    }

    // Location grants can change on the system's App info page: re-read on every resume.
    var resumeTick by remember { mutableIntStateOf(0) }
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    DisposableEffect(lifecycle) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) resumeTick++
        }
        lifecycle.addObserver(observer)
        onDispose { lifecycle.removeObserver(observer) }
    }
    val fineGranted = remember(resumeTick) {
        granted(context, Manifest.permission.ACCESS_FINE_LOCATION) &&
            granted(context, Manifest.permission.ACCESS_COARSE_LOCATION)
    }
    val backgroundGranted = remember(resumeTick, fineGranted) {
        fineGranted && granted(context, Manifest.permission.ACCESS_BACKGROUND_LOCATION)
    }
    val locationLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions(),
    ) { resumeTick++ }
    val batteryExempt = remember(resumeTick) {
        runCatching {
            context.getSystemService(PowerManager::class.java)
                ?.isIgnoringBatteryOptimizations(context.packageName) == true
        }.getOrDefault(false)
    }

    fun connect() {
        if (checking) return
        addressError = null
        notice = null
        checking = true
        scope.launch {
            when (val result = onConnect(address, token)) {
                is HubConnectResult.Connected -> {
                    checking = false
                    noticeOk = true
                    notice = if (result.summary.isEmpty()) "Connected." else "Connected · ${result.summary}"
                    token = ""
                    val saved = onLoad()
                    tokenSaved = saved.tokenSet
                    savedAnything = saved.address.isNotEmpty() || saved.tokenSet
                    address = saved.address
                }
                is HubConnectResult.Refused -> {
                    checking = false
                    noticeOk = false
                    notice = result.why
                }
                HubConnectResult.BadAddress -> {
                    checking = false
                    addressError = "That isn't an https address, e.g. https://hub.example"
                    addressFocus.requestFocus()
                }
                HubConnectResult.MissingToken -> {
                    checking = false
                    noticeOk = false
                    notice = "Enter the hub token."
                    tokenFocus.requestFocus()
                }
                HubConnectResult.RefusedToken -> {
                    checking = false
                    noticeOk = false
                    notice = "Hub refused the token."
                    tokenFocus.requestFocus()
                }
                HubConnectResult.NotHub -> {
                    checking = false
                    noticeOk = false
                    notice = "That address answered, but not as the hub. Check the address."
                }
                is HubConnectResult.Unreachable -> {
                    checking = false
                    noticeOk = false
                    notice = "Couldn't reach ${result.host}. Check the address and that the phone is online."
                }
                is HubConnectResult.Status -> {
                    checking = false
                    noticeOk = false
                    notice = "The hub answered ${result.code}. Check the address."
                }
                HubConnectResult.NoNetwork -> {
                    checking = false
                    noticeOk = false
                    notice = "No network."
                }
                HubConnectResult.SaveFailed -> {
                    checking = false
                    noticeOk = false
                    notice = "Couldn't save that on the phone."
                }
                HubConnectResult.Cancelled -> {
                    checking = false
                }
            }
        }
    }

    val statusText = remember(status, tick) { HubText.statusLine(status, System.currentTimeMillis()) }

    Column(Modifier.fillMaxSize()) {
        Column(
            Modifier
                .weight(1f)
                .verticalScroll(pageScroll),
        ) {
            Text(
                "Hub",
                color = PrintInk,
                fontFamily = FontFamily.Serif,
                fontWeight = FontWeight.Light,
                fontSize = 28.sp,
            )
            Spacer(Modifier.height(6.dp))
            Text(
                "Your own Opagent hub. ${BuildConfig.APP_NAME} syncs here in the background and draws the lines it sends.",
                color = PrintInk.copy(alpha = 0.45f),
                fontSize = 13.sp,
            )
            Spacer(Modifier.height(18.dp))
            Text(
                statusText,
                color = if (status.configured && status.result == HubResult.Ok && !status.syncing) {
                    accent
                } else {
                    PrintInk.copy(alpha = 0.8f)
                },
                fontSize = 15.sp,
                modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
            )
            Spacer(Modifier.height(20.dp))

            SectionLabel("HUB")
            FormLabel("Address")
            HubField(
                label = "Address",
                value = address,
                onValueChange = {
                    address = it
                    addressError = null
                },
                placeholder = "https://hub.example",
                focus = addressFocus,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
                accent = accent,
            )
            addressError?.let {
                Spacer(Modifier.height(6.dp))
                Text(
                    it,
                    color = accent,
                    fontSize = 13.sp,
                    modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
                )
            }
            Spacer(Modifier.height(16.dp))

            FormLabel("Token")
            HubField(
                label = "Token",
                value = token,
                onValueChange = { token = it },
                placeholder = if (tokenSaved) "Saved" else "Device token",
                focus = tokenFocus,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                visualTransformation = if (revealed) {
                    VisualTransformation.None
                } else {
                    PasswordVisualTransformation()
                },
                accent = accent,
                trailing = {
                    Text(
                        if (revealed) "Hide" else "Show",
                        color = PrintInk.copy(alpha = 0.6f),
                        fontSize = 13.sp,
                        modifier = Modifier
                            .clickable { revealed = !revealed }
                            .padding(start = 12.dp, top = 8.dp, bottom = 8.dp),
                    )
                },
            )
            if (tokenSaved) {
                Spacer(Modifier.height(6.dp))
                Text(
                    "Leave it empty to keep the saved one.",
                    color = PrintInk.copy(alpha = 0.45f),
                    fontSize = 12.sp,
                )
            }
            Spacer(Modifier.height(22.dp))

            // Wraps at large text, so no button is squeezed away.
            FlowRow(
                Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(22.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Text(
                    if (checking) "Checking..." else "Connect",
                    color = if (checking) PrintInk.copy(alpha = 0.35f) else accent,
                    fontSize = 16.sp,
                    modifier = Modifier.clickable(enabled = !checking) { connect() },
                )
                Text(
                    if (status.syncing) "Syncing..." else "Sync now",
                    color = if (!status.configured || status.syncing) {
                        PrintInk.copy(alpha = 0.35f)
                    } else {
                        accent
                    },
                    fontSize = 16.sp,
                    modifier = Modifier.clickable(enabled = status.configured && !status.syncing) { onSyncNow() },
                )
                if (savedAnything) {
                    Text(
                        "Disconnect",
                        color = PrintInk.copy(alpha = 0.7f),
                        fontSize = 16.sp,
                        modifier = Modifier.clickable {
                            onDisconnect()
                            token = ""
                            tokenSaved = false
                            savedAnything = false
                            address = ""
                            notice = null
                        },
                    )
                }
            }
            if (savedAnything && Handover.role == HandoverRole.GIVER && record?.moved == MOVED_WAITING) {
                Spacer(Modifier.height(12.dp))
                Text(
                    "Moving to Lifeblood again waits for one sync since you came back. If the hub " +
                        "can't be reached, Disconnect lifts that (unsent events are lost).",
                    color = PrintMute,
                    fontSize = 13.sp,
                )
            }
            VoiceSettings(accent)
            notice?.let {
                Spacer(Modifier.height(16.dp))
                Text(
                    it,
                    color = if (noticeOk) accent else PrintInk,
                    fontSize = 15.sp,
                    modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
                )
            }

            Spacer(Modifier.height(12.dp))
            SectionLabel("HUB CONTROL")
            SettingsRow("Hub control", "Let the hub run actions on this phone") { onHubControl() }
            SettingsRow(
                "Background location",
                when {
                    backgroundGranted -> "On · background syncs include location"
                    fineGranted -> "Allow all the time in App info so background syncs include location"
                    else -> "Off · tap to allow location"
                },
            ) {
                if (!fineGranted) {
                    locationLauncher.launch(
                        arrayOf(
                            Manifest.permission.ACCESS_FINE_LOCATION,
                            Manifest.permission.ACCESS_COARSE_LOCATION,
                        ),
                    )
                } else {
                    runCatching {
                        context.startActivity(
                            Intent(
                                Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                                "package:${context.packageName}".toUri(),
                            ).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                        )
                    }
                }
            }
            SettingsRow(
                "Background wake",
                (if (batteryExempt) {
                    "On · ${BuildConfig.APP_NAME} is exempt from battery optimisation. "
                } else {
                    "Off · tap to allow background wake. "
                }) + "On Samsung, also add ${BuildConfig.APP_NAME} to “Never auto sleeping apps” " +
                    "(Settings › Battery › Background usage limits).",
            ) {
                val intent = if (!batteryExempt) {
                    Intent(
                        Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
                        "package:${context.packageName}".toUri(),
                    )
                } else {
                    Intent(
                        Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                        "package:${context.packageName}".toUri(),
                    )
                }
                runCatching { context.startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
                    .recoverCatching {
                        context.startActivity(
                            Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS)
                                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                        )
                    }
            }
            SettingsRow(
                "Never auto sleeping apps",
                "Samsung: add ${BuildConfig.APP_NAME} in Settings › Battery › Background usage limits · tap to open App info",
            ) {
                runCatching {
                    context.startActivity(
                        Intent(
                            Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                            "package:${context.packageName}".toUri(),
                        ).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                    )
                }
            }
            SettingsRow("Push wake", pushState.text, enabled = false) {}
            Text(
                "Background sync runs every 30 minutes (15 while charging) with WorkManager, and wakes at once on a hub push. " +
                    "No foreground service. Syncs send no message or notification text; hub actions can, with " +
                    "Hub control on.",
                color = PrintMute,
                fontSize = 12.sp,
            )
        }
        Spacer(Modifier.height(12.dp))
        SettingsBack(accent, onBackToSettings)
    }
}

@Composable
private fun VoiceSettings(accent: Color) {
    val context = LocalContext.current
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    var source by remember { mutableStateOf(voiceSource(context)) }
    DisposableEffect(lifecycle) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) source = voiceSource(context)
        }
        lifecycle.addObserver(observer)
        onDispose { lifecycle.removeObserver(observer) }
    }
    Spacer(Modifier.height(24.dp))
    Text("Voice notes", color = PrintInk, fontSize = 16.sp)
    for (hub in listOf(false, true)) {
        val selected = hub == (source.hex == null)
        val enabled = hub || source.component != null
        Row(Modifier.fillMaxWidth().height(48.dp).selectable(selected, enabled, Role.RadioButton) {
            if (!Handover.ifWorking { context.getSharedPreferences("notebook", 0).edit { putBoolean("hub", hub) } }) {
                Handover.say()
            }
            source = voiceSource(context)
        }, verticalAlignment = Alignment.CenterVertically) {
            Text(if (hub) "Your hub" else "Hex on this phone", Modifier.weight(1f),
                color = if (enabled) PrintInk else PrintMute, fontSize = 16.sp)
            if (selected) Text("✓", color = accent)
        }
        if (!enabled) Text(hexWhy(source.installed), color = PrintMute, fontSize = 13.sp)
    }
}

/** Why Hex can't be chosen. */
internal fun hexWhy(installed: Boolean): String = if (installed) "Turn on Hex › Labs › Speech recognizer for apps"
    else "Install Hex from anoma.ly/hex/android"

private fun granted(context: Context, permission: String): Boolean = try {
    context.checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED
} catch (e: Exception) {
    false
}

@Composable
private fun FormLabel(text: String) {
    Text(text, color = PrintInk.copy(alpha = 0.5f), fontSize = 13.sp)
    Spacer(Modifier.height(6.dp))
}

@Composable
private fun HubField(
    label: String,
    value: String,
    onValueChange: (String) -> Unit,
    placeholder: String,
    focus: FocusRequester,
    keyboardOptions: KeyboardOptions,
    accent: Color,
    visualTransformation: VisualTransformation = VisualTransformation.None,
    trailing: (@Composable () -> Unit)? = null,
) {
    Row(
        Modifier
            .fillMaxWidth()
            .background(Color.White.copy(alpha = 0.06f), RoundedCornerShape(8.dp))
            .padding(horizontal = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        BasicTextField(
            value = value,
            onValueChange = onValueChange,
            modifier = Modifier
                .weight(1f)
                .padding(vertical = 14.dp)
                .focusRequester(focus)
                .semantics { contentDescription = label },
            singleLine = true,
            textStyle = TextStyle(color = PrintInk, fontSize = 16.sp),
            cursorBrush = SolidColor(accent),
            keyboardOptions = keyboardOptions,
            visualTransformation = visualTransformation,
            decorationBox = { inner ->
                Box {
                    if (value.isEmpty()) {
                        Text(placeholder, color = PrintInk.copy(alpha = 0.32f), fontSize = 16.sp)
                    }
                    inner()
                }
            },
        )
        trailing?.invoke()
    }
}
