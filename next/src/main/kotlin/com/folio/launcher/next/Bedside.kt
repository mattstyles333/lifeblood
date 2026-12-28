package com.folio.launcher.next

import android.Manifest
import android.app.Activity
import android.app.AlarmManager
import android.content.BroadcastReceiver
import android.content.ContentUris
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.SharedPreferences
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Typeface
import android.os.BatteryManager
import android.os.Bundle
import android.os.Handler
import android.os.HandlerThread
import android.os.PowerManager
import android.provider.CalendarContract
import android.service.dreams.DreamService
import android.text.TextPaint
import android.text.TextUtils
import android.text.format.DateFormat
import android.util.TypedValue
import android.view.View
import androidx.core.content.ContextCompat
import androidx.core.content.edit
import com.folio.launcher.BuildConfig
import com.folio.launcher.FolioApp
import com.folio.launcher.face.Face
import com.folio.launcher.handover.Handover
import com.folio.launcher.quiet.bedsideShowing
import java.io.File
import java.nio.ByteBuffer
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.util.Date

/** The gear beside Lifeblood in Android's screen saver settings: Home, at Settings' Extras. */
class BedsideSettings : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // Safe mode and Classic home have no such page to ask for, and an ask left waiting would open it days later.
        val app = application as FolioApp
        if (!app.safeMode && app.face?.face != Face.CLASSIC) BloodActivity.settingsAsked = "extras"
        // The app's own front door: Lifeblood's home is not the trial app's `HomeActivity`.
        packageManager.getLaunchIntentForPackage(packageName)?.let(::startActivity)
        finish()
    }
}

/**
 * Bedside mode, as Android's screen saver: one still picture and a few words, dim, on true black. It never makes a
 * sound or a buzz, a touch simply wakes, and Lifeblood stays quiet for as long as it shows.
 */
class BedsideDream : DreamService() {
    private var face: BedsideFace? = null

    override fun onAttachedToWindow() {
        super.onAttachedToWindow()
        isInteractive = false
        isFullscreen = true
        isScreenBright = false
        val app = application as FolioApp
        // In safe mode, or before the hand-over is done: the time and nothing else, from nothing else.
        val whole = !app.safeMode && Handover.mayWork()
        face = BedsideFace(this, whole).also {
            it.isSoundEffectsEnabled = false
            it.isHapticFeedbackEnabled = false
            setContentView(it)
        }
    }

    override fun onDreamingStarted() {
        super.onDreamingStarted()
        bedsideShowing = true
        face?.start()
    }

    override fun onDreamingStopped() {
        stop()
        super.onDreamingStopped()
    }

    override fun onDetachedFromWindow() {
        stop()
        face = null
        super.onDetachedFromWindow()
    }

    private fun stop() {
        bedsideShowing = false
        face?.stop()
    }
}

/** One line under the time: an event's title may be cut short, what follows it never. */
private class Line(val rest: String, val title: String = "", val drop: Int = 0)

private class Words(val time: String, val lines: List<Line>, val look: Theme)

/** Where things stand, as parts of the window: the pet's feet, height and x; the clock's box; the words' corners. */
private class Plan(
    val feet: Float,
    val tall: Float,
    val x: Float,
    val clock: FloatArray,
    val timeY: Float,
    val linesY: Float,
)

private fun plan(look: Theme, wide: Boolean): Plan = when (look) {
    Theme.STRAND ->
        if (wide) Plan(0.70f, 0.21f, 0.70f, NONE, 0.40f, 0.52f) else Plan(0.69f, 0.086f, 0.62f, NONE, 0.22f, 0.285f)
    Theme.WORLD ->
        if (wide) Plan(0.70f, 0.18f, 0.68f, NONE, 0.40f, 0.52f) else Plan(0.685f, 0.083f, 0.51f, NONE, 0.26f, 0.775f)
    else -> if (look.scene in FRAMED) {
        // The picture places itself (`host/bedside_still.h`); the words stand under it.
        Plan(0f, 0f, 0f, NONE, if (wide) 0.45f else 0.30f, if (wide) 0.775f else 0.755f)
    } else {
        // Small, and below and right of the time: he covers none of the figures.
        if (wide) Plan(0.755f, 0.15f, 0.86f, floatArrayOf(0.08f, 0.25f, 0.69f, 0.47f), 0.45f, 0.775f)
        else Plan(0.728f, 0.069f, 0.82f, floatArrayOf(0.09f, 0.21f, 0.76f, 0.435f), 0.30f, 0.755f)
    }
}

/**
 * The kinds with a row in `host/bedside_still.h`: looks with figures of their own, whose Home still is framed and
 * dimmed. Clockwork, Filings, Dew, Ice, Deep, Desert, Jungle, Inside, Voyage, Nixie, Candles, City, Honeycomb and Beach.
 */
private val FRAMED = setOf(6, 7, 8, 10, 11, 12, 13, 15, 16, 17, 18, 19, 20, 21)

/** The time is in these looks' picture. */
private fun timed(look: Theme) = look == Theme.CAST || look.scene in FRAMED

private val NONE = floatArrayOf(0f, 0f, 0f, 0f)

/** A calm warm grey-brown, 6.6:1 on black. */
private const val INK = 0xFFA38D6F.toInt()

/** The lines under a framed picture: dimmer, so that the time in it stays the brightest thing. */
private const val INK_UNDER = 0xFF6E5D49.toInt()

/** The lines' size in sp, before the owner's font size, and a line's height in parts of it. */
private const val WORDS_SP = 20f
private const val LEADING = 1.6f

/** The look's own faces: the words' and the numerals'. */
private class Faces(val words: Typeface?, val numerals: Typeface?)

/** In the `bedside` preferences: a still is being drawn, and the install its pipeline cache is from. */
private const val DRAWING = "drawing"
private const val BUILD = "cache_build"

private class BedsideFace(context: Context, private val whole: Boolean) : View(context) {
    private var thread: HandlerThread? = null
    private var worker: Handler? = null
    private var picture: Bitmap? = null
    private var words: Words? = null

    // The worker's own: what the picture it last drew was drawn from.
    private var drawnFrom = ""

    /** A look whose still could not be drawn is not tried again until the screen saver next starts. */
    private val failed = HashSet<Theme>()
    private var drawn: Bitmap? = null
    private val ink = TextPaint(Paint.ANTI_ALIAS_FLAG).apply { color = INK }
    private val faces = HashMap<Theme, Faces>()
    private val power = context.getSystemService(PowerManager::class.java)
    private val heat = PowerManager.OnThermalStatusChangedListener { redraw() }
    private var percent = -1

    private val clock = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            if (intent.action == Intent.ACTION_BATTERY_CHANGED) {
                val now = percentOf(intent)
                if (now == percent) return
                percent = now
            }
            redraw()
        }
    }

    fun start() {
        if (thread != null) return
        thread = HandlerThread("bedside").also {
            it.start()
            worker = Handler(it.looper)
        }
        val filter = IntentFilter(Intent.ACTION_TIME_TICK).apply {
            addAction(Intent.ACTION_TIME_CHANGED)
            addAction(Intent.ACTION_TIMEZONE_CHANGED)
            if (whole) addAction(Intent.ACTION_BATTERY_CHANGED)
        }
        ContextCompat.registerReceiver(context, clock, filter, ContextCompat.RECEIVER_NOT_EXPORTED)
        if (whole) power.addThermalStatusListener(context.mainExecutor, heat)
        redraw()
    }

    fun stop() {
        val running = thread ?: return
        thread = null
        val on = worker
        on?.removeCallbacksAndMessages(null)
        worker = null
        // The pictures go now, not with the view: a few tens of megabytes.
        on?.post {
            drawn = null
            drawnFrom = ""
        }
        picture = null
        running.quitSafely()
        context.unregisterReceiver(clock)
        if (whole) power.removeThermalStatusListener(heat)
    }

    override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) = redraw()

    /** Reads and draws off the main thread; what was asked before and not begun is dropped. */
    private fun redraw() {
        val on = worker ?: return
        val w = width
        val h = height
        if (w <= 0 || h <= 0) return
        on.removeCallbacksAndMessages(null)
        on.post {
            val now = System.currentTimeMillis()
            val time = DateFormat.format(if (DateFormat.is24HourFormat(context)) "HH:mm" else "h:mm", now).toString()
            // Asked again each time: a hand-over may begin while this shows.
            val next = if (whole && Handover.mayWork()) read(time, w, h)
            else Words(time, emptyList(), Theme.CAST) to null
            post {
                // Left while this was drawn.
                if (worker !== on) return@post
                words = next.first
                picture = next.second?.takeIf { it.width == width && it.height == height }
                invalidate()
            }
        }
    }

    private fun read(time: String, w: Int, h: Int): Pair<Words, Bitmap?> {
        val extras = ExtrasStore(context).state.value
        val look = when (val chosen = extras.bedsideLook) {
            "theme" -> ThemeStore(context) { daylight(context.applicationContext as FolioApp) }.worn.value.theme
            else -> Theme.of(chosen)
        }.takeIf { it == Theme.STRAND || it == Theme.WORLD || it.scene in FRAMED } ?: Theme.CAST
        val lines = buildList {
            if (extras.bedsideNext) nextEvent()?.let(::add)
            if (extras.bedsideAlarm) nextAlarm()?.let { add(Line(it, drop = 2)) }
            if (extras.bedsideCharge) {
                ContextCompat.registerReceiver(
                    context, null, IntentFilter(Intent.ACTION_BATTERY_CHANGED), ContextCompat.RECEIVER_NOT_EXPORTED,
                )?.let(::percentOf)?.takeIf { it >= 0 }?.let { add(Line("$it% charged", drop = 3)) }
            }
            Services.waiting().takeIf { it > 0 }?.let { add(Line("$it waiting", drop = 1)) }
        }
        val own = still(look, time, w, h)
        // A look whose picture can't be made (damaged or missing art) gives way to Cast.
        if (own == null && look != Theme.CAST && look in failed) {
            return Words(time, lines, Theme.CAST) to still(Theme.CAST, time, w, h)
        }
        return Words(time, lines, look) to own
    }

    /** The scene's still, or null where it can't or mustn't be drawn: a warm phone, or two deaths while drawing it. */
    private fun still(look: Theme, time: String, w: Int, h: Int): Bitmap? {
        if (power.currentThermalStatus >= PowerManager.THERMAL_STATUS_MODERATE) return null
        val pet = PetStore(context).pet.value
        val digits = if (timed(look)) digits(time) else 0
        val from = "$look $pet $digits $w $h"
        if (from == drawnFrom) return drawn
        if (look in failed) return null
        val prefs = context.getSharedPreferences("bedside", Context.MODE_PRIVATE)
        val deaths = "drawing_${BuildConfig.VERSION_CODE}_$look"
        val before = prefs.getInt(deaths, 0)
        if (before >= 2) {
            failed += look
            return null
        }
        val at = plan(look, w > h)
        val values = floatArrayOf(
            look.scene.toFloat(), at.clock[0], at.clock[1], at.clock[2], at.clock[3], digits.toFloat(),
            if (pet == Pet.OFF) -1f else pet.kind.toFloat(), at.feet, at.tall, at.x,
        )
        val cache = pipelines(prefs)
        prefs.edit(commit = true) { putInt(deaths, before + 1).putBoolean(DRAWING, true) }
        val made = runCatching {
            System.loadLibrary("next")
            val pixels = ByteBuffer.allocateDirect(w * h * 4)
            if (!Scene.still(values, w, h, pixels, cache.path)) return@runCatching null
            Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888).apply { copyPixelsFromBuffer(pixels) }
        }
        prefs.edit(commit = true) { putInt(deaths, 0).putBoolean(DRAWING, false) }
        return made.getOrElse { if (it is LinkageError || it is Exception || it is OutOfMemoryError) null else throw it }
            .also {
                if (it == null) {
                    failed += look
                    cache.delete()
                }
            }
            ?.also {
                drawn = it
                drawnFrom = from
            }
    }

    /**
     * The stills' own pipeline cache, apart from Home's: without it every minute compiles the look's shaders again.
     * It goes after a death while drawing (damaged data can crash a driver that the checksum passes) and after a new
     * install. The scene checks it against the GPU and driver, and bounds its size.
     */
    private fun pipelines(prefs: SharedPreferences): File {
        val file = File(context.cacheDir, "bedside.pipelines")
        val build = context.packageManager.getPackageInfo(context.packageName, 0).lastUpdateTime
        if (prefs.getBoolean(DRAWING, false) || prefs.getLong(BUILD, 0) != build) {
            file.delete()
            prefs.edit(commit = true) { putBoolean(DRAWING, false).putLong(BUILD, build) }
        }
        return file
    }

    /** `0xHHMM` as four 4-bit digits, 0xF in an empty place: `OpagentStage.digits`. */
    private fun digits(time: String): Int = time.filter { it.isDigit() }.padStart(4, ' ')
        .fold(0) { all, c -> all shl 4 or (c.digitToIntOrNull() ?: 0xF) }

    private fun nextEvent(): Line? = runCatching {
        if (context.checkSelfPermission(Manifest.permission.READ_CALENDAR) != PackageManager.PERMISSION_GRANTED) {
            return null
        }
        val now = System.currentTimeMillis()
        val end = LocalDate.now().plusDays(2).atStartOfDay(ZoneId.systemDefault()).toInstant().toEpochMilli()
        val uri = CalendarContract.Instances.CONTENT_URI.buildUpon()
        ContentUris.appendId(uri, now)
        ContentUris.appendId(uri, end)
        context.contentResolver.query(
            uri.build(),
            arrayOf(CalendarContract.Instances.TITLE, CalendarContract.Instances.BEGIN),
            "${CalendarContract.Instances.VISIBLE} = 1 AND ${CalendarContract.Instances.ALL_DAY} = 0" +
                " AND ${CalendarContract.Instances.BEGIN} > ?",
            arrayOf(now.toString()),
            "${CalendarContract.Instances.BEGIN} ASC",
        )?.use { rows ->
            if (!rows.moveToFirst()) return null
            val title = rows.getString(0).orEmpty().trim().ifEmpty { "Event" }
            Line(" at ${clockWords(rows.getLong(1))}", title)
        }
    }.getOrNull()

    private fun nextAlarm(): String? {
        val at = context.getSystemService(AlarmManager::class.java).nextAlarmClock?.triggerTime ?: return null
        val soon = Instant.ofEpochMilli(at).isBefore(Instant.now().plusSeconds(24 * 3600))
        return if (soon) "Alarm ${clockWords(at)}" else null
    }

    private fun clockWords(at: Long): String = DateFormat.getTimeFormat(context).format(Date(at))

    private fun percentOf(battery: Intent): Int {
        val level = battery.getIntExtra(BatteryManager.EXTRA_LEVEL, -1)
        val scale = battery.getIntExtra(BatteryManager.EXTRA_SCALE, 0)
        return if (level < 0 || scale <= 0) -1 else level * 100 / scale
    }

    override fun onDraw(canvas: Canvas) {
        canvas.drawColor(Color.BLACK)
        val say = words ?: return
        // A few pixels on each minute, so that nothing burns in.
        val minute = System.currentTimeMillis() / 60_000
        canvas.translate((minute * 7 % 13 - 6).toFloat(), (minute * 5 % 11 - 5).toFloat())
        val look = say.look
        val wide = width > height
        val short = minOf(width, height).toFloat()
        val at = plan(look, wide)
        val left = width * if (wide) 0.08f else 0.09f
        val still = picture
        if (still != null) canvas.drawBitmap(still, 0f, 0f, null)
        val face = faces.getOrPut(look) { facesOf(look) }
        // A time that isn't in the picture, or has no picture to be in, is written.
        if (still == null || !timed(look)) {
            ink.typeface = face.numerals
            ink.color = INK
            ink.textSize = short * if (look == Theme.WORLD) 0.11f else 0.17f
            canvas.drawText(say.time, left, height * at.timeY, ink)
        }
        ink.typeface = face.words
        ink.color = if (still != null && look.scene in FRAMED) INK_UNDER else INK
        // Strand's words stand above the pet, the others below the picture.
        val bottom = height * if (!wide && look == Theme.STRAND) 0.49f else 0.93f
        // Lying, the row stands this far down or lower: under Cast's digits, or under a framed picture.
        val under = if (look.scene in FRAMED) 0.82f else 0.72f
        words(canvas, say.lines, left, height * at.linesY, bottom, row = wide && timed(look), under)
    }

    /**
     * The lines from `top` down, or in a lying picture with the time in it beside each other, from `under` down, at the owner's font size. What doesn't
     * fit between the margins and `bottom` is first left out, down to two lines, and then written smaller.
     */
    private fun words(
        canvas: Canvas, all: List<Line>, left: Float, top: Float, bottom: Float, row: Boolean, under: Float,
    ) {
        val room = width - 2 * left
        val shown = all.toMutableList()
        var size = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, WORDS_SP, resources.displayMetrics)
        var texts: List<String>
        var baseline: Float
        while (true) {
            ink.textSize = size
            texts = shown.map { line ->
                if (line.title.isEmpty()) return@map line.rest
                val most = (if (row) room * 0.45f else room) - ink.measureText(line.rest)
                TextUtils.ellipsize(line.title, ink, most.coerceAtLeast(0f), TextUtils.TruncateAt.END)
                    .toString() + line.rest
            }
            val wide = texts.map(ink::measureText)
            // Lying, the row stands under the digits however tall its letters are.
            baseline = if (row) maxOf(top, height * under - ink.ascent()) else top
            val fits = if (row) {
                wide.sum() + size * 2 * (texts.size - 1) <= room
            } else {
                wide.all { it <= room } && top + (texts.size - 1) * size * LEADING + ink.descent() <= bottom
            }
            // An event whose title is all cut away says nothing.
            val bare = shown.indices.any { shown[it].title.isNotEmpty() && texts[it] == shown[it].rest }
            if (fits && !bare) break
            if (shown.size > 2) shown.remove(shown.maxBy { it.drop }) else size *= 0.94f
            if (size < 1f) break
        }
        var x = left
        texts.forEachIndexed { i, text ->
            canvas.drawText(text, x, if (row) baseline else top + i * size * LEADING, ink)
            if (row) x += ink.measureText(text) + size * 2
        }
    }

    private fun facesOf(look: Theme): Faces {
        fun face(file: String, weight: Int) = Typeface.Builder(context.assets, "fonts/$file.ttf")
            .setFontVariationSettings("'wght' $weight")
            .build()
        return when (look) {
            Theme.STRAND -> Faces(face("strand", 400), face("strand", 700))
            Theme.WORLD -> Faces(face("workshop", 400), face("workshop", 850))
            else -> Faces(face("cast", 400), face("cast", 800))
        }
    }
}
