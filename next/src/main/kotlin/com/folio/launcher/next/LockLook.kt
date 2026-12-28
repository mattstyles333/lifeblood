package com.folio.launcher.next

import android.annotation.SuppressLint
import android.app.WallpaperManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.os.Build
import android.util.Log
import androidx.core.content.edit
import com.folio.launcher.BuildConfig
import com.folio.launcher.FolioApp
import com.folio.launcher.handover.Handover
import java.io.File
import java.time.LocalDate
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.MainScope
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext

/*
 * The worn look on the lock screen: a still picture with no clock or words, which the phone draws its own over. It is
 * set with FLAG_LOCK only, so the home wallpaper is never touched, and the app's own photo is drawn inside the app and
 * is no wallpaper at all. `blood/app/tools/look_stills.sh --lock` makes the pictures.
 *
 * It is set while Home is in front or as the screen goes off, so it never lights the screen. A lock picture the owner
 * sets afterwards wins: the wallpaper's id is no longer ours, and this turns itself off. Android gives no way to ask
 * whether Samsung's Dynamic Lock screen is on; it is noticed only if it changes that id.
 */

/** The most pictures set in one day. */
private const val DAILY = 4
private const val TAG = "LockLook"

private const val CHANGED =
    "Turned off: the lock screen picture was changed outside ${BuildConfig.APP_NAME}, so yours stays."
private const val LOST =
    "Android won't let ${BuildConfig.APP_NAME} read your current lock photo, so turning this off can't bring it back."
private const val REFUSED = "This phone won't let ${BuildConfig.APP_NAME} set the lock screen picture."
private const val TOMORROW = "The lock screen picture was set $DAILY times today already; it changes again tomorrow."

/** What the lock screen had before the first picture of ours. */
private const val NONE = "none" // no picture of its own: it showed the home one
private const val SAVED = "saved"
private const val UNREADABLE = "lost"

internal class LockLook private constructor(private val app: FolioApp) {
    private val prefs = app.getSharedPreferences("lock_look", Context.MODE_PRIVATE)
    private val extras = ExtrasStore(app)
    private val paper = WallpaperManager.getInstance(app)
    private val prior = File(app.filesDir, "lock_prior")
    private val scope: CoroutineScope = MainScope()
    private val one = Mutex()
    private var listening = false

    /** Brings the lock screen in step with [worn] and the switch. Main thread, and only at a moment that may set it. */
    fun look(worn: Worn, pet: Pet) {
        if ("lock" !in Extras.READY || !Handover.mayWork()) return
        listen()
        scope.launch {
            one.withLock {
                val on = extras.state.value.lockScreen
                val name = when {
                    worn.auto && worn.theme == Theme.CAST -> "cast-night"
                    worn.theme == Theme.VOYAGE && extras.state.value.voyageView == "seat" -> "voyage-seat"
                    else -> worn.theme.wire
                }
                val why = withContext(Dispatchers.IO) {
                    runCatching { if (on) show(name, pet) else putBack() }.getOrElse {
                        Log.w(TAG, "failed: ${it.javaClass.simpleName}")
                        REFUSED
                    }
                }
                if (on && why == CHANGED) extras.set("lockScreen", "false")
                ExtrasStore.lockWhy.value = why
            }
        }
    }

    /** The sun may set while another app is used: the next time the screen goes off, the picture follows. */
    private fun listen() {
        if (listening) return
        listening = true
        val receiver = object : BroadcastReceiver() {
            override fun onReceive(context: Context, intent: Intent) {
                if (extras.state.value.lockScreen) look(ThemeStore(app) { daylight(app) }.worn.value, PetStore(app).pet.value)
            }
        }
        app.registerReceiver(receiver, IntentFilter(Intent.ACTION_SCREEN_OFF))
    }

    /** Whether the picture on the lock screen is one of ours that has since been replaced. */
    private fun replaced(): Boolean {
        val ours = prefs.getInt(OURS, 0)
        return ours != 0 && paper.getWallpaperId(WallpaperManager.FLAG_LOCK) != ours
    }

    /** Sets the look [name] with [pet] in it. Answers why not, or what the owner should know; "" when there is nothing to say. */
    private fun show(name: String, pet: Pet): String {
        if (!paper.isWallpaperSupported || !paper.isSetWallpaperAllowed) return REFUSED
        if (replaced()) {
            forget()
            prefs.edit { putBoolean(TAKEN, true) }
            return CHANGED
        }
        if (prefs.getInt(OURS, 0) == 0) prefs.edit { putString(PRIOR, save()).remove(TAKEN) }
        val note = if (prefs.getString(PRIOR, null) == UNREADABLE) LOST else ""
        // The build is in it: an update may have redrawn the picture behind the same name.
        val shown = "$name ${pet.wire} ${BuildConfig.VERSION_CODE}"
        if (prefs.getString(SHOWN, null) == shown) return note
        val today = LocalDate.now().toEpochDay()
        val sets = if (prefs.getLong(DAY, 0) == today) prefs.getInt(SETS, 0) else 0
        if (sets >= DAILY) return if (prefs.getInt(OURS, 0) == 0) TOMORROW else note
        val picture = picture(name, pet)
        val id = paper.setBitmap(picture, null, false, WallpaperManager.FLAG_LOCK)
        picture.recycle()
        if (id <= 0) return REFUSED
        prefs.edit { putInt(OURS, id).putString(SHOWN, shown).putLong(DAY, today).putInt(SETS, sets + 1) }
        return note
    }

    /** The look's picture, and over it the layer of the owner's pet; with no pet, none. */
    private fun picture(name: String, pet: Pet): Bitmap {
        val options = BitmapFactory.Options().apply { inMutable = true }
        // A picture that came out the same as its plain look's is in the APK once (look_stills.sh drops the copy).
        val stored = app.assets.list("lock").orEmpty().toSet()
        fun read(file: String): Bitmap? {
            val at = if ("$file.webp" in stored) file else file.replace("voyage-seat", "voyage").replace("cast-night", "cast")
            return app.assets.open("lock/$at.webp").use { BitmapFactory.decodeStream(it, null, options) }
        }
        // The layer first: decoding it takes the most memory, so nothing else is held meanwhile.
        val layer = if (pet == Pet.OFF) null else checkNotNull(read("$name-${pet.wire}"))
        try {
            val picture = checkNotNull(read(name))
            if (layer != null) Canvas(picture).drawBitmap(layer, 0f, 0f, null)
            return picture
        } finally {
            layer?.recycle()
        }
    }

    /**
     * Off: what was there before comes back, unless the owner has set something since. Also answers, before it is ever
     * turned on, whether there is a picture that could not be brought back.
     */
    private fun putBack(): String {
        if (prefs.getInt(OURS, 0) != 0) {
            if (!replaced()) {
                if (prefs.getString(PRIOR, null) == SAVED && prior.length() > 0) {
                    prior.inputStream().use { paper.setStream(it, null, true, WallpaperManager.FLAG_LOCK) }
                } else {
                    paper.clear(WallpaperManager.FLAG_LOCK)
                }
            }
            forget()
        }
        val own = paper.getWallpaperId(WallpaperManager.FLAG_LOCK) >= 0
        val lost = if (own && !readable()) LOST else ""
        // Turned off from outside: the reason stays until it is turned on again, with the new photo's warning.
        return if (prefs.getBoolean(TAKEN, false)) "$CHANGED $lost".trim() else lost
    }

    private fun forget() {
        prior.delete()
        prefs.edit { remove(OURS).remove(SHOWN).remove(PRIOR) }
    }

    /**
     * The lock screen's own picture, kept for [putBack]. Android 13 and later hand it only to apps with access to all
     * files, which this one has no wish for, and may give the system's default in its place without an error: from 13
     * it is never read, the owner is told before and nothing is kept.
     */
    private fun save(): String {
        if (paper.getWallpaperId(WallpaperManager.FLAG_LOCK) < 0) return NONE
        return if (copy(prior)) SAVED else UNREADABLE
    }

    /** Worked out once for each picture: it takes a copy of the whole photo. */
    private fun readable(): Boolean {
        val id = paper.getWallpaperId(WallpaperManager.FLAG_LOCK)
        if (prefs.getInt(LOOKED, -1) == id) return prefs.getBoolean(COULD, false)
        val probe = File(app.cacheDir, "lock_probe")
        val could = copy(probe).also { probe.delete() }
        prefs.edit { putInt(LOOKED, id).putBoolean(COULD, could) }
        return could
    }

    @SuppressLint("MissingPermission") // refused is an answer here, and nothing is asked for
    private fun copy(to: File): Boolean = Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU && runCatching {
        paper.getWallpaperFile(WallpaperManager.FLAG_LOCK)?.use { file ->
            java.io.FileInputStream(file.fileDescriptor).use { from -> to.outputStream().use(from::copyTo) }
        }
        to.length() > 0
    }.getOrDefault(false).also { if (!it) to.delete() }

    companion object {
        private const val OURS = "ours"
        private const val SHOWN = "shown"
        private const val PRIOR = "prior"
        private const val TAKEN = "taken"
        private const val DAY = "day"
        private const val SETS = "sets"
        private const val LOOKED = "looked"
        private const val COULD = "could"

        private var one: LockLook? = null

        /** One for the process. Main thread. */
        fun of(app: FolioApp): LockLook = one ?: LockLook(app).also { one = it }
    }
}
