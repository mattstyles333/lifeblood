package com.folio.launcher.next

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioManager
import com.folio.launcher.R
import com.folio.launcher.notebook.Hex
import com.folio.launcher.notebook.voiceSource
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.update

/**
 * Search's microphone: one spoken phrase through Hex, as in `search/VoiceSearch.kt`. It starts on a press and at no other
 * time, and only while [ready]. Nothing said is stored, logged or sent anywhere from here. Main thread only.
 */
internal class Ears(
    private val context: Context,
    private val ready: () -> Boolean,
    private val askPermission: () -> Unit,
) {
    /** [mic] is "off", "listening" or "done": the phrase is over and its last words are on their way. */
    data class State(val mic: String = "off", val heard: String = "", val available: Boolean = false, val note: String = "")

    private val _state = MutableStateFlow(State())
    val state: StateFlow<State> = _state
    private var hex: Hex? = null

    private val audio = context.getSystemService(AudioManager::class.java)
    private val focus = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT)
        .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANT).build())
        // Not for a duck: a message's chime doesn't end the phrase.
        .setOnAudioFocusChangeListener {
            if (it == AudioManager.AUDIOFOCUS_LOSS || it == AudioManager.AUDIOFOCUS_LOSS_TRANSIENT) off()
        }
        .build()

    // A call that rings without a sound asks for no audio focus, but it does change the mode.
    private val calls = AudioManager.OnModeChangedListener { if (it != AudioManager.MODE_NORMAL) off() }
    private var holding = false

    /** Everything this phrase has been so far: the field repeats it a moment later, when more may have been heard. */
    private val said = HashSet<String>()

    /** Hex may have been installed or turned on since. */
    fun look() {
        val found = voiceSource(context).component != null
        _state.update { it.copy(available = found) }
    }

    fun on() {
        if (_state.value.mic != "off" || !ready()) return
        val component = voiceSource(context).component ?: return
        if (context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            askPermission()
            return
        }
        said.clear()
        _state.update { it.copy(mic = "listening", heard = "", note = "") }
        runCatching {
            val session = Hex(
                context, component, handsFree = false,
                checkpoint = { hear(it); true },
                finished = { note ->
                    hex = null
                    release()
                    _state.update { it.copy(mic = "off", note = note) }
                },
                once = true,
                partial = ::hear,
                ended = {
                    release()
                    _state.update { it.copy(mic = "done") }
                },
                // Not before it listens: a recogniser that asks for the focus as it starts would take it from us.
                ready = ::hold,
            )
            hex = session
            session.start()
        }.onFailure {
            cancel()
            _state.update { it.copy(note = context.getString(R.string.mic_failed)) }
        }
    }

    /** Ends the phrase and keeps its words. */
    fun off() {
        if (_state.value.mic == "listening") hex?.stop()
    }

    /** Ends it and drops what comes after. */
    fun cancel() {
        hex?.cancel()
        hex = null
        release()
        said.clear()
        _state.update { it.copy(mic = "off", heard = "", note = "") }
    }

    /** The words in the field changed. If they were never heard, the owner typed or closed Search, and that wins. */
    fun typed(words: String) {
        if (words.trim() !in said) cancel()
    }

    /** A send that opened nothing is said where the microphone's notes are. */
    fun failed(to: String) {
        val name = when (to) { "web" -> "Google"; "maps" -> "Maps"; "music" -> "Spotify"; else -> "that app" }
        _state.update { it.copy(note = "Couldn't open $name") }
    }

    fun answered(granted: Boolean) {
        _state.update { it.copy(note = context.getString(if (granted) R.string.mic_ready else R.string.mic_refused)) }
    }

    private fun hold() {
        if (holding) return
        holding = true
        audio.addOnModeChangedListener(context.mainExecutor, calls)
        audio.requestAudioFocus(focus)
    }

    private fun release() {
        if (!holding) return
        holding = false
        audio.removeOnModeChangedListener(calls)
        audio.abandonAudioFocusRequest(focus)
    }

    private fun hear(words: String) {
        val heard = words.replace('\n', ' ').trim()
        if (heard.isNotEmpty()) said += heard
        _state.update { it.copy(heard = heard) }
    }
}
