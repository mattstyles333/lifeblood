package com.folio.launcher.settings

import com.folio.launcher.quiet.QuietStore
import com.folio.launcher.quiet.pickQuietTime
import android.content.Context
import android.Manifest
import android.app.NotificationManager
import android.content.Intent
import android.content.pm.PackageManager
import android.media.AudioManager
import android.media.MediaPlayer
import android.os.Build
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.ScrollState
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.net.toUri
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import com.folio.launcher.BuildConfig
import com.folio.launcher.FolioApp
import com.folio.launcher.notify.PhoneSounds
import com.folio.launcher.notify.SoundChannels
import com.folio.launcher.notify.SoundRole
import com.folio.launcher.ui.PrintInk
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * Settings › Sounds: hear each Arrakis sound, open a role's Android channel settings, and add
 * the sounds to the phone's own notification sounds.
 */
@Composable
internal fun ColumnScope.SettingsSounds(
    scroll: ScrollState,
    accent: Color,
    onBackToSettings: () -> Unit,
) {
    val context = LocalContext.current
    val app = context.applicationContext as? FolioApp
    val store = app?.routine?.store
    val scope = rememberCoroutineScope()
    var tick by remember { mutableStateOf(0) }
    var notice by remember { mutableStateOf("") }
    var addResult by remember { mutableStateOf("") }
    var adding by remember { mutableStateOf(false) }
    val preview = remember { SoundPreview(context) }
    val request = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {
        tick++
    }

    LifecycleEventEffect(Lifecycle.Event.ON_RESUME) { tick++ }
    LaunchedEffect(Unit) {
        withContext(Dispatchers.IO) {
            runCatching { SoundChannels.ensure(context) }
        }
        tick++
    }
    DisposableEffect(Unit) {
        onDispose { preview.release() }
    }

    fun open(intent: Intent) {
        runCatching { context.startActivity(intent) }.onFailure {
            runCatching {
                context.startActivity(
                    Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, "package:${context.packageName}".toUri()),
                )
            }
        }
    }

    val resumed = tick
    val manager = context.getSystemService(NotificationManager::class.java)
    val allowed = remember(resumed) {
        val permission = Build.VERSION.SDK_INT < 33 ||
            context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED
        permission && manager?.areNotificationsEnabled() == true
    }

    Text(
        "Sounds",
        color = PrintInk,
        fontFamily = FontFamily.Serif,
        fontWeight = FontWeight.Light,
        fontSize = 28.sp,
    )
    Spacer(Modifier.height(28.dp))
    Column(
        Modifier
            .weight(1f)
            .verticalScroll(scroll),
    ) {
        Text(
            "Arrakis · 11 sounds. Each role plays its own sound when ${BuildConfig.APP_NAME} notifies you.",
            color = PrintInk.copy(alpha = 0.4f),
            fontSize = 12.sp,
        )
        if (notice.isNotEmpty()) {
            Text(
                notice,
                color = PrintInk.copy(alpha = 0.4f),
                fontSize = 12.sp,
                modifier = Modifier.padding(top = 8.dp),
            )
        }
        if (!allowed) {
            Spacer(Modifier.height(8.dp))
            SettingsRow(
                "Allow notifications",
                if (Build.VERSION.SDK_INT >= 33 &&
                    context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
                ) {
                    "Tap to allow"
                } else {
                    "Notifications are off in Android settings"
                },
            ) {
                val needsPermission = Build.VERSION.SDK_INT >= 33 &&
                    context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
                if (needsPermission && store != null && !store.askedForNotifications) {
                    store.askedForNotifications = true
                    request.launch(Manifest.permission.POST_NOTIFICATIONS)
                } else {
                    open(
                        Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                            .putExtra(Settings.EXTRA_APP_PACKAGE, context.packageName),
                    )
                }
            }
        }
        Spacer(Modifier.height(8.dp))
        val sleep = remember { QuietStore(context) }
        key(resumed) {
            SwitchRow(QuietStore.LABEL, QuietStore.HELP, sleep.on, accent, true, "quiet", onChange = {
                sleep.on = it
                tick++
            })
            if (sleep.on) {
                SettingsRow("From", sleep.from.toString()) { pickQuietTime(context, until = false) { tick++ } }
                SettingsRow("Until", sleep.untilWords(context)) { pickQuietTime(context, until = true) { tick++ } }
            }
        }
        Spacer(Modifier.height(8.dp))
        for (role in SoundRole.entries) {
            val off = remember(resumed, role) {
                manager?.getNotificationChannel(SoundChannels.id(role))?.importance ==
                    NotificationManager.IMPORTANCE_NONE
            }
            SoundRoleRow(
                role = role,
                off = off,
                onPlay = { notice = preview.play(role) },
                onOpen = {
                    open(
                        Intent(Settings.ACTION_CHANNEL_NOTIFICATION_SETTINGS)
                            .putExtra(Settings.EXTRA_APP_PACKAGE, context.packageName)
                            .putExtra(Settings.EXTRA_CHANNEL_ID, SoundChannels.id(role)),
                    )
                },
            )
        }
        SectionLabel("PHONE SOUNDS")
        SettingsRow(
            "Add to phone sounds",
            "So WhatsApp and other apps can use them",
            enabled = !adding,
        ) {
            if (adding) return@SettingsRow
            adding = true
            addResult = ""
            scope.launch {
                val result = PhoneSounds.addAll(context)
                addResult = result.line
                adding = false
            }
        }
        if (addResult.isNotEmpty()) {
            Text(
                addResult,
                color = PrintInk.copy(alpha = 0.4f),
                fontSize = 12.sp,
                modifier = Modifier.padding(bottom = 8.dp),
            )
        }
    }
    Spacer(Modifier.height(12.dp))
    SettingsBack(accent, onBackToSettings)
}

/** Plays one role's sound at a time. Main thread. */
internal class SoundPreview(private val context: Context) {
    private var player: MediaPlayer? = null

    fun release() {
        runCatching { player?.release() }
        player = null
    }

    /** What to say about it; "" when it plays. */
    fun play(role: SoundRole): String {
        val audio = context.getSystemService(AudioManager::class.java)
        if (audio != null && audio.ringerMode != AudioManager.RINGER_MODE_NORMAL) return "Phone is on silent"
        release()
        val mp = runCatching {
            MediaPlayer.create(context.applicationContext, role.raw)?.also { created ->
                created.setOnCompletionListener { done ->
                    runCatching { done.release() }
                    if (player === done) player = null
                }
                created.setOnErrorListener { bad, _, _ ->
                    runCatching { bad.release() }
                    if (player === bad) player = null
                    true
                }
                created.start()
            }
        }.getOrNull() ?: return "Couldn't play the sound"
        player = mp
        return ""
    }
}

@Composable
private fun SoundRoleRow(
    role: SoundRole,
    off: Boolean,
    onPlay: () -> Unit,
    onOpen: () -> Unit,
) {
    Row(
        Modifier
            .fillMaxWidth()
            .heightIn(min = 48.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(
            Modifier
                .weight(1f)
                .clickable(role = Role.Button, onClick = onOpen)
                .padding(vertical = 12.dp),
        ) {
            Text(role.label, color = PrintInk, fontSize = 16.sp)
            if (off) {
                Text("Off", color = PrintInk.copy(alpha = 0.4f), fontSize = 12.sp)
            }
        }
        Spacer(Modifier.width(8.dp))
        Text(
            "Play",
            color = PrintInk.copy(alpha = 0.55f),
            fontSize = 13.sp,
            modifier = Modifier
                .clickable(role = Role.Button, onClick = onPlay)
                .semantics { contentDescription = "Play ${role.label}" }
                .padding(horizontal = 12.dp, vertical = 12.dp),
        )
    }
}
