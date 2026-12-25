package com.folio.launcher.search

import android.Manifest
import android.content.ComponentName
import android.content.Context
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.Stable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.platform.LocalWindowInfo
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.currentStateAsState
import com.folio.launcher.notebook.Hex
import com.folio.launcher.notebook.voiceSource

private const val ALLOW_MIC = "Allow microphone in App info to talk"

/**
 * One spoken phrase through Hex, written into the search field. It never sends or opens anything,
 * and neither the audio nor the words are stored or logged. Each text replaces the one before it,
 * so call [cancel] when the owner types, sends or closes Search.
 */
@Stable
internal class VoiceSearch(private val context: Context) {
    var available by mutableStateOf(false)
        internal set
    /** The microphone is on. */
    var listening by mutableStateOf(false)
        private set
    /** The microphone is off and the final text is on its way. */
    var writing by mutableStateOf(false)
        private set
    var message by mutableStateOf("")
        internal set

    internal var component: ComponentName? = null
    internal var onText: (String) -> Unit = {}
    internal var ready: () -> Boolean = { false }
    internal var askPermission: () -> Unit = {}
    private var hex: Hex? = null

    /** Starts a phrase, or ends the one being spoken and keeps its words. */
    fun toggle() {
        if (listening) {
            hex?.stop()
            return
        }
        if (writing || !ready()) return
        val target = component ?: return
        message = ""
        if (context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            askPermission()
            return
        }
        listening = true
        runCatching {
            val session = Hex(
                context, target, handsFree = false,
                checkpoint = { write(it); true },
                finished = ::finish,
                once = true,
                partial = ::write,
                ended = { listening = false; writing = true },
            )
            hex = session
            session.start()
        }.onFailure {
            cancel()
            message = "Couldn't start Hex"
        }
    }

    /** Turns the microphone off and drops the phrase. Nothing arrives from it afterwards. */
    fun cancel() {
        hex?.cancel()
        hex = null
        listening = false
        writing = false
    }

    private fun write(text: String) = onText(text.trim())

    private fun finish(notice: String) {
        hex = null
        listening = false
        writing = false
        message = notice
    }
}

@Composable
internal fun rememberVoiceSearch(visible: Boolean, onText: (String) -> Unit): VoiceSearch {
    val context = LocalContext.current
    val view = LocalView.current
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    val voice = remember(context) { VoiceSearch(context) }
    val shown by rememberUpdatedState(visible)
    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {
        if (shown) voice.message = if (it) "Tap the mic to talk" else ALLOW_MIC
    }
    val enabled = visible && LocalWindowInfo.current.isWindowFocused &&
        lifecycle.currentStateAsState().value == Lifecycle.State.RESUMED
    // Looked up again each time Search comes to the front: Hex may have been installed or turned on.
    val component = remember(context, enabled) { voiceSource(context).component }
    SideEffect {
        voice.component = component
        voice.available = component != null
        voice.onText = onText
        voice.ready = {
            shown && view.hasWindowFocus() && lifecycle.currentState == Lifecycle.State.RESUMED
        }
        voice.askPermission = { launcher.launch(Manifest.permission.RECORD_AUDIO) }
    }
    DisposableEffect(voice, enabled, lifecycle) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_PAUSE) voice.cancel()
        }
        lifecycle.addObserver(observer)
        onDispose {
            lifecycle.removeObserver(observer)
            voice.cancel()
        }
    }
    // The permission dialog takes focus, so a message only goes when Search itself closes.
    DisposableEffect(voice, visible) {
        onDispose { voice.message = "" }
    }
    if (voice.listening) DisposableEffect(view) {
        val previous = view.keepScreenOn
        view.keepScreenOn = true
        onDispose { view.keepScreenOn = previous }
    }
    return voice
}
