package com.folio.launcher.notebook

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.*
import com.folio.launcher.BuildConfig

internal data class VoiceSource(val component: ComponentName?, val installed: Boolean, val useHub: Boolean) {
    val hex get() = component.takeUnless { useHub }
}

internal fun voiceSource(context: Context): VoiceSource {
    val packages = setOf("ly.anoma.hex", "ly.anoma.hex.preview")
    val pm = context.packageManager
    val service = pm.queryIntentServices(Intent(RecognitionService.SERVICE_INTERFACE), 0)
        .map { it.serviceInfo }.firstOrNull {
            it.packageName in packages && it.name == "ly.anoma.hex.HexRecognitionService" && it.exported
        }
    val installed = service != null || packages.any { runCatching { pm.getApplicationInfo(it, 0) }.isSuccess }
    return VoiceSource(service?.let { ComponentName(it.packageName, it.name) }, installed,
        context.getSharedPreferences("notebook", 0).getBoolean("hub", false))
}

/**
 * One recognizer per note. Only a terminal callback may start the next segment.
 * [once] takes a single utterance instead: it ends itself, [partial] gets the text so far and
 * [ended] says the microphone part is over and the final text is on its way.
 */
internal class Hex(
    context: Context, component: ComponentName, private val handsFree: Boolean,
    private val checkpoint: (String) -> Boolean,
    private val finished: (String) -> Unit,
    private val once: Boolean = false,
    private val partial: ((String) -> Unit)? = null,
    private val ended: () -> Unit = {},
    private val ready: () -> Unit = {},
) : RecognitionListener {
    private val recognizer = SpeechRecognizer.createSpeechRecognizer(context, component)
    private val handler = Handler(Looper.getMainLooper())
    private var stopping = false
    private var closed = false
    private var speaking = false
    private var heard = false
    private val quiet = Runnable { stop(if (once) "" else "Stopped after 30 s of quiet · saved") }
    private val limit = Runnable { stop() }
    private val timeout = Runnable { close("Hex didn't answer · try again") }
    private var notice = ""
    private val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
        .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
        .putExtra(RecognizerIntent.EXTRA_LANGUAGE, "en-GB")
        .putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, if (once) 1_500L else 10_000L)
        .apply { if (partial != null) putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true) }

    fun start() {
        recognizer.setRecognitionListener(this)
        if (handsFree) handler.postDelayed(quiet, 30_000)
        if (once) {
            handler.postDelayed(quiet, 10_000)
            handler.postDelayed(limit, 60_000)
        }
        listen()
    }

    private fun listen() {
        if (closed || stopping) return
        runCatching { recognizer.startListening(intent) }.onFailure { close("Couldn't start Hex") }
    }

    fun stop(reason: String = "") {
        if (closed || stopping) return
        stopping = true
        notice = reason
        handler.removeCallbacks(quiet)
        handler.postDelayed(timeout, 10_000)
        ended()
        runCatching { recognizer.stopListening() }.onFailure { close("Hex didn't answer · try again") }
    }

    fun cancel() {
        if (closed) return
        closed = true
        handler.removeCallbacksAndMessages(null)
        runCatching { recognizer.destroy() }
    }

    private fun close(error: String) {
        if (closed) return
        cancel()
        finished(error)
    }

    override fun onBeginningOfSpeech() {
        speaking = true
        handler.removeCallbacks(quiet)
    }

    override fun onEndOfSpeech() {
        if (closed) return
        if (handsFree && speaking && !stopping) handler.postDelayed(quiet, 30_000)
        speaking = false
        handler.postDelayed(timeout, 10_000)
        if (once) handler.removeCallbacks(quiet)
        ended()
    }

    private fun segment(text: String?) {
        if (closed) return
        handler.removeCallbacks(timeout)
        if (speaking) {
            speaking = false
            if (handsFree && !stopping) handler.postDelayed(quiet, 30_000)
        }
        if (!text.isNullOrBlank() && !checkpoint(text)) return close("Couldn't save · Retry")
        if (once) return close(if (text.isNullOrBlank() && !heard) "Nothing heard · try again" else "")
        if (stopping) close(notice) else listen()
    }

    override fun onResults(results: Bundle) =
        segment(results.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull())

    override fun onError(error: Int) {
        when (error) {
            SpeechRecognizer.ERROR_NO_MATCH, SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> segment(null)
            SpeechRecognizer.ERROR_RECOGNIZER_BUSY -> close("Hex is busy in another app")
            SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> close("Allow microphone in App info for Hex and ${BuildConfig.APP_NAME}")
            else -> close("Hex didn't answer · try again")
        }
    }

    override fun onReadyForSpeech(params: Bundle?) {
        if (!closed && !stopping) ready()
    }
    override fun onRmsChanged(rmsdB: Float) = Unit
    override fun onBufferReceived(buffer: ByteArray?) = Unit
    override fun onPartialResults(partialResults: Bundle?) {
        if (closed || partial == null) return
        val text = partialResults?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()
        if (text.isNullOrBlank()) return
        heard = true
        handler.removeCallbacks(quiet)
        partial.invoke(text)
    }
    override fun onEvent(eventType: Int, params: Bundle?) = Unit
}
