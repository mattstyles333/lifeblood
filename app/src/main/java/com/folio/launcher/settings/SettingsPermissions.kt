package com.folio.launcher.settings

import android.Manifest
import android.app.Activity
import android.app.AlarmManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.PowerManager
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.ScrollState
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.core.app.ActivityCompat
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
import com.folio.launcher.BuildConfig
import com.folio.launcher.data.RingerController
import com.folio.launcher.hub.PhoneEventMonitors
import com.folio.launcher.phone.actions.Needs
import com.folio.launcher.power.a11y.OpagentAccessibilityService
import com.folio.launcher.power.shizuku.ShizukuState
import com.folio.launcher.ui.PrintInk

internal data class RuntimeGroup(
    val title: String,
    val explanation: String,
    val permissions: List<String>,
)

internal fun runtimeGroups(): List<RuntimeGroup> {
    val groups = ArrayList<RuntimeGroup>()
    groups += RuntimeGroup(
        "Contacts",
        "Find contacts so names match calls, texts and the hub.",
        listOf(Manifest.permission.READ_CONTACTS),
    )
    groups += RuntimeGroup(
        "Phone and call log",
        "Read the call log and phone state, and start calls after your Send tap.",
        listOf(
            Manifest.permission.READ_CALL_LOG,
            Manifest.permission.READ_PHONE_STATE,
            Manifest.permission.CALL_PHONE,
        ),
    )
    groups += RuntimeGroup(
        "SMS",
        "Read, receive and send texts. What your hub sends itself (texts, calls, replies) always waits for your " +
            "Send tap, but with Accessibility on it can press Send in a browser or an app that isn't guarded.",
        listOf(
            Manifest.permission.READ_SMS,
            Manifest.permission.RECEIVE_SMS,
            Manifest.permission.SEND_SMS,
        ),
    )
    groups += RuntimeGroup(
        "Calendar",
        "Read your events and add events to the primary calendar.",
        listOf(Manifest.permission.READ_CALENDAR, Manifest.permission.WRITE_CALENDAR),
    )
    groups += RuntimeGroup(
        "Activity",
        "Notice still, walking, running, cycling and vehicle transitions.",
        listOf(Manifest.permission.ACTIVITY_RECOGNITION),
    )
    val nearby = ArrayList<String>()
    nearby += Manifest.permission.BLUETOOTH_CONNECT
    if (Build.VERSION.SDK_INT >= 33) nearby += Manifest.permission.NEARBY_WIFI_DEVICES
    groups += RuntimeGroup(
        "Nearby devices",
        "See Bluetooth devices and the Wi-Fi network's name and signal.",
        nearby,
    )
    if (Build.VERSION.SDK_INT >= 33) {
        groups += RuntimeGroup(
            "Photos",
            "No hub action reads your photos yet.",
            listOf(Manifest.permission.READ_MEDIA_IMAGES),
        )
    }
    groups += RuntimeGroup(
        "Camera",
        "No hub action takes pictures yet; the torch needs no permission.",
        listOf(Manifest.permission.CAMERA),
    )
    groups += RuntimeGroup(
        "Body sensors",
        "No hub action reads body sensors yet.",
        listOf(Manifest.permission.BODY_SENSORS),
    )
    groups += RuntimeGroup(
        "Location",
        "Find the phone's place and include it in hub syncs.",
        listOf(
            Manifest.permission.ACCESS_FINE_LOCATION,
            Manifest.permission.ACCESS_COARSE_LOCATION,
        ),
    )
    if (Build.VERSION.SDK_INT >= 33) {
        groups += RuntimeGroup(
            "Notifications",
            "Post ${BuildConfig.APP_NAME}'s reminders, hub notices and send approvals.",
            listOf(Manifest.permission.POST_NOTIFICATIONS),
        )
    }
    return groups
}

/**
 * Settings › Permissions (contract v2.3 owner ask: "give opagent full access to all android
 * permissions period - then expose em all to hub"): one row per runtime permission group with
 * granted/not, a Grant all that asks for every missing runtime permission in one request (background
 * location is the separate App info step), and each special access opening its own system page.
 */
@Composable
internal fun SettingsPermissionsPage(
    accent: Color,
    scroll: ScrollState,
    onBackToSettings: () -> Unit,
    onOpenHealth: () -> Unit,
    onOpenHubControl: () -> Unit = {},
) {
    val context = LocalContext.current
    var resumeTick by remember { mutableIntStateOf(0) }
    var restrictedBlocked by remember { mutableStateOf(false) }
    val activity = context as? Activity
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    DisposableEffect(lifecycle) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) resumeTick++
        }
        lifecycle.addObserver(observer)
        onDispose { lifecycle.removeObserver(observer) }
    }
    val launcher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions(),
    ) { results ->
        restrictedBlocked = results.any { (permission, granted) ->
            !granted && (activity == null ||
                !ActivityCompat.shouldShowRequestPermissionRationale(activity, permission))
        }
        resumeTick++
        PhoneEventMonitors.syncActivityTransitions(context)
    }
    val groups = remember { runtimeGroups() }
    val resume = resumeTick
    val groupStates = remember(resume) {
        groups.map { group ->
            group to group.permissions.filterNot { Needs.granted(context, it) }
        }
    }
    val allMissing = remember(resume) {
        groups.flatMap { it.permissions }.distinct().filterNot { Needs.granted(context, it) }
    }
    val fineGranted = remember(resume) {
        Needs.granted(context, Manifest.permission.ACCESS_FINE_LOCATION) &&
            Needs.granted(context, Manifest.permission.ACCESS_COARSE_LOCATION)
    }
    val backgroundGranted = remember(resume, fineGranted) {
        fineGranted && Needs.granted(context, Manifest.permission.ACCESS_BACKGROUND_LOCATION)
    }
    val notificationListener = remember(resume) { Needs.hasNotificationListener(context) }
    val usageAccess = remember(resume) { Needs.hasUsageAccess(context) }
    val dndAccess = remember(resume) { Needs.hasDndAccess(context) }
    val overlay = remember(resume) {
        runCatching { Settings.canDrawOverlays(context) }.getOrDefault(false)
    }
    val writeSettings = remember(resume) { Needs.hasWriteSettings(context) }
    val exactAlarms = remember(resume) {
        runCatching {
            context.getSystemService(AlarmManager::class.java)?.canScheduleExactAlarms() == true
        }.getOrDefault(false)
    }
    val batteryExempt = remember(resume) {
        runCatching {
            context.getSystemService(PowerManager::class.java)
                ?.isIgnoringBatteryOptimizations(context.packageName) == true
        }.getOrDefault(false)
    }
    val defaultHome = remember(resume) {
        runCatching { RingerController.isDefaultHome(context) }.getOrDefault(false)
    }

    fun open(intent: Intent) {
        runCatching { context.startActivity(intent) }.recoverCatching {
            context.startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        }
    }

    fun packageUri() = Uri.parse("package:${context.packageName}")

    Column(Modifier.fillMaxSize()) {
        Text(
            "Permissions",
            color = PrintInk,
            fontFamily = FontFamily.Serif,
            fontWeight = FontWeight.Light,
            fontSize = 28.sp,
        )
        Spacer(Modifier.height(6.dp))
        Column(
            Modifier
                .weight(1f)
                .verticalScroll(scroll),
        ) {
            Text(
                "Every permission ${BuildConfig.APP_NAME} can ask Android for. With Settings › Hub control on, your hub can read " +
                    "and act on this phone. Even with it off, a connected hub gets this phone's status (battery, " +
                    "charging, screen, sound, Do Not Disturb, which permissions and switches are on), place, " +
                    "location, calendar, health, what's playing and who has notified you, as allowed, when " +
                    "${BuildConfig.APP_NAME} syncs. With Routine nudges on and a routine, it is also told when you woke: from your sleep if " +
                    "Health Connect has it, or else from when you opened ${BuildConfig.APP_NAME} that morning.",
                color = PrintInk.copy(alpha = 0.45f),
                fontSize = 13.sp,
            )
            Spacer(Modifier.height(18.dp))
            SettingsRow(
                "Grant all",
                if (allMissing.isEmpty()) {
                    "Every runtime permission is granted"
                } else {
                    "${allMissing.size} not granted · asks for all of them at once"
                },
                enabled = allMissing.isNotEmpty(),
            ) {
                if (allMissing.isNotEmpty()) launcher.launch(allMissing.toTypedArray())
            }
            if (restrictedBlocked && allMissing.isNotEmpty()) {
                Text(
                    "Android blocked this; open App info › ⋮ › Allow restricted settings, then try again",
                    color = PrintInk.copy(alpha = 0.7f),
                    fontSize = 13.sp,
                    modifier = Modifier.padding(top = 10.dp),
                )
                SettingsRow(
                    "App info",
                    "Open App info to allow restricted settings",
                    enabled = true,
                ) {
                    open(
                        Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, packageUri())
                            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                    )
                }
            }
            SectionLabel("RUNTIME PERMISSIONS")
            for ((group, missing) in groupStates) {
                val granted = missing.isEmpty()
                SettingsRow(
                    group.title,
                    (if (granted) "Granted" else "Not granted") + " · " + group.explanation,
                    enabled = !granted,
                ) {
                    if (missing.isNotEmpty()) launcher.launch(missing.toTypedArray())
                }
                if (group.title == "Location") {
                    SettingsRow(
                        "Location all the time",
                        when {
                            backgroundGranted -> "Granted · background syncs can include location"
                            !fineGranted -> "Not granted · allow location first"
                            else -> "Not granted · tap to open App info and allow all the time"
                        },
                        enabled = !backgroundGranted,
                    ) {
                        if (!fineGranted) {
                            launcher.launch(
                                arrayOf(
                                    Manifest.permission.ACCESS_FINE_LOCATION,
                                    Manifest.permission.ACCESS_COARSE_LOCATION,
                                ),
                            )
                        } else {
                            open(
                                Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, packageUri())
                                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                            )
                        }
                    }
                }
            }
            SectionLabel("SPECIAL ACCESS")
            PermissionStatusRow(
                "Notification access",
                notificationListener,
                "Your agents can read each notification's app, title and text through Phone tools › " +
                    "Notifications, and through your hub with Hub control on; turn off both to stop that. " +
                    "What's playing shows on the print and to agents (Phone tools › Media). A connected hub is " +
                    "sent app and conversation names and what's playing even with both off.",
            ) {
                open(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
            }
            PermissionStatusRow(
                "Usage access",
                usageAccess,
                "Ranks apps by your recent opens. Your agents can read today's time per app and the last app " +
                    "used (Phone tools › Apps stops that), and so can your hub with Hub control on.",
            ) {
                open(Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS))
            }
            PermissionStatusRow(
                "Do Not Disturb access",
                dndAccess,
                "Let Silent and dnd_set switch Do Not Disturb.",
            ) {
                open(Intent(Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS))
            }
            PermissionStatusRow(
                "Display over other apps",
                overlay,
                "Allow overlays; declared for the all-permissions ask, no overlay is drawn yet.",
            ) {
                open(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, packageUri()))
            }
            PermissionStatusRow(
                "Modify system settings",
                writeSettings,
                "Let brightness_set change the screen brightness.",
            ) {
                open(Intent(Settings.ACTION_MANAGE_WRITE_SETTINGS, packageUri()))
            }
            PermissionStatusRow(
                "Exact alarms",
                exactAlarms,
                "Deliver routine nudges at their exact time.",
            ) {
                open(Intent(Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM, packageUri()))
            }
            PermissionStatusRow(
                "Battery optimisation",
                batteryExempt,
                "Exempt ${BuildConfig.APP_NAME} so hub pushes can wake it for a sync.",
            ) {
                val intent = if (!batteryExempt) {
                    Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, packageUri())
                } else {
                    Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, packageUri())
                }
                runCatching { context.startActivity(intent) }.recoverCatching {
                    context.startActivity(
                        Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS)
                            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                    )
                }
            }
            PermissionStatusRow(
                "Default Home",
                defaultHome,
                "Make ${BuildConfig.APP_NAME} the home app so background starts are allowed.",
            ) {
                open(RingerController.roleIntent(context))
            }
            SettingsRow(
                "Health Connect",
                "Health readings and grants live in Settings › Health · tap to open",
            ) {
                onOpenHealth()
            }
            SectionLabel("MODULES")
            val a11yStatus = remember(resume) { OpagentAccessibilityService.statusLabel(context) }
            val shizukuStatus = remember(resume) { ShizukuState.statusLabel() }
            SettingsRow(
                "Accessibility",
                "$a11yStatus · read the screen and tap, type and scroll · tap to manage in Hub control",
                enabled = true,
            ) {
                onOpenHubControl()
            }
            SettingsRow(
                "Shizuku",
                "$shizukuStatus · shell commands (with Send approval) and Wi-Fi/Bluetooth toggles · tap to manage in Hub control",
                enabled = true,
            ) {
                onOpenHubControl()
            }
        }
        Spacer(Modifier.height(12.dp))
        SettingsBack(accent, onBackToSettings)
    }
}

@Composable
private fun PermissionStatusRow(
    title: String,
    granted: Boolean,
    explanation: String,
    onClick: () -> Unit,
) {
    SettingsRow(
        title,
        (if (granted) "Granted" else "Not granted") + " · " + explanation,
        enabled = true,
        onClick = onClick,
    )
}
