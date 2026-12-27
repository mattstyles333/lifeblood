package com.folio.launcher.face

import android.annotation.SuppressLint
import android.app.ActivityManager
import android.content.Context
import android.content.pm.PackageManager
import android.os.Process
import android.os.SystemClock
import com.folio.launcher.next.pipelineCache
import com.folio.launcher.safemode.ExitObserved

/** How long the Blood host waits for a first frame, and for a sign of life after Home, before [FaceLedger.silentFailure]. */
internal const val DRAW_DEADLINE_MS = 5_000L
internal const val HOME_DEADLINE_MS = 3_000L

/** Vulkan 1.1, as `PackageManager` encodes it. */
private const val VULKAN_1_1 = 0x401000

/** More than safe mode reads: background starts add records before a late one is looked for. */
private const val MAX_EXITS = 16

/**
 * The home's choice and its death count, in their own `folio_face` SharedPreferences, written with
 * `commit()`. [begin] runs at process start, before anything native. Blood is only ever chosen or
 * opened when the write succeeded, so storage that refuses writes gives classic, never a loop.
 *
 * The Blood host passes itself as `host`: an older activity stopping late can't clear a newer one's
 * marker. It checks `FolioApp.safeMode` first, then [opening], and only then loads native code. It
 * calls `FolioApp.armStart` on create and never `StartLedger.markHealthy`.
 */
internal class FaceLedger(context: Context) {
    private val app = context.applicationContext ?: context
    private val prefs = app.getSharedPreferences("folio_face", Context.MODE_PRIVATE)

    /** This process's face. Classic until [begin] says otherwise. */
    @Volatile
    var face: Face = Face.CLASSIC
        private set

    /** Whether the open Blood home has drawn anything. */
    @Volatile
    var drawn = false
        private set

    private var holder: Any? = null
    private var openedElapsed = 0L

    /** Judge the previous processes and decide this one's face. Never throws: any failure is classic. */
    @Synchronized
    fun begin(versionCode: Int, crashMarked: Boolean): Judgement = try {
        val exits = exits()
        // Not [read]: values that can't be read are Classic, not a first install's Blood.
        val saved = stored()
        val judged = judgeStart(saved, versionCode, System.currentTimeMillis(), exits.orEmpty(), crashMarked)
            // Exits that couldn't be read aren't passed on as none: safe mode then asks for itself.
            .copy(seen = exits)
        // A pipeline cache can be why Blood died, but only a death that counts: an update, a reboot or a stop by the
        // owner leaves the marker too, and dropping the cache then costs a slow opening for nothing. A death Android has no
        // record of shows only as openings that don't last, so the second of those in a row drops it too.
        val unrecorded = judged.state.unsettled > saved.unsettled && judged.state.unsettled >= 2
        if (judged.state.deaths.any { it !in saved.deaths } || (judged.state.fallback && !saved.fallback) || unrecorded) {
            dropPipelines()
        }
        if (write(judged.state)) {
            face = chooseFace(judged.state, vulkan())
            judged
        } else {
            // Nothing was recorded, so nothing is claimed: safe mode counts as if this never ran.
            Judgement(FaceState())
        }
    } catch (_: Exception) {
        Judgement(FaceState())
    }

    /**
     * Set the marker: on every start of the Blood home, the first before `loadLibrary`. False: don't
     * load or show Blood, draw classic for the whole process. False on a later start, with Blood
     * already drawn: [restart] the process. It resets [drawn].
     */
    @Synchronized
    fun opening(host: Any): Boolean = try {
        val open = Opened(Process.myPid(), System.currentTimeMillis())
        // The marker covers any teardown still running, so `gone` goes: one crash must not count twice.
        (face == Face.BLOOD && write(read().copy(open = open, gone = null))).also {
            if (it) {
                holder = host
                drawn = false
                openedElapsed = SystemClock.elapsedRealtime()
            }
        }
    } catch (_: Exception) {
        false
    }

    /** A frame was really presented. Every [opening] forgets it, so report one after each start. */
    @Synchronized
    fun drew(host: Any) {
        if (holder === host) drawn = true
    }

    /**
     * Blood has been visible for [LASTED_MS]: call it from a main-thread timer of that length, started
     * after each [opening] and cancelled on stop. Earlier calls do nothing. Without it, every death
     * of an opening counts towards four in a row.
     */
    @Synchronized
    fun lasted(host: Any) {
        if (holder !== host || SystemClock.elapsedRealtime() - openedElapsed < LASTED_MS) return
        runCatching { write(read().lasted()) }
    }

    /**
     * The Blood home left the screen alive: from `onStop` and from `onDestroy`. If a second instance
     * closes while the first is still visible, call [opening] again for the first.
     */
    @Synchronized
    fun stopped(host: Any) {
        if (holder !== host) return
        holder = null
        runCatching { write(read().left(System.currentTimeMillis())) }
    }

    /** The process is about to end on purpose: the open home is no failed opening. */
    @Synchronized
    fun leaving() {
        holder = null
        runCatching { write(read().copy(open = null)) }
    }

    /**
     * Nothing drawn after [DRAW_DEADLINE_MS], or Home pressed and no sign of life within
     * [HOME_DEADLINE_MS]: classic, in a new process. Any `Throwable` from loading or building the
     * view comes here too. It does not look at [drawn]: the caller must. Run that timer off the main
     * thread, start it before `loadLibrary`, cancel it on pause and stop. The process ends even when
     * the write fails: the next start gives Blood only if it can write again.
     */
    @Synchronized
    fun silentFailure(host: Any) {
        if (holder !== host) return
        holder = null
        // The marker goes, so the next start won't drop the cache for it, and an update tries Blood again.
        dropPipelines()
        runCatching { write(read().silentFailure(System.currentTimeMillis())) }
        restart()
    }

    /** Why the Blood home can't be chosen here, or null. */
    fun noBlood(): String? = if (vulkan()) null else "This phone can't run it: it needs Vulkan 1.1"

    /** The owner picks a home; the process restarts into it. False, and no restart, if it couldn't be saved. */
    @Synchronized
    fun choose(choice: Face): Boolean {
        dropPipelines()
        val before = read()
        val saved = runCatching { write(before.chosen(choice)) }.getOrDefault(false)
        // A failed commit() still changes what is held in memory, which a later write would put on disk.
        if (saved) restart() else runCatching { write(before) }
        return saved
    }

    /**
     * The "Classic home" shortcut: the owner's way back when the Blood home shows nothing. This process is Classic from
     * here; with Blood already [loaded] in it, it ends too. Ends it even when the write fails, as [silentFailure] does.
     */
    @Synchronized
    fun chooseClassic(loaded: Boolean) {
        runCatching { write(read().chosen(Face.CLASSIC)) }
        face = Face.CLASSIC
        holder = null
        if (loaded) restart()
    }

    /** What to tell the owner about a fallback, once; null when there is nothing to say. */
    @Synchronized
    fun takeNote(): String? = try {
        val state = read()
        if (face == Face.CLASSIC && state.note && write(state.copy(note = false))) {
            "The new home failed. Classic home until an update, or switch in Settings."
        } else {
            null
        }
    } catch (_: Exception) {
        null
    }

    /**
     * A new process, by our own kill. Android records it as signalled; safe mode never counts that,
     * and the face only when it repeats with the marker set, which [silentFailure] and [choose] clear.
     */
    fun restart() = Process.killProcess(Process.myPid())

    /** A cache that passes its checksum can still crash the driver. */
    private fun dropPipelines() {
        runCatching { pipelineCache(app).delete() }
    }

    private fun vulkan(): Boolean = runCatching {
        app.packageManager.hasSystemFeature(PackageManager.FEATURE_VULKAN_HARDWARE_VERSION, VULKAN_1_1)
    }.getOrDefault(false)

    private fun exits(): List<ExitObserved>? = try {
        app.getSystemService(ActivityManager::class.java)
            ?.getHistoricalProcessExitReasons(app.packageName, 0, MAX_EXITS)
            ?.map { ExitObserved(timestampMs = it.timestamp, reason = it.reason, pid = it.pid) }
    } catch (_: Exception) {
        null
    }

    /** Values that can't be read count as a first install's after [begin], and the next write replaces them. */
    private fun read(): FaceState = try {
        stored()
    } catch (_: Exception) {
        FaceState()
    }

    private fun stored(): FaceState = FaceState(
        versionCode = prefs.getInt(KEY_VERSION, 0),
        choice = Face.entries.firstOrNull { it.name == prefs.getString(KEY_CHOICE, null) },
        fallback = prefs.getBoolean(KEY_FALLBACK, false),
        note = prefs.getBoolean(KEY_NOTE, false),
        open = opened(prefs.getString(KEY_OPEN, null).orEmpty()).firstOrNull(),
        pending = opened(prefs.getString(KEY_PENDING, null).orEmpty()),
        gone = opened(prefs.getString(KEY_GONE, null).orEmpty()).firstOrNull(),
        unsettled = prefs.getInt(KEY_UNSETTLED, 0),
        deaths = prefs.getString(KEY_DEATHS, null).orEmpty().split(',').mapNotNull { entry ->
            val parts = entry.split(':')
            Death(parts[0].toLongOrNull() ?: return@mapNotNull null, parts.getOrNull(1) == "true")
        },
    )

    private fun opened(text: String): List<Opened> = text.split(',').mapNotNull { entry ->
        val parts = entry.split(':')
        Opened(
            pid = parts[0].toIntOrNull() ?: return@mapNotNull null,
            atMs = parts.getOrNull(1)?.toLongOrNull() ?: return@mapNotNull null,
            lasted = parts.getOrNull(2) == "true",
            leftMs = parts.getOrNull(3)?.toLongOrNull() ?: 0L,
        )
    }

    private fun text(opened: List<Opened>): String = opened.joinToString(",") {
        "${it.pid}:${it.atMs}:${it.lasted}:${it.leftMs}"
    }

    @SuppressLint("ApplySharedPref", "UseKtx")
    private fun write(state: FaceState): Boolean = prefs.edit()
        .putInt(KEY_VERSION, state.versionCode)
        // A choice never made stays unstored (null removes), so a later default still reaches this phone.
        .putString(KEY_CHOICE, state.choice?.name)
        // A commit that changes nothing succeeds without touching the disk; this one always writes.
        .putLong(KEY_STAMP, System.nanoTime())
        .putBoolean(KEY_FALLBACK, state.fallback)
        .putBoolean(KEY_NOTE, state.note)
        .putString(KEY_OPEN, text(listOfNotNull(state.open)))
        .putString(KEY_PENDING, text(state.pending))
        .putString(KEY_GONE, text(listOfNotNull(state.gone)))
        .putInt(KEY_UNSETTLED, state.unsettled)
        .putString(KEY_DEATHS, state.deaths.joinToString(",") { "${it.atMs}:${it.quick}" })
        .commit()

    private companion object {
        const val KEY_VERSION = "version_code"
        const val KEY_CHOICE = "choice"
        const val KEY_FALLBACK = "fallback"
        const val KEY_NOTE = "note"
        const val KEY_OPEN = "open"
        const val KEY_PENDING = "pending"
        const val KEY_GONE = "gone"
        const val KEY_UNSETTLED = "unsettled"
        const val KEY_STAMP = "written"
        const val KEY_DEATHS = "deaths"
    }
}
