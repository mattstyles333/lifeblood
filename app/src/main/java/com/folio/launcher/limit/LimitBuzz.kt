package com.folio.launcher.limit

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioManager
import android.os.Build
import android.os.VibrationAttributes
import android.os.VibrationEffect
import android.os.VibratorManager
import com.folio.launcher.quiet.quiet

/**
 * The buzz, as an alarm's vibration. From the background Android (12 on) plays only ringtone, alarm, notification,
 * communication request, hardware feedback and physical emulation: a touch usage is dropped, and so are media,
 * accessibility and unknown. Ringtone and notification are dropped on a silent ringer. Alarm plays there and on
 * vibrate, and in battery saver, at the phone's alarm vibration strength. An alarm also passes most Do not disturb
 * settings, so [quiet] is checked here.
 */
internal class LimitBuzz(private val context: Context) {
    private val vibrator = context.getSystemService(VibratorManager::class.java)?.defaultVibrator
    private val audio = context.getSystemService(AudioManager::class.java)

    /** In or ringing for a call, or [quiet]: Do not disturb, Opagent's own Silent included, or asleep. */
    fun muted(): Boolean = audio.mode != AudioManager.MODE_NORMAL || quiet(context)

    fun play(buzz: Buzz) {
        runCatching {
            val motor = vibrator?.takeIf { it.hasVibrator() } ?: return
            val effect = VibrationEffect.createOneShot(buzz.ms, buzz.amplitude)
            if (Build.VERSION.SDK_INT >= 33) {
                motor.vibrate(effect, VibrationAttributes.createForUsage(VibrationAttributes.USAGE_ALARM))
            } else {
                @Suppress("DEPRECATION")
                motor.vibrate(effect, AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM).build())
            }
        }
    }

    /** Stops Opagent's own vibration at once. */
    fun stop() {
        runCatching { vibrator?.cancel() }
    }
}
