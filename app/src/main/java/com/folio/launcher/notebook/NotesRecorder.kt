package com.folio.launcher.notebook

import com.folio.launcher.quiet.quiet
import com.folio.launcher.handover.Handover
import android.content.Context
import android.content.ComponentName
import android.os.Handler
import android.os.Looper
import org.json.JSONObject
import android.media.MediaRecorder
import android.os.SystemClock
import androidx.compose.runtime.*
import com.folio.launcher.data.FolioBuzz
import java.io.File

/** Main thread only. Release, pause, disposal and MediaRecorder callbacks can race to stop. */
internal class NotesRecorder(private val context: Context, private val queue: NotesOutbox) {
    private var device: MediaRecorder? = null
    private lateinit var file: File
    private var startMs = 0L
    private val handler = Handler(Looper.getMainLooper())
    private var hex: Hex? = null
    private var words = ""
    private var duration = 0L
    private var original: File? = null
    private val limit = Runnable { stop(byItself = true) }
    var handsFree by mutableStateOf(false)
        private set
    var writing by mutableStateOf(false)
        private set
    var discarded by mutableStateOf(false)
        private set
    var retry by mutableStateOf(false)
        private set
    var active by mutableStateOf(false)
        private set
    var message by mutableStateOf("")
    /** Presses of record that were taken up: the same words after another one are said again. */
    var tries by mutableIntStateOf(0)
        private set

    fun start(component: ComponentName?, tap: Boolean) {
        if (active || writing || discarded || retry) return
        tries++
        if (!Handover.mayWork()) {
            message = Handover.refusal()
            return
        }
        handsFree = tap
        words = ""
        duration = 0
        message = ""
        file = runCatching { queue.begin(component != null) }.getOrElse {
            message = "Couldn’t start recording"
            return
        }
        if (component != null) {
            startMs = SystemClock.elapsedRealtime()
            active = true
            handler.postDelayed(limit, 600_000)
            runCatching {
                val session = Hex(context, component, tap, { text ->
                    words = if (words.isEmpty()) text else "$words $text"
                    checkpoint()
                }, ::transcribed)
                hex = session
                session.start()
            }.onFailure { transcribed("Couldn't start Hex") }
            return
        }
        try {
            val mic = MediaRecorder(context)
            device = mic
            mic.setAudioSource(MediaRecorder.AudioSource.MIC)
            // ADTS frames survive process death without a final MP4 index. Mux on upload.
            mic.setOutputFormat(MediaRecorder.OutputFormat.AAC_ADTS)
            mic.setAudioEncoder(MediaRecorder.AudioEncoder.AAC)
            mic.setAudioChannels(1)
            mic.setAudioSamplingRate(44100)
            mic.setAudioEncodingBitRate(64000)
            mic.setMaxDuration(600_000)
            mic.setOutputFile(file)
            mic.setOnInfoListener { source, what, _ ->
                if (source === device && what == MediaRecorder.MEDIA_RECORDER_INFO_MAX_DURATION_REACHED) stop(byItself = true)
            }
            mic.setOnErrorListener { source, _, _ -> if (source === device) stop(byItself = true) }
            mic.prepare()
            mic.start()
            startMs = SystemClock.elapsedRealtime()
            active = true
            runCatching { FolioBuzz.play(context) }
        } catch (_: Exception) {
            runCatching { device?.release() }
            device = null
            file.delete()
            queue.finish()
            message = "Couldn’t start the microphone"
        }
    }

    /** [byItself]: the time limit or a recorder error, not the owner, so no buzz while quiet. */
    fun stop(byItself: Boolean = false) {
        if (!active) return
        active = false
        handler.removeCallbacks(limit)
        hex?.let {
            duration = SystemClock.elapsedRealtime() - startMs
            writing = true
            it.stop()
            return
        }
        val mic = device ?: return
        device = null
        val short = SystemClock.elapsedRealtime() - startMs < 1000
        val stopped = runCatching { mic.stop() }.isSuccess
        runCatching { mic.release() }
        if (short) {
            file.delete()
            message = "Record for at least a second"
        } else if (!stopped) message = "Recording interrupted"
        if (!discarded) queue.finish()
        if (!byItself || !quiet(context)) runCatching { FolioBuzz.play(context) }
    }

    // Atomic snapshots are excluded from drain by the outbox reservation until save.
    // After process death the last complete snapshot becomes a normal queued note.
    private fun checkpoint(): Boolean = runCatching {
        val ms = duration.takeIf { it > 0 } ?: (SystemClock.elapsedRealtime() - startMs)
        val payload = JSONObject().put("duration_s", ms / 1000.0).put("text", words)
        val tmp = File("$file.tmp")
        tmp.outputStream().use { it.write(payload.toString().toByteArray()); it.fd.sync() }
        check(tmp.renameTo(file))
    }.isSuccess

    private fun transcribed(result: String) {
        handler.removeCallbacks(limit)
        hex = null
        active = false
        writing = false
        if (duration == 0L) duration = SystemClock.elapsedRealtime() - startMs
        message = when {
            words.isEmpty() && (result.isEmpty() || result.startsWith("Stopped")) ->
                "Nothing heard · tap or hold to try again"
            else -> result
        }
        if (!discarded) save()
    }

    fun save() {
        retry = words.isNotEmpty() && !checkpoint()
        if (retry) {
            message = "Couldn't save"
            return
        }
        original = null
        queue.finish()
    }

    // Move out of the recoverable queue before stopping so a kill cannot send a discard.
    fun discard() {
        if (!active || !handsFree) return
        val hidden = File("$file.discard")
        if (file.exists() && !file.renameTo(hidden)) {
            message = "Couldn't discard"
            return
        }
        original = file
        file = hidden
        discarded = true
        stop()
        handler.postDelayed(expire, 3000)
    }

    private val expire = Runnable {
        hex?.cancel()
        hex = null
        writing = false
        file.delete()
        original = null
        words = ""
        discarded = false
        message = ""
        queue.finish()
    }

    fun undo() {
        if (!discarded) return
        handler.removeCallbacks(expire)
        // Restore the last checkpoint before waiting for Hex's final callback.
        // The outbox still reserves this path, so drain cannot send it early.
        val target = checkNotNull(original)
        if (file.exists() && !file.renameTo(target)) {
            message = "Couldn't restore · tap Undo again"
            return
        }
        file = target
        original = null
        if (message == "Couldn't restore · tap Undo again") message = ""
        discarded = false
        if (!writing) save()
    }
}
