package com.folio.launcher.home

import android.Manifest
import android.animation.ValueAnimator
import android.os.SystemClock
import androidx.compose.animation.core.*
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.*
import androidx.compose.foundation.gestures.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.semantics.*
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalWindowInfo
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.core.content.edit
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.currentStateAsState
import com.folio.launcher.FolioApp
import com.folio.launcher.notebook.*
import com.folio.launcher.ui.*
import java.time.ZoneId
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import kotlinx.coroutines.*

private val clock = DateTimeFormatter.ofPattern("HH:mm")
private val stamp = DateTimeFormatter.ofPattern("EEE d MMM · HH:mm")
private val day = DateTimeFormatter.ofPattern("d MMM")
private val dated = DateTimeFormatter.ofPattern("d MMM yyyy")
private enum class Load { Loading, Failed, Ready }

@Composable
internal fun NotebookPage(visible: Boolean) {
    val app = LocalContext.current.applicationContext as FolioApp
    val address by produceState<String?>(null, app) { value = app.hub.saved().address }
    val hub = address ?: return
    if (hub.isEmpty()) {
        LifePage {
            LifeHeader("Notebook")
            LifeLead(title = "Notebook needs your hub", meta = "Settings › Hub")
        }
    } else {
        Notebook(remember(app, hub) { NotesOutbox(app, hub) }, visible)
    }
}

@Composable
private fun Notebook(queue: NotesOutbox, visible: Boolean) {
    val scope = rememberCoroutineScope()
    val revision by NotesOutbox.changes.collectAsState()
    var search by remember { mutableStateOf("") }
    var draft by remember { mutableStateOf("") }
    var saving by remember { mutableStateOf(false) }
    var before by remember(search) { mutableStateOf<String?>(null) }
    var next by remember { mutableStateOf<String?>(null) }
    var notes by remember(search) { mutableStateOf(emptyList<Note>()) }
    // Keep Search mounted while clearing a query reloads the unfiltered list.
    var hasSavedNotes by remember { mutableStateOf(false) }
    var pending by remember { mutableStateOf(emptyList<Pending>()) }
    var selected by remember { mutableStateOf<Note?>(null) }
    var refresh by remember { mutableIntStateOf(0) }
    var status by remember(search) { mutableStateOf(Load.Loading) }
    var saveFailed by remember { mutableStateOf(false) }
    LaunchedEffect(revision, visible, refresh) {
        pending = withContext(Dispatchers.IO) { queue.pending() }
        before = null
    }
    LaunchedEffect(search, before, revision, visible, refresh) {
        if (!visible) return@LaunchedEffect
        status = Load.Loading
        delay(300)
        val page = queue.api.list(search.trim(), before)
        if (page == null) {
            status = Load.Failed
        } else {
            notes = ((if (before == null) emptyList() else notes) + page.items).distinctBy { it.id }
            if (search.isBlank() || notes.isNotEmpty()) hasSavedNotes = notes.isNotEmpty()
            next = page.before
            status = Load.Ready
        }
    }
    val zone = ZoneId.systemDefault()
    val today = LocalDate.now(zone)
    val groups = remember(notes, pending, zone) {
        notes.filterNot { n -> pending.any { it.id == n.id } }.groupBy { it.time.atZone(zone).toLocalDate() }
    }
    Column(Modifier.fillMaxSize().safeDrawingPadding().padding(16.dp, 24.dp, 16.dp, 16.dp)) {
        LifeHeader("Notebook")
        Spacer(Modifier.height(24.dp))
        LineField(draft, { if (it.length <= 20_000) draft = it }, "Write it down…", LifeTitleStyle,
            6, enabled = !saving, modifier = Modifier.lifeInset().semantics { contentDescription = "Write it down…" })
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.weight(1f)) { if (saveFailed) Meta("Couldn’t save · Try Save again") }
            QuietButton(if (saving) "Saving…" else "Save", {
                saving = true
                saveFailed = false
                scope.launch {
                    if (queue.write(draft)) draft = "" else saveFailed = true
                    saving = false
                }
            }, enabled = !saving && draft.isNotBlank())
        }
        Spacer(Modifier.height(24.dp))
        if (hasSavedNotes || pending.isNotEmpty() || search.isNotEmpty()) {
            LineField(search, { search = it }, "Search notes", LifeRowStyle, 1,
                modifier = Modifier.lifeInset().semantics { contentDescription = "Search notes" }, restingLineAlpha = .12f)
        }
        LazyColumn(Modifier.weight(1f).fillMaxWidth(), contentPadding = PaddingValues(vertical = 24.dp)) {
            if (pending.isNotEmpty()) {
                item { LifeLabel("Waiting to send") }
                items(pending) { item ->
                    val kind = if (item.file.extension == "aac") "Voice note" else "Written note"
                    val state = if (item.failed) "couldn't send" else "sending"
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("$kind · ${clock.format(item.time.atZone(zone))} · $state",
                            Modifier.weight(1f).lifeInset(), style = LifeMetaStyle, color = FrostMute)
                        if (item.failed) QuietButton("Retry", { queue.retry(item) })
                    }
                }
                item { Spacer(Modifier.height(24.dp)) }
            }
            groups.forEach { (date, rows) ->
                item {
                    LifeLabel(when (date) {
                        today -> "Today"
                        today.minusDays(1) -> "Yesterday"
                        else -> if (date.year == today.year) day.format(date) else dated.format(date)
                    })
                }
                items(rows, key = { it.id }) { note ->
                    NoteRow(note, clock.format(note.time.atZone(zone))) { selected = note }
                }
                item { Spacer(Modifier.height(12.dp)) }
            }
            item {
                when (status) {
                    Load.Loading -> if (notes.isEmpty() && pending.isEmpty()) Meta("Loading notes…")
                    Load.Failed -> Row(verticalAlignment = Alignment.CenterVertically) {
                        Box(Modifier.weight(1f)) { Meta("Couldn't load notes.") }
                        QuietButton("Retry", { refresh++ })
                    }
                    Load.Ready -> when {
                        notes.isEmpty() && search.isNotBlank() -> Meta("No notes match “${search.trim()}”.")
                        notes.isEmpty() && pending.isEmpty() -> Meta("Nothing written yet. Type above, or hold below to talk.")
                        next != null -> QuietButton("Older notes", { before = next })
                    }
                }
            }
        }
        RecordSlab(queue, visible && selected == null)
    }
    selected?.let { note ->
        Reader(note, queue.api, { selected = null }) {
            selected = null
            notes = notes.filterNot { it.id == note.id }
            refresh++
        }
    }
}

@Composable
private fun Meta(text: String) {
    Text(text, Modifier.lifeInset(), style = LifeMetaStyle, color = FrostMute)
}

@Composable
private fun NoteRow(note: Note, time: String, open: () -> Unit) {
    Column(Modifier.fillMaxWidth().clickable(role = Role.Button, onClick = open).lifeInset().padding(bottom = 12.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(note.title, Modifier.weight(1f), style = LifeRowStyle, fontWeight = FontWeight.Medium,
                color = PrintInk, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(time, style = LifeTimeStyle, color = FrostMute)
        }
        val first = note.text.lineSequence().first()
        if (first.isNotBlank() && first != note.title) {
            Text(first, Modifier.padding(top = 4.dp), style = LifeMetaStyle, color = FrostMute,
                maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
    }
}

@Composable
private fun Reader(note: Note, api: NotesApi, close: () -> Unit, deleted: () -> Unit) {
    var removing by remember { mutableStateOf(false) }
    var sending by remember { mutableStateOf(false) }
    var failed by remember { mutableStateOf(false) }
    LaunchedEffect(removing) {
        if (!removing) return@LaunchedEffect
        delay(3000)
        sending = true
        if (api.delete(note.id)) deleted() else {
            removing = false
            sending = false
            failed = true
        }
    }
    Dialog({ if (!sending) close() }, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        Column(Modifier.fillMaxSize().background(DocketPaper).safeDrawingPadding().padding(16.dp, 24.dp, 16.dp, 16.dp)) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                QuietButton("Back", close, enabled = !sending)
                QuietButton(if (sending) "Deleting…" else if (removing) "Deleting… · Undo" else "Delete",
                    { failed = false; removing = !removing }, enabled = !sending)
            }
            if (failed) Meta("Couldn’t delete note")
            Meta(stamp.format(note.time.atZone(ZoneId.systemDefault())))
            Text(note.text, Modifier.lifeInset().padding(top = 24.dp).verticalScroll(rememberScrollState()),
                style = DocketReadStyle, color = PrintInk)
        }
    }
}

@Composable
private fun RecordSlab(queue: NotesOutbox, visible: Boolean) {
    val context = LocalContext.current
    val mic = remember(queue) { NotesRecorder(context, queue) }
    val permission = Manifest.permission.RECORD_AUDIO
    val prefs = remember { context.getSharedPreferences("notebook", 0) }
    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {
        prefs.edit { putBoolean("denied", !it) }
        mic.message = if (it) "Hold again to record" else "Allow microphone in App info to record"
    }
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    val enabled = visible && LocalWindowInfo.current.isWindowFocused &&
        lifecycle.currentStateAsState().value == Lifecycle.State.RESUMED
    DisposableEffect(mic, enabled) { onDispose { mic.stop() } }
    if (mic.message.isNotEmpty()) {
        Meta(mic.message)
        Spacer(Modifier.height(8.dp))
    }
    val active = mic.active
    Box(Modifier.fillMaxWidth().height(64.dp).frostPlate()
        .then(if (active) Modifier.border(1.5.dp, PassRun, RoundedCornerShape(FrostCorner)) else Modifier)
        .semantics(mergeDescendants = true) {
            role = Role.Button
            if (!enabled) disabled()
        }
        .pointerInput(enabled, mic) {
            if (!enabled) return@pointerInput
            awaitEachGesture {
                val down = awaitFirstDown()
                val held = awaitLongPressOrCancellation(down.id) ?: return@awaitEachGesture
                if (held.id != down.id || lifecycle.currentState != Lifecycle.State.RESUMED) return@awaitEachGesture
                if (context.checkSelfPermission(permission) != PackageManager.PERMISSION_GRANTED) {
                    if (!prefs.getBoolean("denied", false)) {
                        launcher.launch(permission)
                    } else mic.message = "Allow microphone in App info to record"
                    return@awaitEachGesture
                }
                try {
                    if (prefs.getBoolean("denied", false)) prefs.edit { remove("denied") }
                    mic.start()
                    while (mic.active) {
                        val change = awaitPointerEvent().changes.firstOrNull { it.id == down.id } ?: break
                        if (!change.pressed || change.isConsumed) break
                        change.consume()
                    }
                } finally { mic.stop() }
            }
        }, contentAlignment = Alignment.Center) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            RecordDot(active)
            if (active) RecordingLabel() else Text("Hold to record", style = LifeRowStyle, color = PrintInk)
        }
    }
}

@Composable
private fun RecordDot(active: Boolean) {
    val dot = Modifier.size(10.dp)
    if (!active) {
        Spacer(dot.border(1.dp, FrostMute, CircleShape))
        return
    }
    val pulse = if (ValueAnimator.areAnimatorsEnabled()) {
        rememberInfiniteTransition(label = "Recording").animateFloat(
            1f, .4f, infiniteRepeatable(tween(500), RepeatMode.Reverse), label = "Pulse")
    } else null
    Spacer(dot.graphicsLayer { alpha = pulse?.value ?: 1f }.background(PassRun, CircleShape))
}

@Composable
private fun RecordingLabel() {
    val seconds by produceState(0L) {
        val start = SystemClock.elapsedRealtime()
        while (isActive) {
            val elapsed = SystemClock.elapsedRealtime() - start
            value = elapsed / 1000
            delay(1000 - elapsed % 1000)
        }
    }
    Text(buildAnnotatedString {
        append("Recording ")
        withStyle(LifeTimeStyle.toSpanStyle()) { append("${seconds / 60}:${(seconds % 60).toString().padStart(2, '0')}") }
        append(" · release to save")
    }, style = LifeRowStyle, color = PrintInk)
}
