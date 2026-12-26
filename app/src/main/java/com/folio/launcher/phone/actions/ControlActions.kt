package com.folio.launcher.phone.actions

import com.folio.launcher.quiet.quiet
import android.os.PowerManager
import java.time.LocalTime
import java.time.ZonedDateTime
import android.app.NotificationManager
import android.provider.AlarmClock
import android.content.ActivityNotFoundException
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraManager
import android.media.AudioManager
import android.media.session.MediaController
import android.media.session.MediaSessionManager
import android.media.session.PlaybackState
import android.net.Uri
import android.os.Bundle
import android.os.VibrationEffect
import android.os.VibratorManager
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import com.folio.launcher.FolioApp
import com.folio.launcher.MainActivity
import com.folio.launcher.data.FolioSessionListener
import com.folio.launcher.data.RingerVisual
import com.folio.launcher.notify.HubNotices
import com.folio.launcher.notify.NoticeOnce
import com.folio.launcher.power.a11y.OpagentAccessibilityService
import java.net.URI
import java.util.Locale
import java.util.UUID
import kotlin.coroutines.resume
import kotlin.math.roundToInt
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonObjectBuilder
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

internal object RingerSetAction : PhoneAction {
    override val id = "ringer_set"
    override val kind = ActionKind.Act
    override val module = ActionModule.Core

    override fun needs(context: Context): List<String> = emptyList()

    override fun argsOk(context: Context, args: JsonObject): Boolean =
        args.stringArg("mode") in setOf("sound", "vibrate", "silent")

    // Sound, or anything that lifts a Silent or Do not disturb, is louder.
    override fun loud(context: Context, args: JsonObject): Boolean = when (args.stringArg("mode")) {
        "sound" -> true
        "vibrate" -> interruptions(context) > NotificationManager.INTERRUPTION_FILTER_ALL ||
            context.getSystemService(AudioManager::class.java).ringerMode == AudioManager.RINGER_MODE_SILENT
        // Silent is priority Do not disturb, which lets more through than total silence or alarms only.
        else -> interruptions(context) > NotificationManager.INTERRUPTION_FILTER_PRIORITY
    }

    override suspend fun run(context: Context, args: JsonObject): ActionResult {
        val mode = args.stringArg("mode") ?: return ActionResult.error("bad_args")
        val folio = context.applicationContext as? FolioApp ?: return ActionResult.error("failed:unavailable")
        when (mode) {
            "sound" -> folio.ringer.set(RingerVisual.Sound)
            "vibrate" -> folio.ringer.set(RingerVisual.Vibrate)
            "silent" -> {
                if (!folio.ringer.hasPolicyAccess()) return ActionResult.error("needs:${Needs.DND_ACCESS}")
                folio.ringer.set(RingerVisual.Silent)
            }
        }
        return ActionResult.ok(buildJsonObject {
            put("mode", mode)
            put("ringer", folio.ringer.visual.value.name.lowercase())
        })
    }
}

internal object DndSetAction : PhoneAction {
    override val id = "dnd_set"
    override val kind = ActionKind.Act
    override val module = ActionModule.Core

    override fun needs(context: Context): List<String> =
        if (Needs.hasDndAccess(context)) emptyList() else listOf(Needs.DND_ACCESS)

    override fun argsOk(context: Context, args: JsonObject): Boolean = args.boolArg("on") != null

    override fun loud(context: Context, args: JsonObject): Boolean =
        args.boolArg("on") != true || interruptions(context) > NotificationManager.INTERRUPTION_FILTER_PRIORITY

    override suspend fun run(context: Context, args: JsonObject): ActionResult {
        val on = args.boolArg("on") ?: return ActionResult.error("bad_args")
        val manager = context.getSystemService(NotificationManager::class.java)
            ?: return ActionResult.error("failed:unavailable")
        val done = runCatching {
            manager.setInterruptionFilter(
                if (on) NotificationManager.INTERRUPTION_FILTER_PRIORITY else NotificationManager.INTERRUPTION_FILTER_ALL,
            )
        }.isSuccess
        if (!done) return ActionResult.error("failed:dnd")
        return ActionResult.ok(buildJsonObject { put("on", on) })
    }
}

internal object VolumeSetAction : PhoneAction {
    override val id = "volume_set"
    override val kind = ActionKind.Act
    override val module = ActionModule.Core

    override fun needs(context: Context): List<String> = emptyList()

    override fun argsOk(context: Context, args: JsonObject): Boolean {
        if (args.stringArg("stream") !in setOf("ring", "media", "alarm", "notification")) return false
        val pct = args.intArg("pct") ?: return false
        return pct in 0..100
    }

    // The alarm stream is left alone either way: turned down, a wake alarm may not be heard.
    override fun loud(context: Context, args: JsonObject): Boolean {
        val stream = when (args.stringArg("stream")) {
            "ring" -> AudioManager.STREAM_RING
            "media" -> AudioManager.STREAM_MUSIC
            "notification" -> AudioManager.STREAM_NOTIFICATION
            else -> return true
        }
        val audio = context.getSystemService(AudioManager::class.java)
        val level = ((args.intArg("pct") ?: return false) * audio.getStreamMaxVolume(stream) / 100.0).roundToInt()
        // Any ring or notification level set on a silent ringer may end Silent.
        if (stream != AudioManager.STREAM_MUSIC && audio.ringerMode == AudioManager.RINGER_MODE_SILENT) return true
        return level > audio.getStreamVolume(stream)
    }

    override suspend fun run(context: Context, args: JsonObject): ActionResult {
        val streamName = args.stringArg("stream") ?: return ActionResult.error("bad_args")
        val pct = args.intArg("pct") ?: return ActionResult.error("bad_args")
        val stream = when (streamName) {
            "ring" -> AudioManager.STREAM_RING
            "media" -> AudioManager.STREAM_MUSIC
            "alarm" -> AudioManager.STREAM_ALARM
            "notification" -> AudioManager.STREAM_NOTIFICATION
            else -> return ActionResult.error("bad_args")
        }
        val audio = context.getSystemService(AudioManager::class.java)
            ?: return ActionResult.error("failed:unavailable")
        val max = runCatching { audio.getStreamMaxVolume(stream) }.getOrDefault(0)
        if (max <= 0) return ActionResult.error("failed:volume")
        val level = (pct * max / 100.0).roundToInt().coerceIn(0, max)
        val done = runCatching { audio.setStreamVolume(stream, level, 0) }.isSuccess
        if (!done) return ActionResult.error("failed:volume")
        return ActionResult.ok(buildJsonObject {
            put("stream", streamName)
            put("pct", pct)
            put("volume", level)
            put("max", max)
        })
    }
}

/** While quiet, words an action would have shown or said arrive as a silent notice instead. */
private fun quietNotice(
    context: Context,
    title: String,
    text: String,
    view: Intent? = null,
    result: JsonObjectBuilder.() -> Unit,
): ActionResult {
    if (!HubNotices.post(context, "do-" + UUID.randomUUID(), title, text, null, null, null, view)) {
        return ActionResult.error("failed:notify")
    }
    return ActionResult.ok(buildJsonObject {
        result()
        put("posted", true)
        put("quiet", true)
    })
}

private fun interruptions(context: Context): Int =
    context.getSystemService(NotificationManager::class.java).currentInterruptionFilter

private fun screenOff(context: Context): Boolean =
    !context.getSystemService(PowerManager::class.java).isInteractive

private fun backgroundStartNeeds(context: Context): List<String> =
    if (Needs.hasHomeRole(context) || OpagentAccessibilityService.isActive(context)) {
        emptyList()
    } else {
        listOf(Needs.HOME_ROLE)
    }

internal object OpenPageAction : PhoneAction {
    override val id = "open_page"
    override val kind = ActionKind.Act
    override val module = ActionModule.Core

    private val pages = setOf("home", "sessions", "day", "gym", "notebook", "feed", "health", "journal")
    private val collection = Regex("c\\.[a-z0-9_]{1,32}")

    override fun needs(context: Context): List<String> = backgroundStartNeeds(context)

    override fun argsOk(context: Context, args: JsonObject): Boolean {
        val page = args.stringArg("page") ?: return false
        return page in pages || collection.matches(page)
    }

    override suspend fun run(context: Context, args: JsonObject): ActionResult {
        val page = args.stringArg("page") ?: return ActionResult.error("bad_args")
        val intent = NoticeOnce.mark(Intent(context, MainActivity::class.java))
            .putExtra("open_page", page)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        return try {
            context.startActivity(intent)
            ActionResult.ok(buildJsonObject { put("page", page) })
        } catch (_: ActivityNotFoundException) {
            ActionResult.error("failed:open")
        }
    }
}

internal object OpenAppAction : PhoneAction {
    override val id = "open_app"
    override val kind = ActionKind.Act
    override val module = ActionModule.Core

    private val validPackage = Regex("[A-Za-z0-9_]+(\\.[A-Za-z0-9_]+)+")

    override fun needs(context: Context): List<String> = backgroundStartNeeds(context)

    override fun argsOk(context: Context, args: JsonObject): Boolean {
        val pkg = args.stringArg("package") ?: return false
        return pkg.length <= 200 && validPackage.matches(pkg)
    }

    override fun loud(context: Context, args: JsonObject): Boolean = screenOff(context)

    override suspend fun run(context: Context, args: JsonObject): ActionResult {
        val pkg = args.stringArg("package") ?: return ActionResult.error("bad_args")
        val launch = context.packageManager.getLaunchIntentForPackage(pkg)
            ?: return ActionResult.error("failed:not_found")
        launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        return try {
            context.startActivity(launch)
            ActionResult.ok(buildJsonObject { put("package", pkg) })
        } catch (_: ActivityNotFoundException) {
            ActionResult.error("failed:not_found")
        }
    }
}

internal object OpenUrlAction : PhoneAction {
    override val id = "open_url"
    override val kind = ActionKind.Act
    override val module = ActionModule.Core

    override fun needs(context: Context): List<String> = backgroundStartNeeds(context)

    override fun argsOk(context: Context, args: JsonObject): Boolean {
        val url = args.stringArg("url") ?: return false
        if (url.length !in 9..2048) return false
        if (!url.startsWith("https://")) return false
        if (url.any { it.isWhitespace() || it.isISOControl() }) return false
        return runCatching { URI(url).host?.isNotBlank() == true }.getOrDefault(false)
    }

    override suspend fun run(context: Context, args: JsonObject): ActionResult {
        val url = args.stringArg("url") ?: return ActionResult.error("bad_args")
        // https only, ACTION_VIEW, never Intent.parseUri.
        val uri = Uri.parse(url)
        val intent = Intent(Intent.ACTION_VIEW, uri).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        if (screenOff(context) && quiet(context)) {
            return quietNotice(context, "Link to open", url, view = intent) { put("url", url) }
        }
        return try {
            context.startActivity(intent)
            ActionResult.ok(buildJsonObject { put("url", url) })
        } catch (_: ActivityNotFoundException) {
            ActionResult.error("failed:no_browser")
        }
    }
}

internal object NotifyAction : PhoneAction {
    override val id = "notify"
    override val kind = ActionKind.Act
    override val module = ActionModule.Core

    override fun needs(context: Context): List<String> =
        listOfNotNull(Needs.postNotificationsMissing(context))

    override fun argsOk(context: Context, args: JsonObject): Boolean = HubNotices.parse(args) != null

    override suspend fun run(context: Context, args: JsonObject): ActionResult {
        val notice = HubNotices.parse(args) ?: return ActionResult.error("bad_args")
        val posted = HubNotices.post(
            context,
            "do-" + UUID.randomUUID(),
            notice.title,
            notice.text,
            notice.channel,
            notice.action,
            notice.sound,
        )
        if (!posted) return ActionResult.error("failed:notify")
        return ActionResult.ok(buildJsonObject {
            put("posted", true)
            // It went on the silent channel: nothing sounded and the screen stayed dark.
            if (quiet(context)) put("quiet", true)
        })
    }
}

internal object VibrateAction : PhoneAction {
    override val id = "vibrate"
    override val kind = ActionKind.Act
    override val module = ActionModule.Core

    override fun needs(context: Context): List<String> =
        listOfNotNull(Needs.missing(context, android.Manifest.permission.VIBRATE))

    override fun argsOk(context: Context, args: JsonObject): Boolean {
        if (!args.hasArg("ms")) return true
        val ms = args.intArg("ms") ?: return false
        return ms in 1..5000
    }

    override fun loud(context: Context, args: JsonObject): Boolean = true

    override suspend fun run(context: Context, args: JsonObject): ActionResult {
        val ms = args.intArg("ms") ?: 400
        val vibrator = context.getSystemService(VibratorManager::class.java)?.defaultVibrator
            ?: return ActionResult.error("failed:unavailable")
        val done = runCatching {
            vibrator.vibrate(VibrationEffect.createOneShot(ms.toLong(), VibrationEffect.DEFAULT_AMPLITUDE))
        }.isSuccess
        if (!done) return ActionResult.error("failed:vibrate")
        return ActionResult.ok(buildJsonObject { put("ms", ms) })
    }
}

internal object TorchAction : PhoneAction {
    override val id = "torch"
    override val kind = ActionKind.Act
    override val module = ActionModule.Core

    override fun needs(context: Context): List<String> = emptyList()

    override fun argsOk(context: Context, args: JsonObject): Boolean = args.boolArg("on") != null

    override fun loud(context: Context, args: JsonObject): Boolean = args.boolArg("on") == true

    override suspend fun run(context: Context, args: JsonObject): ActionResult {
        val on = args.boolArg("on") ?: return ActionResult.error("bad_args")
        val manager = context.getSystemService(CameraManager::class.java)
            ?: return ActionResult.error("failed:no_camera")
        val cameraId = findTorchCamera(manager) ?: return ActionResult.error("failed:no_flash")
        val done = runCatching { manager.setTorchMode(cameraId, on) }.isSuccess
        if (!done) return ActionResult.error("failed:torch")
        return ActionResult.ok(buildJsonObject { put("on", on) })
    }

    private fun findTorchCamera(manager: CameraManager): String? {
        val ids = runCatching { manager.cameraIdList.toList() }.getOrNull().orEmpty()
        if (ids.isEmpty()) return null
        var fallback: String? = null
        for (id in ids) {
            val characteristics = runCatching { manager.getCameraCharacteristics(id) }.getOrNull()
            if (characteristics == null) {
                if (fallback == null) fallback = id
                continue
            }
            val flash = characteristics.get(CameraCharacteristics.FLASH_INFO_AVAILABLE) == true
            val facing = characteristics.get(CameraCharacteristics.LENS_FACING)
            if (flash && facing == CameraCharacteristics.LENS_FACING_BACK) return id
            if (flash && fallback == null) fallback = id
        }
        return fallback
    }
}

internal object SpeakAction : PhoneAction {
    override val id = "speak"
    override val kind = ActionKind.Act
    override val module = ActionModule.Core

    /** Process-lifetime scope: speech finishes and shuts down after the action returns ok on onStart. */
    private val cleanupScope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    override fun needs(context: Context): List<String> = emptyList()

    override fun argsOk(context: Context, args: JsonObject): Boolean {
        val text = args.stringArg("text") ?: return false
        return text.isNotBlank() && text.length <= 500
    }

    override suspend fun run(context: Context, args: JsonObject): ActionResult {
        val text = args.stringArg("text") ?: return ActionResult.error("bad_args")
        if (quiet(context)) return quietNotice(context, "Not read aloud", text) { put("spoken", false) }
        return withContext(Dispatchers.Main.immediate) {
            val appContext = context.applicationContext
            val engine = suspendCancellableCoroutine<TextToSpeech?> { continuation ->
                var created: TextToSpeech? = null
                created = TextToSpeech(appContext) { status ->
                    if (continuation.isActive) {
                        if (status == TextToSpeech.SUCCESS) {
                            continuation.resume(created)
                        } else {
                            runCatching { created?.shutdown() }
                            continuation.resume(null)
                        }
                    } else {
                        runCatching { created?.shutdown() }
                    }
                }
                continuation.invokeOnCancellation {
                    runCatching { created?.shutdown() }
                }
            } ?: return@withContext ActionResult.error("failed:tts")

            var handedOff = false
            var backstop: Job? = null
            try {
                val language = runCatching { engine.setLanguage(Locale.getDefault()) }
                    .getOrDefault(TextToSpeech.LANG_NOT_SUPPORTED)
                if (language == TextToSpeech.LANG_MISSING_DATA || language == TextToSpeech.LANG_NOT_SUPPORTED) {
                    return@withContext ActionResult.error("failed:tts_language")
                }
                val started = CompletableDeferred<Boolean>()
                val utteranceId = UUID.randomUUID().toString()
                backstop = cleanupScope.launch {
                    delay(text.length * 80L + 5_000L)
                    runCatching { engine.stop() }
                    runCatching { engine.shutdown() }
                }
                val cleanup: () -> Unit = {
                    cleanupScope.launch {
                        runCatching { engine.stop() }
                        runCatching { engine.shutdown() }
                        backstop?.cancel()
                    }
                }
                engine.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                    override fun onStart(utteranceId: String?) {
                        started.complete(true)
                    }
                    override fun onDone(utteranceId: String?) {
                        cleanup()
                        started.complete(true)
                    }
                    @Deprecated("Deprecated in Java")
                    override fun onError(utteranceId: String?) {
                        cleanup()
                        started.complete(false)
                    }
                    override fun onError(utteranceId: String?, errorCode: Int) {
                        cleanup()
                        started.complete(false)
                    }
                })
                val params = Bundle().apply {
                    putInt(TextToSpeech.Engine.KEY_PARAM_STREAM, AudioManager.STREAM_MUSIC)
                }
                val speakResult = runCatching {
                    engine.speak(text, TextToSpeech.QUEUE_FLUSH, params, utteranceId)
                }.getOrDefault(TextToSpeech.ERROR)
                if (speakResult != TextToSpeech.SUCCESS) return@withContext ActionResult.error("failed:tts")
                if (!started.await()) return@withContext ActionResult.error("failed:tts")
                handedOff = true
                ActionResult.ok(buildJsonObject { put("spoken", true) })
            } finally {
                if (!handedOff) {
                    backstop?.cancel()
                    runCatching { engine.stop() }
                    runCatching { engine.shutdown() }
                }
            }
        }
    }
}

internal object MediaAction : PhoneAction {
    override val id = "media"
    override val kind = ActionKind.Act
    override val module = ActionModule.Core

    override fun needs(context: Context): List<String> =
        if (Needs.hasNotificationListener(context)) emptyList() else listOf(Needs.NOTIFICATION_LISTENER)

    override fun argsOk(context: Context, args: JsonObject): Boolean =
        args.stringArg("cmd") in setOf("play", "pause", "next", "prev")

    // Play, and a skip with nothing playing, which many players take as play.
    override fun loud(context: Context, args: JsonObject): Boolean = when (args.stringArg("cmd")) {
        "pause" -> false
        "play" -> true
        else -> !context.getSystemService(AudioManager::class.java).isMusicActive
    }

    override suspend fun run(context: Context, args: JsonObject): ActionResult = withContext(Dispatchers.IO) {
        val cmd = args.stringArg("cmd") ?: return@withContext ActionResult.error("bad_args")
        val manager = context.getSystemService(MediaSessionManager::class.java)
            ?: return@withContext ActionResult.error("failed:no_media")
        val listener = ComponentName(context, FolioSessionListener::class.java)
        val controllers = runCatching { manager.getActiveSessions(listener) }.getOrNull().orEmpty()
        val controller = pick(controllers, cmd) ?: return@withContext ActionResult.error("failed:no_media")
        val controls = controller.transportControls
        val done = runCatching {
            when (cmd) {
                "play" -> controls.play()
                "pause" -> controls.pause()
                "next" -> controls.skipToNext()
                "prev" -> controls.skipToPrevious()
            }
        }.isSuccess
        if (!done) return@withContext ActionResult.error("failed:media")
        ActionResult.ok(buildJsonObject { put("cmd", cmd) })
    }

    private fun pick(list: List<MediaController>, cmd: String): MediaController? {
        val playing = list.filter { it.playbackState?.isActive == true }
        val paused = list.filter { it.playbackState?.state == PlaybackState.STATE_PAUSED }
        val candidates = if (cmd == "play") paused.ifEmpty { playing } else playing.ifEmpty { paused }
        return candidates.firstOrNull { it.packageName.contains("spotify", ignoreCase = true) }
            ?: candidates.firstOrNull()
            ?: list.firstOrNull()
    }
}

internal object TimerStartAction : PhoneAction {
    override val id = "timer_start"
    override val kind = ActionKind.Act
    override val module = ActionModule.Core

    override fun needs(context: Context): List<String> = backgroundStartNeeds(context)

    override fun argsOk(context: Context, args: JsonObject): Boolean {
        val minutes = args.intArg("minutes") ?: return false
        if (minutes !in 1..1440) return false
        if (args.hasArg("label")) {
            val label = args.stringArg("label") ?: return false
            if (label.length > 60) return false
        }
        return true
    }

    override fun loud(context: Context, args: JsonObject): Boolean = true

    override suspend fun run(context: Context, args: JsonObject): ActionResult {
        val minutes = args.intArg("minutes") ?: return ActionResult.error("bad_args")
        val label = args.stringArg("label")?.takeIf { it.isNotEmpty() }
        val intent = Intent(AlarmClock.ACTION_SET_TIMER)
            .putExtra(AlarmClock.EXTRA_LENGTH, minutes * 60)
            .putExtra(AlarmClock.EXTRA_SKIP_UI, true)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        if (label != null) intent.putExtra(AlarmClock.EXTRA_MESSAGE, label)
        return try {
            context.startActivity(intent)
            ActionResult.ok(buildJsonObject { put("minutes", minutes) })
        } catch (_: ActivityNotFoundException) {
            ActionResult.error("failed:no_clock")
        }
    }
}

/** When an alarm set now for [hour]:[minute] rings, in the phone's own time. */
private fun nextAt(hour: Int, minute: Int): String {
    val now = ZonedDateTime.now()
    val at = LocalTime.of(hour, minute)
    val today = now.toLocalDate().atTime(at).atZone(now.zone)
    val next = if (today > now) today else now.toLocalDate().plusDays(1).atTime(at).atZone(now.zone)
    return next.toOffsetDateTime().toString()
}

internal object AlarmSetAction : PhoneAction {
    override val id = "alarm_set"
    override val kind = ActionKind.Act
    override val module = ActionModule.Core

    private val time = Regex("([01]?[0-9]|2[0-3]):[0-5][0-9]")

    override fun needs(context: Context): List<String> = backgroundStartNeeds(context)

    override fun argsOk(context: Context, args: JsonObject): Boolean {
        val at = args.stringArg("at") ?: return false
        if (!time.matches(at)) return false
        if (args.hasArg("label")) {
            val label = args.stringArg("label") ?: return false
            if (label.length > 60) return false
        }
        return true
    }

    override suspend fun run(context: Context, args: JsonObject): ActionResult {
        val at = args.stringArg("at") ?: return ActionResult.error("bad_args")
        val parts = at.split(":")
        val hour = parts.getOrNull(0)?.toIntOrNull() ?: return ActionResult.error("bad_args")
        val minute = parts.getOrNull(1)?.toIntOrNull() ?: return ActionResult.error("bad_args")
        val label = args.stringArg("label")?.takeIf { it.isNotEmpty() }
        val intent = Intent(AlarmClock.ACTION_SET_ALARM)
            .putExtra(AlarmClock.EXTRA_HOUR, hour)
            .putExtra(AlarmClock.EXTRA_MINUTES, minute)
            .putExtra(AlarmClock.EXTRA_SKIP_UI, true)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        if (label != null) intent.putExtra(AlarmClock.EXTRA_MESSAGE, label)
        return try {
            context.startActivity(intent)
            ActionResult.ok(buildJsonObject {
                put("at", at)
                put("rings_at", nextAt(hour, minute))
            })
        } catch (_: ActivityNotFoundException) {
            ActionResult.error("failed:no_clock")
        }
    }
}
