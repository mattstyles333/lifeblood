package com.folio.launcher.notify

import android.app.NotificationManager.IMPORTANCE_DEFAULT
import android.app.NotificationManager.IMPORTANCE_HIGH
import androidx.annotation.RawRes
import com.folio.launcher.R

const val SOUND_SET_VERSION = 1

enum class SoundRole(val wire: String, val label: String, @RawRes val raw: Int, val importance: Int) {
    Nudge("nudge", "Nudge", R.raw.snd_nudge, IMPORTANCE_DEFAULT),
    Soon("soon", "Starting soon", R.raw.snd_soon, IMPORTANCE_DEFAULT),
    Message("message", "Message", R.raw.snd_message, IMPORTANCE_DEFAULT),
    PersonA("person_a", "Person A", R.raw.snd_person_a, IMPORTANCE_DEFAULT),
    PersonB("person_b", "Person B", R.raw.snd_person_b, IMPORTANCE_DEFAULT),
    PersonC("person_c", "Person C", R.raw.snd_person_c, IMPORTANCE_DEFAULT),
    PersonD("person_d", "Person D", R.raw.snd_person_d, IMPORTANCE_DEFAULT),
    AgentDone("agent_done", "Agent done", R.raw.snd_agent_done, IMPORTANCE_DEFAULT),
    Good("good", "Good news", R.raw.snd_good, IMPORTANCE_DEFAULT),
    Bad("bad", "Bad news", R.raw.snd_bad, IMPORTANCE_DEFAULT),
    AgentNeedsYou("agent_needs_you", "Agent needs you", R.raw.snd_agent_needs_you, IMPORTANCE_HIGH);

    companion object {
        fun fromWire(s: String?): SoundRole? = entries.find { it.wire == s }

        fun forChannel(channel: String?): SoundRole = when (channel) {
            "routine", "gym" -> Nudge
            "agent" -> AgentDone
            else -> Message
        }
    }
}
