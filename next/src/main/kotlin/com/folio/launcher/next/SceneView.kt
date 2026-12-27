package com.folio.launcher.next

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.hardware.SensorManager
import android.os.BatteryManager
import android.graphics.PixelFormat
import android.os.PowerManager
import android.view.MotionEvent
import android.view.SurfaceHolder
import android.view.SurfaceView
import android.view.ViewConfiguration
import kotlin.math.hypot
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

/**
 * The surface the 3D scene draws on, under the interface. A SurfaceView's surface is a layer behind the window, seen
 * through a hole in it. This one keeps the usual place, the lowest; a translucent BloodView asks for "media overlay",
 * one above. So the order is scene, interface, window, whatever order the views are in.
 */
class SceneView(context: Context, private val allowed: Boolean) : SurfaceView(context), SurfaceHolder.Callback2 {
    private var loop: SceneLoop? = null
    private val _alive = MutableStateFlow(allowed)

    /** There is a 3D scene, or one is still to be opened. */
    val alive: StateFlow<Boolean> = _alive
    private val _drawn = MutableStateFlow(SceneLoop.NO_PICTURE)

    /** The scene's kind whose picture is on screen; [SceneLoop.NO_PICTURE] while there is none. Kept while hidden. */
    val drawn: StateFlow<Int> = _drawn
    private var aggregated = false
    private var day = 0.5f
    private var calm = true
    private var kind = 1
    private var ground = Theme.SIGNAL.ground(day = false)
    private var panels = FloatArray(0)
    private var agents = 0
    private var year = 0
    private var seat = false
    private var petInput: PetInput? = null
    private var petPlace = PetPlace()
    private var ambience: FloatArray? = null

    /** Between the activity's onStart and onStop, with the screen on. */
    var onScreen = false
        set(value) {
            field = value
            tellShown()
        }

    init {
        holder.setFormat(PixelFormat.RGBX_8888)
        holder.addCallback(this)
        importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_NO
    }

    private var hot = false
    private var moving = "rest"

    private val battery = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) = tellBattery(intent)
    }

    private fun tellBattery(intent: Intent) {
        val scale = intent.getIntExtra(BatteryManager.EXTRA_SCALE, 0)
        if (scale <= 0) return
        loop?.battery(
            intent.getIntExtra(BatteryManager.EXTRA_LEVEL, scale) * 100 / scale,
            intent.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0,
        )
    }

    /** "Moving pictures": "rest", "always" or "still". */
    fun moving(word: String) {
        moving = word
        loop?.always(word == "always")
        loop?.state(day, calm || word == "still")
    }

    // Called once on registering and then only on a change.
    private val thermal = PowerManager.OnThermalStatusChangedListener { status ->
        hot = status >= PowerManager.THERMAL_STATUS_MODERATE
        loop?.hot(hot)
    }

    override fun onAttachedToWindow() {
        _drawn.value = SceneLoop.NO_PICTURE
        val sensors = context.getSystemService(SensorManager::class.java)
        loop = SceneLoop(allowed, pipelineCache(context).path, { _alive.value = it }, ::renewSurface, { _drawn.value = it }, sensors).also {
            it.hot(hot)
            it.kind(kind, ground)
            it.panels(panels)
            it.agents(agents)
            it.year(year)
            it.seat(seat)
            it.pet(petInput, petPlace)
            ambience?.let(it::ambience)
            it.always(moving == "always")
            it.state(day, calm || moving == "still")
        }
        // A sticky broadcast: registering answers with the battery as it is.
        context.registerReceiver(battery, IntentFilter(Intent.ACTION_BATTERY_CHANGED))?.let(::tellBattery)
        context.getSystemService(PowerManager::class.java)?.addThermalStatusListener(context.mainExecutor, thermal)
        tellShown()
        super.onAttachedToWindow()
    }

    /** SurfaceView gives its surface up in here, so [surfaceDestroyed] has run before the loop ends. */
    override fun onDetachedFromWindow() {
        super.onDetachedFromWindow()
        context.getSystemService(PowerManager::class.java)?.removeThermalStatusListener(thermal)
        context.unregisterReceiver(battery)
        loop?.close()
        loop = null
    }

    /** Gives the surface up and takes another. */
    private fun renewSurface() {
        visibility = GONE
        postDelayed({ visibility = VISIBLE }, RENEW_MS)
    }

    override fun onVisibilityAggregated(isVisible: Boolean) {
        super.onVisibilityAggregated(isVisible)
        aggregated = isVisible
        tellShown()
    }

    private fun tellShown() {
        loop?.shown(onScreen && aggregated)
    }

    override fun surfaceCreated(holder: SurfaceHolder) = Unit

    override fun surfaceChanged(holder: SurfaceHolder, format: Int, width: Int, height: Int) {
        loop?.surface(holder.surface, width, height)
    }

    override fun surfaceRedrawNeeded(holder: SurfaceHolder) = Unit

    /**
     * A surface with no picture yet is black, which a stage's ground must not flash: the window waits for the first one,
     * and shows its own ground until then. The dark three go on as they did.
     */
    override fun surfaceRedrawNeededAsync(holder: SurfaceHolder, drawingFinished: Runnable) {
        val loop = loop
        if (loop != null && kind > Theme.GLASS.scene) loop.onceDrawn(drawingFinished) else drawingFinished.run()
    }

    override fun surfaceDestroyed(holder: SurfaceHolder) {
        loop?.surfaceGone()
    }

    /** [day] is 0 at midnight and 0.5 at noon. [calm] shows one still picture. */
    fun set(day: Float, calm: Boolean) {
        this.day = day
        this.calm = calm
        loop?.state(day, calm || moving == "still")
    }

    fun show(theme: Theme, day: Boolean) {
        kind = theme.scene
        ground = theme.ground(day)
        loop?.kind(kind, ground)
    }

    fun year(word: Int) {
        year = word
        loop?.year(word)
    }

    /** Voyage from the pilot's seat. Told before the loop is there, so that its first frame is in the right view. */
    fun seat(on: Boolean) {
        seat = on
        loop?.seat(on)
    }

    fun agents(count: Int) {
        agents = count
        loop?.agents(count)
    }

    internal fun pet(input: PetInput?, place: PetPlace) {
        petInput = input
        petPlace = place
        loop?.pet(input, place)
    }

    fun ambience(values: FloatArray) {
        ambience = values
        loop?.ambience(values)
    }

    fun panels(values: FloatArray) {
        panels = values
        loop?.panels(values)
    }

    fun numbers(answer: (SceneNumbers) -> Unit) {
        loop?.numbers(answer)
    }

    private val slop = ViewConfiguration.get(context).scaledTouchSlop
    private var downX = 0f
    private var downY = 0f
    private var lastX = 0f
    private var lastY = 0f
    private var dragging = false
    private var fromRow = false

    /**
     * Watches the window's touches without taking them. Every press sends one ring, from the row or from empty home, when
     * the first finger comes down and at no other time. The scene leans after a drag that began on empty home; a drag
     * from anywhere runs it at the display's full rate.
     */
    fun watch(event: MotionEvent) {
        val x = event.x
        val y = event.y
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                downX = x
                downY = y
                dragging = false
                fromRow = Bridge.onRow(x, y, resources.displayMetrics.density)
                if (width > 0 && height > 0) loop?.touch(x / width, y / height)
            }
            MotionEvent.ACTION_MOVE -> {
                if (!dragging) dragging = hypot(x - downX, y - downY) > slop
                if (dragging && width > 0 && height > 0 && (x != lastX || y != lastY)) {
                    loop?.dragged()
                    if (!fromRow) loop?.pointer(2 * x / width - 1, 1 - 2 * y / height)
                }
            }
            MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                if (dragging && !fromRow) loop?.pointer(0f, 0f)
                dragging = false
            }
        }
        lastX = x
        lastY = y
    }

    private companion object {
        /** Long enough for the old surface to have been let go. */
        const val RENEW_MS = 100L
    }
}
