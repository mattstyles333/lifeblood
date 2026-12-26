package com.folio.launcher.next

import android.Manifest
import android.app.Activity
import android.app.AlarmManager
import android.content.BroadcastReceiver
import android.content.ContentUris
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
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
import android.text.format.DateFormat
import android.view.View
import androidx.core.content.edit
import com.folio.launcher.BuildConfig
import com.folio.launcher.FolioApp
import com.folio.launcher.handover.Handover
import com.folio.launcher.quiet.bedsideShowing
import java.nio.ByteBuffer
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.util.Date

/** The gear beside Lifeblood in Android's screen saver settings: Home, at Settings' Extras. */
class BedsideSettings : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // In safe mode there are no pages to ask for.
        if (!(application as FolioApp).safeMode) BloodActivity.settingsAsked = "extras"
        startActivity(Intent(this, HomeActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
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

private class Words(val time: String, val lines: List<String>)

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
        if (wide) Plan(0.70f, 0.33f, 0.70f, NONE, 0.40f, 0.52f) else Plan(0.69f, 0.133f, 0.62f, NONE, 0.22f, 0.285f)
    Theme.WORLD ->
        if (wide) Plan(0.70f, 0.30f, 0.68f, NONE, 0.40f, 0.52f) else Plan(0.685f, 0.136f, 0.51f, NONE, 0.26f, 0.775f)
    else ->
        if (wide) Plan(0.725f, 0.23f, 0.81f, floatArrayOf(0.08f, 0.25f, 0.69f, 0.47f), 0.45f, 0.775f)
        else Plan(0.652f, 0.11f, 0.79f, floatArrayOf(0.10f, 0.21f, 0.74f, 0.435f), 0.30f, 0.755f)
}

private val NONE = floatArrayOf(0f, 0f, 0f, 0f)

/** Warm and at 7:1 on black. */
private const val INK = 0xFFBF9058.toInt()

private class BedsideFace(context: Context, private val whole: Boolean) : View(context) {
    private var thread: HandlerThread? = null
    private var worker: Handler? = null
    private var picture: Bitmap? = null
    private var words: Words? = null

    // The worker's own: what the picture it last drew was drawn from.
    private var drawnFrom = ""
    private var drawn: Bitmap? = null
    private val ink = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = INK }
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
        context.registerReceiver(clock, filter, Context.RECEIVER_NOT_EXPORTED)
        if (whole) power.addThermalStatusListener(context.mainExecutor, heat)
        redraw()
    }

    fun stop() {
        val running = thread ?: return
        thread = null
        worker?.removeCallbacksAndMessages(null)
        worker = null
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
            val next = if (whole && Handover.mayWork()) read(time, w, h) else Words(time, emptyList()) to null
            post {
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
        }.takeIf { it == Theme.STRAND || it == Theme.WORLD } ?: Theme.CAST
        this.look = look
        val lines = buildList {
            if (extras.bedsideNext) nextEvent()?.let(::add)
            if (extras.bedsideAlarm) nextAlarm()?.let(::add)
            if (extras.bedsideCharge) {
                context.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
                    ?.let(::percentOf)?.takeIf { it >= 0 }?.let { add("$it% charged") }
            }
            Services.waiting().takeIf { it > 0 }?.let { add("$it waiting") }
        }
        return Words(time, lines) to still(look, time, w, h)
    }

    @Volatile
    private var look = Theme.CAST

    /** The scene's still, or null where it can't or mustn't be drawn: a warm phone, or two deaths while drawing it. */
    private fun still(look: Theme, time: String, w: Int, h: Int): Bitmap? {
        if (power.currentThermalStatus >= PowerManager.THERMAL_STATUS_MODERATE) return null
        val pet = PetStore(context).pet.value
        // Only Cast's picture has the time in it.
        val digits = if (look == Theme.CAST) digits(time) else 0
        val from = "$look $pet $digits $w $h"
        if (from == drawnFrom) return drawn
        val prefs = context.getSharedPreferences("bedside", Context.MODE_PRIVATE)
        val deaths = "drawing_${BuildConfig.VERSION_CODE}"
        val before = prefs.getInt(deaths, 0)
        if (before >= 2) return null
        val at = plan(look, w > h)
        val values = floatArrayOf(
            look.scene.toFloat(), at.clock[0], at.clock[1], at.clock[2], at.clock[3], digits.toFloat(),
            if (pet == Pet.OFF) -1f else pet.kind.toFloat(), at.feet, at.tall, at.x,
        )
        prefs.edit(commit = true) { putInt(deaths, before + 1) }
        val made = runCatching {
            System.loadLibrary("next")
            val pixels = ByteBuffer.allocateDirect(w * h * 4)
            if (!Scene.still(values, w, h, pixels)) return@runCatching null
            Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888).apply { copyPixelsFromBuffer(pixels) }
        }
        prefs.edit(commit = true) { putInt(deaths, 0) }
        return made.getOrElse { if (it is LinkageError || it is Exception || it is OutOfMemoryError) null else throw it }
            ?.also {
                drawn = it
                drawnFrom = from
            }
    }

    /** `0xHHMM` as four 4-bit digits, 0xF in an empty place: `OpagentStage.digits`. */
    private fun digits(time: String): Int = time.filter { it.isDigit() }.padStart(4, ' ')
        .fold(0) { all, c -> all shl 4 or (c.digitToIntOrNull() ?: 0xF) }

    private fun nextEvent(): String? = runCatching {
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
            val short = if (title.length > 26) title.take(25).trimEnd() + "…" else title
            "$short at ${clockWords(rows.getLong(1))}"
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
        val wide = width > height
        val short = minOf(width, height).toFloat()
        val at = plan(look, wide)
        val left = width * if (wide) 0.08f else 0.09f
        val still = picture
        if (still != null) canvas.drawBitmap(still, 0f, 0f, null)
        // Cast's time is in its picture; without one, and in the other two, it is written.
        if (still == null || look != Theme.CAST) {
            ink.typeface = Typeface.DEFAULT_BOLD
            ink.textSize = short * if (look == Theme.WORLD) 0.11f else 0.17f
            canvas.drawText(say.time, left, height * at.timeY, ink)
        }
        ink.typeface = Typeface.DEFAULT
        ink.textSize = short * 0.038f
        say.lines.forEachIndexed { i, line ->
            canvas.drawText(line, left, height * at.linesY + i * ink.textSize * 1.9f, ink)
        }
    }
}
