package com.folio.launcher.next.pages

import android.Manifest
import android.app.Activity
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import androidx.compose.runtime.snapshots.Snapshot
import androidx.compose.runtime.snapshotFlow
import androidx.core.content.edit
import androidx.core.net.toUri
import com.folio.launcher.FolioApp
import com.folio.launcher.notebook.Note
import com.folio.launcher.notebook.NotesOutbox
import com.folio.launcher.notebook.NotesRecorder
import com.folio.launcher.notebook.preview
import com.folio.launcher.notebook.voiceSource
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.MainScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.channelFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.onEach
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable

@Serializable
internal data class NoteRowSlice(
    val id: String, val group: String, val time: String, val title: String, val preview: String, val tidying: Boolean,
)

@Serializable
internal data class PendingRow(val id: String, val label: String, val failed: Boolean)

@Serializable
internal data class NoteOpen(
    val id: String, val stamp: String, val text: String, val clean: String, val tidy: String,
    /** "", "counting" (Undo still works) or "sending". */
    val deleting: String,
    val failed: Boolean,
)

@Serializable
internal data class MicRow(
    val message: String = "",
    val active: Boolean = false,
    val handsFree: Boolean = false,
    /** Wall-clock ms the recording started, 0 when none. */
    val since: Long = 0,
    val writing: Boolean = false,
    val discarded: Boolean = false,
    val retry: Boolean = false,
    val hex: Boolean = false,
    val tries: Int = 0,
)

@Serializable
internal data class SavedRow(val token: String, val ok: Boolean)

@Serializable
internal data class NotesSlice(
    val why: String = "",
    /** "loading", "failed" or "ready". */
    val state: String = "ready",
    val search: String = "",
    val rows: List<NoteRowSlice> = emptyList(),
    /** There are older notes: command `note_older`. */
    val more: Boolean = false,
    /** Which stretch of [rows] this is, 0 the newest: command `note_newer` goes back one. */
    val page: Int = 0,
    val pending: List<PendingRow> = emptyList(),
    val saving: Boolean = false,
    val saved: SavedRow? = null,
    val open: NoteOpen? = null,
    val mic: MicRow = MicRow(),
)

/**
 * Notebook's state, one for the process, as the Compose page keeps it while composed. Changed on the main thread only.
 * Nothing of a note is ever logged.
 */
internal object Notebook {
    const val MIC_REQUEST = 2
    private const val ROWS = 120
    private const val TEXT = 20_000
    private val scope = MainScope()

    private data class Held(
        val state: String = "loading",
        val search: String = "",
        val before: String? = null,
        val next: String? = null,
        val notes: List<Note> = emptyList(),
        /** The stretch of [notes] on screen, and whether it moves on once the older ones asked for arrive. */
        val page: Int = 0,
        val turn: Boolean = false,
        val saving: Boolean = false,
        val saved: SavedRow? = null,
        val open: Note? = null,
        val deleting: String = "",
        val deleteFailed: Boolean = false,
        val since: Long = 0,
        val refresh: Int = 0,
    )

    private val held = MutableStateFlow(Held())
    private var queue: NotesOutbox? = null
    private var recorder: NotesRecorder? = null
    private var removal: Job? = null

    /** The ids still waiting to send: their notes stand under Waiting, not in a page of rows. */
    @Volatile
    private var unsent: Set<String> = emptySet()

    private val clock = DateTimeFormatter.ofPattern("HH:mm")
    private val stamp get() = DateTimeFormatter.ofPattern("EEE d MMM · HH:mm")
    private val day get() = DateTimeFormatter.ofPattern("d MMM")
    private val dated get() = DateTimeFormatter.ofPattern("d MMM yyyy")

    /** Main thread. Null without a hub address. */
    private suspend fun queue(app: FolioApp): NotesOutbox? {
        val address = app.hub.saved().address
        if (address.isEmpty()) {
            queue = null
            recorder = null
            return null
        }
        queue?.takeIf { it.api.address == address }?.let { return it }
        held.value = Held()
        return NotesOutbox(app, address).also {
            queue = it
            recorder = it.recorder()
        }
    }

    fun slices(app: FolioApp): Flow<NotesSlice> {
        if (trial) return flow { emit(NotesSlice(why = TRIAL_WHY)) }
        return channelFlow {
            val box = withContext(Dispatchers.Main) { queue(app) }
            val mic = recorder
            if (box == null || mic == null) {
                send(NotesSlice(why = "Notebook needs your hub. Settings › Hub."))
                return@channelFlow
            }
            // The recorder keeps Compose state, and with no Compose screen nothing else tells its readers.
            val writes = Snapshot.registerGlobalWriteObserver {
                scope.launch { Snapshot.sendApplyNotifications() }
            }
            try {
                launch(Dispatchers.Main) { load(box) }
                val micState = snapshotFlow {
                    MicRow(
                        message = mic.message, active = mic.active, handsFree = mic.handsFree,
                        writing = mic.writing, discarded = mic.discarded, retry = mic.retry, tries = mic.tries,
                    )
                    // A recording also ends by itself (its time limit, an error): the screen is let go with it.
                }.onEach { Awake.want("mic", it.active && it.handsFree) }
                val pending = NotesOutbox.changes.map { withContext(Dispatchers.IO) { box.pending() } }
                combine(held, micState, pending) { now, voice, waiting ->
                    val zone = ZoneId.systemDefault()
                    val today = LocalDate.now(zone)
                    val sent = waiting.mapTo(HashSet()) { it.id }
                    unsent = sent
                    val listed = now.notes.filterNot { it.id in sent }
                    val page = now.page.coerceAtMost((listed.size - 1).coerceAtLeast(0) / ROWS)
                    NotesSlice(
                        state = now.state,
                        search = now.search,
                        page = page,
                        rows = listed.drop(page * ROWS).take(ROWS).map { note ->
                            val at = note.time.atZone(zone)
                            val date = at.toLocalDate()
                            val first = preview(note.clean ?: note.text)
                            NoteRowSlice(
                                note.id,
                                when (date) {
                                    today -> "Today"
                                    today.minusDays(1) -> "Yesterday"
                                    else -> (if (date.year == today.year) day else dated).format(date)
                                },
                                clock.format(at), note.title,
                                if (first != note.title) first.cut(200) else "",
                                note.cleanState == "pending",
                            )
                        },
                        more = listed.size > (page + 1) * ROWS || now.next != null,
                        // What needs a press is never left out.
                        pending = waiting.filterIndexed { i, it -> i < ROWS || it.failed }.map {
                            val kind = if (it.file.extension != "txt") "Voice note" else "Written note"
                            val state = if (it.failed) "couldn't send" else "sending"
                            PendingRow(it.id, "$kind · ${clock.format(it.time.atZone(zone))} · $state", it.failed)
                        },
                        saving = now.saving,
                        saved = now.saved,
                        open = now.open?.let { note ->
                            NoteOpen(
                                // Whole: the reader draws it in pieces.
                                note.id, stamp.format(note.time.atZone(zone)), note.text,
                                note.clean?.takeIf { it != note.text }.orEmpty(),
                                when (note.cleanState) {
                                    "pending" -> "pending"
                                    "failed" -> "failed"
                                    else -> ""
                                },
                                now.deleting, now.deleteFailed,
                            )
                        },
                        mic = voice.copy(
                            since = if (voice.active) now.since else 0,
                            hex = voiceSource(app).hex != null,
                        ),
                    )
                }.distinctUntilChanged().collect { send(it) }
            } finally {
                writes.dispose()
                Awake.want("mic", false)
            }
        }
    }

    /** Reads the list, only while Notebook is the page on screen. */
    private suspend fun load(box: NotesOutbox) {
        data class Query(val search: String, val before: String?, val refresh: Int)
        var revision: Any? = null
        var wasActive = false
        combine(
            Shown.active("notebook"),
            NotesOutbox.changes,
            held.map { Query(it.search, it.before, it.refresh) }.distinctUntilChanged(),
        ) { active, changed, query -> Triple(active, changed, query) }.distinctUntilChanged()
            .collectLatest { (active, changed, query) ->
                // A change to the notes or a return to the page starts again from the newest.
                val again = changed != revision || (active && !wasActive)
                revision = changed
                wasActive = active
                if (again) held.update { it.copy(page = 0, turn = false) }
                if (again && query.before != null) {
                    held.update { it.copy(before = null) }
                    return@collectLatest
                }
                if (!active) return@collectLatest
                held.update { it.copy(state = "loading") }
                delay(300)
                val page = box.api.list(query.search.trim(), query.before)
                held.update { now ->
                    if (page == null) {
                        now.copy(state = "failed", turn = false)
                    } else {
                        val notes = ((if (query.before == null) emptyList() else now.notes) + page.items)
                            .distinctBy { it.id }
                        val full = now.turn && listed(notes) > (now.page + 1) * ROWS
                        now.copy(
                            state = "ready",
                            notes = notes,
                            next = page.before,
                            page = if (full) now.page + 1 else now.page,
                            turn = false,
                        )
                    }
                }
            }
    }

    /** Every press with a token gets an answer, or the page would wait for it and Save would do nothing. */
    fun write(token: String, text: String) {
        val box = queue
        val now = held.value
        if (token.isEmpty() || now.saved?.takeIf { it.ok }?.token == token) return
        if (box == null || now.saving || text.isBlank() || text.length > TEXT) {
            held.update { it.copy(saved = SavedRow(token, false)) }
            return
        }
        held.update { it.copy(saving = true, saved = null) }
        scope.launch {
            val ok = box.write(text)
            held.update { it.copy(saving = false, saved = SavedRow(token, ok)) }
        }
    }

    fun search(text: String) = held.update {
        if (it.search == text) it
        else it.copy(search = text.cut(200), before = null, next = null, notes = emptyList(), page = 0, turn = false)
    }

    fun older() = held.update {
        if (listed(it.notes) > (it.page + 1) * ROWS) it.copy(page = it.page + 1)
        else if (it.next == null || it.state == "loading") it
        else it.copy(before = it.next, turn = true)
    }

    private fun listed(notes: List<Note>) = notes.count { it.id !in unsent }

    fun newer() = held.update { it.copy(page = (it.page - 1).coerceAtLeast(0), turn = false) }

    /** A link of the note being read, pressed. Only an address that is in that note is opened. */
    fun link(context: Context, url: String) {
        val note = held.value.open ?: return
        if (!url.startsWith("https://") && !url.startsWith("http://")) return
        if (url !in note.text && note.clean?.contains(url) != true) return
        runCatching { context.startActivity(Intent(Intent.ACTION_VIEW, url.toUri())) }
    }

    /** At most [n] units, never half a character. */
    private fun String.cut(n: Int) =
        if (length <= n) this else substring(0, if (this[n - 1].isHighSurrogate()) n - 1 else n)

    fun reload() = held.update { it.copy(refresh = it.refresh + 1) }

    fun retry(id: String) {
        val box = queue ?: return
        scope.launch {
            withContext(Dispatchers.IO) { box.pending() }.firstOrNull { it.id == id && it.failed }?.let(box::retry)
        }
    }

    fun open(id: String) {
        if (held.value.deleting == "sending") return
        removal?.cancel()
        held.update { now ->
            now.copy(open = now.notes.firstOrNull { it.id == id }, deleting = "", deleteFailed = false)
        }
    }

    /** Also drops a delete that is still counting down. */
    fun close() {
        if (held.value.deleting == "sending") return
        removal?.cancel()
        held.update { it.copy(open = null, deleting = "", deleteFailed = false) }
    }

    fun delete(id: String) {
        val box = queue ?: return
        val now = held.value
        if (now.open?.id != id || now.deleting.isNotEmpty()) return
        held.update { it.copy(deleting = "counting", deleteFailed = false) }
        removal = scope.launch {
            delay(3000)
            held.update { it.copy(deleting = "sending") }
            val gone = box.api.delete(id)
            held.update {
                if (gone) {
                    it.copy(
                        open = null, deleting = "", notes = it.notes.filterNot { n -> n.id == id },
                        refresh = it.refresh + 1,
                    )
                } else {
                    it.copy(deleting = "", deleteFailed = true)
                }
            }
        }
    }

    fun undoDelete() {
        if (held.value.deleting != "counting") return
        removal?.cancel()
        held.update { it.copy(deleting = "") }
    }

    /** A press on the record slab. [ready] is: Notebook on screen, this app in front with the focus. */
    fun record(activity: Activity, tap: Boolean, ready: Boolean) {
        val mic = recorder ?: return
        if (!ready || held.value.open != null) return
        val prefs = activity.getSharedPreferences("notebook", 0)
        if (activity.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            if (!prefs.getBoolean("denied", false)) {
                activity.requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), MIC_REQUEST)
            } else {
                mic.message = "Allow microphone in App info to record"
                Snapshot.sendApplyNotifications()
            }
            return
        }
        prefs.edit { remove("denied") }
        if (mic.active) return
        mic.start(voiceSource(activity).hex, tap)
        if (mic.active) held.update { it.copy(since = System.currentTimeMillis()) }
        Snapshot.sendApplyNotifications()
    }

    fun answered(activity: Activity, granted: Boolean) {
        activity.getSharedPreferences("notebook", 0).edit { putBoolean("denied", !granted) }
        recorder?.message = if (granted) "Tap or hold to record" else "Allow microphone in App info to record"
        Snapshot.sendApplyNotifications()
    }

    /** Ends a recording and keeps it. */
    fun stop() {
        recorder?.stop()
        Snapshot.sendApplyNotifications()
    }

    fun discard() {
        recorder?.discard()
        Snapshot.sendApplyNotifications()
    }

    fun undoDiscard() {
        recorder?.undo()
        Snapshot.sendApplyNotifications()
    }

    fun saveAgain() {
        recorder?.takeIf { it.retry }?.save()
        Snapshot.sendApplyNotifications()
    }
}
