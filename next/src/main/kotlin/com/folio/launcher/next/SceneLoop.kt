package com.folio.launcher.next

import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.os.Debug
import android.os.Handler
import android.os.HandlerThread
import android.os.Looper
import android.os.Process
import android.os.SystemClock
import android.util.Log
import android.view.Choreographer
import android.view.Surface
import com.folio.launcher.telemetry.Telemetry
import java.util.concurrent.CountDownLatch
import kotlin.math.abs
import kotlin.math.roundToInt

/** The longest step of building ahead since the process began. Scene threads write it. */
@Volatile private var longestStepNs = 0L

/** The longest the main thread has waited for a scene to let its surface go, since the process began. It alone writes. */
@Volatile private var longestWaitNs = 0L

/**
 * How smooth it has been, for the theme on screen, since the start or since the numbers line was last turned on: late
 * frames of all frames and the worst one, for the interface and then the scene. Numbers only, kept in memory, never sent
 * or logged. Then the longest step of building ahead, which a surface going away may have to sit out. From any thread;
 * empty without the library. The numbers line shows it, and a Settings › About row can.
 */
fun smoothness(): String {
    val n = LongArray(6)
    try {
        Scene.meter(n)
    } catch (_: UnsatisfiedLinkError) {
        return ""
    }
    fun part(name: String, at: Int) = "$name ${n[at + 1]}/${n[at]} late, worst ${(n[at + 2] + 500) / 1000} ms"
    return part("ui", 0) + " · " + part("scene", 3) + " · step ${(longestStepNs + 500_000) / 1_000_000} ms" +
        " · wait ${(longestWaitNs + 500_000) / 1_000_000} ms"
}

/** For the numbers line. [fps] counts only while RUNNING. */
class SceneNumbers(val state: State, val fps: Int, val width: Int, val height: Int, val memory: String) {
    enum class State {
        RUNNING,

        /** Not yet a second of frames to count. */
        MEASURING,

        /** At rest on one picture. */
        STILL,

        /** Asking to draw, but nothing has come out for a second. */
        WAITING,
        OFF,
        LOST,
    }
}

/**
 * The thread the scene ticks on, and every call into it: the public functions only post there, so nothing else needs a
 * lock. Without a scene ([allowed] false, no library, or a GPU that gave up) it paints the surface one plain colour.
 */
class SceneLoop(
    private val allowed: Boolean,
    private val cache: String,
    /** Told on the scene thread whether there is a scene. */
    private val alive: (Boolean) -> Unit,
    /** Asked on the main thread for a new surface: a lost scene has painted this one, and no GPU can have it after. */
    private val renew: () -> Unit,
    /** Told the kind whose picture is on screen, [NO_PICTURE] while there is none, on the scene thread or the main one. */
    private val drew: (Int) -> Unit,
    /** For picking the phone up, which wakes a rest. */
    private val sensors: SensorManager?,
) {
    private val thread = HandlerThread("Scene", Process.THREAD_PRIORITY_DISPLAY).apply { start() }
    private val handler = Handler(thread.looper)

    // The finger, written by the main thread and read once a frame.
    @Volatile private var pointerX = 0f
    @Volatile private var pointerY = 0f
    @Volatile private var movedNs = Long.MIN_VALUE / 2

    // Written by the main thread as soon as it knows, ahead of what it posts: neither a frame nor a step of building starts
    // after them.
    @Volatile private var going = false
    @Volatile private var hiding = false

    // Both threads, under [saying]: the scene thread may be busy building when the main one needs them.
    private val saying = Any()
    // The kind whose picture has been told of; a change of kind over a picture still has to cross over to it.
    private var pictured = NO_PICTURE
    // The surface has had no picture yet: it is black.
    private var blank = true

    // The main thread only: the surfaces given up, and when the interface has had time to lay its plain ground.
    private var gone = 0
    private var groundedAt = 0L

    // From here down, the scene thread only.
    private var scene = 0L
    private var opened = false
    private var surface: Surface? = null
    private var shown = false
    private var lost = false
    private var day = 0.5f
    private var calm = true
    private var stateStale = true
    private var kind = 1
    private var kindStale = true
    // A picture has come out since the scene was last hidden. Unlike [drewNs] it outlives a rest under a layer.
    private var onShow = false
    private var crossing = false
    private var crossedNs = 0L
    private var crossedAtNs = 0L
    private var ground = 0xFF050607.toInt()
    private val main = Handler(Looper.getMainLooper())
    private val awaiting = ArrayList<Runnable>()
    private var panels = FloatArray(0)
    private var panelsStale = false
    private var covered = false
    private var hot = false
    private var agents = 0
    // A new loop tells its count, even none: the scene's C side keeps the last one.
    private var agentsStale = true
    private var year = 0
    private var yearStale = true
    private var seat = false
    private var seatStale = true
    private var petInput: PetInput? = null
    private var petPlace = PetPlace()
    private var petStale = false

    /** The weather and the music, and whether the scene has yet to be told. */
    private var ambience: FloatArray? = null
    private var ambienceStale = false
    private var stirredNs = Long.MIN_VALUE / 2
    // A stir (a touch, the phone picked up, an agent) keeps the pictures moving for a good while; a tick (the minute, a
    // change in what is shown) only long enough to show it. Then the scene rests.
    private var stirNs = System.nanoTime()
    private var tickNs = stirNs
    private var always = false
    private var charging = false
    /** Under [LOW] percent and not charging. */
    private var flat = false
    // Seconds each kind has been on show, and what has been reported of it already.
    private val showNs = LongArray(SceneFigures.KINDS)
    private var sinceNs = 0L
    private val told = Array(SceneFigures.KINDS) { LongArray(3) }
    // Per kind since it was last reported: this thread's CPU time in ticks that drew, how many did, how many of those
    // came late, and the vsyncs woken for nothing.
    private val cpuNs = LongArray(SceneFigures.KINDS)
    private val cpuFrames = LongArray(SceneFigures.KINDS)
    private val lateFrames = LongArray(SceneFigures.KINDS)
    private val waits = LongArray(SceneFigures.KINDS)
    private var sentX = 0f
    private var sentY = 0f
    private var scale = FIRST_SCALE
    private var sentScale = 0f
    private var sentFps = 0
    private var voted = 0f
    private var scheduled = false
    private var later = false

    // How the frames are running.
    private var lastNs = 0L
    private var seen = 0
    private var late = 0
    private var drewNs = 0L
    private var resting = false
    private var secondNs = 0L
    private var secondFrames = 0
    private var fps = 0

    /** A new surface, or a new size for this one. */
    fun surface(next: Surface, width: Int, height: Int) {
        going = false
        handler.post {
            if (!opened) {
                opened = true
                scene = if (allowed) open() else 0
                if (scene != 0L) {
                    ifThere { Scene.cache(scene, cache) }
                    Scene.shown(scene, shown)
                }
            }
            surface = next
            // Unknown: the same surface at a new size keeps its vote, which calm has yet to take back.
            voted = Float.NaN
            alive(scene != 0L && !lost)
            if (scene == 0L || lost) {
                paintPlain()
            } else {
                Scene.surface(scene, next, width, height)
                ask()
                prepareSoon()
            }
        }
    }

    /**
     * Waits until the scene has let go of the surface, however long that takes: Android frees it when the caller returns.
     * Posted behind anything that came before, so an earlier [surface] can't bring a dead one back.
     */
    fun surfaceGone() {
        going = true
        gone++
        val done = CountDownLatch(1)
        ifThere { Scene.hurry(true) } // the thread may be in a tick that builds
        handler.post {
            stop()
            ifThere { Scene.hurry(false) }
            if (scene != 0L) Scene.surface(scene, null, 0, 0)
            surface = null
            synchronized(saying) { blank = true }
            lost = false
            onShow = false
            crossing = false
            done.countDown()
        }
        var interrupted = false
        val from = System.nanoTime()
        while (true) {
            try {
                done.await()
                break
            } catch (_: InterruptedException) {
                interrupted = true
            }
        }
        longestWaitNs = maxOf(longestWaitNs, System.nanoTime() - from)
        if (interrupted) Thread.currentThread().interrupt()
    }

    /** Hidden means no ticks at all, not ticks that draw nothing. */
    fun shown(now: Boolean) {
        hiding = !now
        handler.post {
            if (now == shown) return@post
            shown = now
            if (now) {
                sinceNs = System.nanoTime()
                stir()
            } else {
                spent()
                // Back on screen the scene has finished any change of kind at once.
                onShow = false
                crossing = false
            }
            if (scene != 0L) Scene.shown(scene, now)
            // The C side keeps one year for every loop, and another loop's may have come after ours.
            if (now) yearStale = true
            handler.removeCallbacks(away)
            if (now) {
                ask()
                prepareSoon()
            } else {
                stop()
                report()
                handler.postDelayed(away, AWAY_MS)
            }
        }
    }

    /** The app's memory once the last long hiding had let go, KB; 0 once told. */
    private var awayPssKb = 0L

    /** Hidden for long: one tick while paused lets go of the scene's big textures. */
    private val away = Runnable {
        if (scene != 0L && !shown) {
            Scene.tick(scene, System.nanoTime())
            awayPssKb = Debug.getPss()
        }
    }

    fun state(day: Float, calm: Boolean) {
        handler.post {
            if (day == this.day && calm == this.calm && !stateStale) return@post
            if (this.calm && !calm) prepareSoon()
            // The minute's tick changes only the time of day: that alone doesn't start the wait for a rest again.
            if (calm != this.calm) stir() else tick()
            this.day = day
            this.calm = calm
            stateStale = true
            ask()
        }
    }

    /** The owner's "Moving pictures": [on] never rests while there is battery and the phone is cool. */
    fun always(on: Boolean) {
        handler.post {
            if (on == always) return@post
            always = on
            stir()
            ask()
        }
    }

    /** [level] in percent. */
    fun battery(level: Int, plugged: Boolean) {
        handler.post {
            val low = !plugged && level < LOW
            if (plugged == charging && low == flat) return@post
            charging = plugged
            flat = low
            stir()
            ask()
        }
    }

    /** The engine hands over from the last touch by itself. */
    fun kind(next: Int, plain: Int) {
        handler.post {
            if (plain != ground) {
                ground = plain
                if (scene == 0L || lost) paintPlain()
            }
            if (next == kind && !kindStale) return@post
            // Another theme is another try: a new surface resets the scene's count of failures.
            if (lost && next != kind) main.post(renew)
            if (next != kind) {
                // Over a picture on screen the old one leaves slowly. Out of sight, or calm, the new one is just there.
                crossing = !calm && canDraw() && onShow
                crossedNs = 0
                crossedAtNs = 0
                picture(NO_PICTURE)
            }
            spent()
            kind = next
            kindStale = true
            stir()
            ask()
            prepareSoon()
        }
    }

    /**
     * Runs [done] on the main thread once the next picture is out, or where none is coming, and waits no longer than
     * [DRAWN_LIMIT_MS] for one: the window is waiting on it. A surface still black by then is first said to have no
     * picture, and [done] runs [GROUND_MS] later, over the plain ground. Main thread; the limit is kept there too, so
     * that a scene thread busy building can't hold it up.
     */
    fun onceDrawn(done: Runnable) {
        val surfaces = gone
        var ran = false
        val once = object : Runnable {
            override fun run() {
                if (ran) return
                // Not for a surface given up since: nobody sees it, and the next return would start on the ground.
                val wait = if (surfaces == gone) groundWait() else 0L
                if (wait > 0) {
                    main.postDelayed(this, wait)
                } else {
                    ran = true
                    done.run()
                }
            }
        }
        main.postDelayed(once, DRAWN_LIMIT_MS)
        handler.post {
            awaiting += once
            if (canDraw()) ask() else drawn.run()
        }
    }

    /** How long a black surface still needs before the window may show it; 0 or less when it may. Main thread. */
    private fun groundWait(): Long = synchronized(saying) {
        if (!blank) return 0
        val now = SystemClock.uptimeMillis()
        if (picture(NO_PICTURE)) groundedAt = now + GROUND_MS
        groundedAt - now
    }

    private val drawn = Runnable {
        // Run on every frame: no iterator while nobody waits.
        if (awaiting.isNotEmpty()) {
            awaiting.forEach { main.post(it) }
            awaiting.clear()
        }
    }

    /** The time of year; wakes a resting scene, as [agents] does. */
    fun year(word: Int) {
        handler.post {
            if (word == year) return@post
            year = word
            yearStale = true
            tick()
            ask()
        }
    }

    /** Voyage's view; wakes a resting scene, as [year] does. */
    fun seat(on: Boolean) {
        handler.post {
            if (on == seat) return@post
            seat = on
            seatStale = true
            stir()
            ask()
        }
    }

    /** Wakes a resting scene once, to draw its lights again. */
    fun agents(count: Int) {
        handler.post {
            if (count == agents) return@post
            agents = count
            agentsStale = true
            stir()
            ask()
        }
    }

    /** Wakes a resting scene, as a change of state does: its one still picture has to be drawn again. */
    fun panels(values: FloatArray) {
        handler.post {
            // Unchanged panels wake it too: that is how the interface says a stage has changed.
            panels = values
            covered = coversWindow(values)
            panelsStale = true
            tick()
            ask()
        }
    }

    /** Main thread. Doesn't wake a resting scene by itself: the press before it has ([touch]). */
    fun pointer(x: Float, y: Float) {
        pointerX = x
        pointerY = y
    }

    /** Main thread: a finger is dragging, wherever it began. */
    fun dragged() {
        movedNs = System.nanoTime()
    }

    /** The phone says it is warm: no 120 until it says otherwise. */
    fun hot(now: Boolean) {
        handler.post {
            hot = now
            stir()
            petStale = petStale || petInput != null
            ask()
        }
    }

    /** The pet and where Home has room for him; a null [input] is no pet. */
    internal fun pet(input: PetInput?, place: PetPlace) {
        handler.post {
            if (input == petInput && place == petPlace) return@post
            petInput = input
            petPlace = place
            petStale = true
            tick()
            ask()
            // What draws him is built a piece at a time, as the themes are.
            prepareSoon()
        }
    }

    /** `OpagentAmbience`: the weather and the music. */
    fun ambience(values: FloatArray) {
        handler.post {
            if (values.contentEquals(ambience)) return@post
            ambience = values
            ambienceStale = true
            tick()
            ask()
        }
    }

    /** One ring from a place in the window, 0..1 from the top left. */
    fun touch(x: Float, y: Float) {
        handler.post {
            stir()
            ask()
            if (canDraw() && !calm && !covered) Scene.touch(scene, x, y)
        }
    }

    /** Answers on the scene thread. */
    fun numbers(answer: (SceneNumbers) -> Unit) {
        handler.post {
            val size = if (scene != 0L) Scene.size(scene) else 0
            val state = when {
                lost -> SceneNumbers.State.LOST
                scene == 0L -> SceneNumbers.State.OFF
                resting -> SceneNumbers.State.STILL
                drewNs != 0L && System.nanoTime() - drewNs > SECOND_NS -> SceneNumbers.State.WAITING
                fps == 0 -> SceneNumbers.State.MEASURING
                else -> SceneNumbers.State.RUNNING
            }
            answer(SceneNumbers(state, fps, (size ushr 32).toInt(), size.toInt(), memory() + figures()))
        }
    }

    /** The scene's GPU memory, for the numbers line; empty without a scene. */
    private fun memory(): String {
        if (scene == 0L) return ""
        val n = LongArray(3)
        try {
            Scene.memory(scene, n)
        } catch (_: UnsatisfiedLinkError) {
            return ""
        }
        fun mb(at: Int) = (n[at] + 500_000) / 1_000_000
        return " · gpu ${mb(0)} MB, lazy ${mb(1)} of ${mb(2)}"
    }

    /** What each kind seen so far has cost, by its number: numbers only. */
    private fun measured(): List<Map<String, Long>> {
        if (scene == 0L) return emptyList()
        return try {
            (0 until SceneFigures.KINDS).mapNotNull { at ->
                val n = LongArray(7) { SceneFigures.read(scene, at, it) }
                if (n[5] == 0L) {
                    null
                } else {
                    mapOf(
                        "kind" to at.toLong(), "rest_us" to n[0], "move_us" to n[1], "scale" to n[2],
                        "first_ms" to n[3], "steps" to n[4],
                        "frames" to n[5], "gpu_ms" to n[6],
                    )
                }
            }
        } catch (_: UnsatisfiedLinkError) {
            emptyList()
        }
    }

    /** The same for the numbers line: GPU ms at rest and moving, render scale, first picture, steps of the scale. */
    private fun figures(): String = measured().joinToString("") {
        fun ms(name: String) = (it.getValue(name) + 50) / 100 / 10.0
        " · k${it["kind"]} gpu ${ms("rest_us")}/${ms("move_us")} ms ×${it.getValue("scale") / 1000.0}" +
            " first ${it["first_ms"]} ms steps ${it["steps"]}"
    }

    /** The last call. Ticking has stopped before the scene is destroyed because both happen on this thread. */
    fun close() {
        handler.post {
            stop()
            if (scene != 0L) Scene.close(scene)
            scene = 0
            surface = null
        }
        thread.quitSafely()
    }

    private fun open(): Long = try {
        Scene.open(SEED, START)
    } catch (e: LinkageError) {
        Log.w("OpagentNext", "no scene: ${e.javaClass.simpleName}")
        0
    }

    private val frame = Choreographer.FrameCallback { ns ->
        scheduled = false
        // A frame may have to build all a scene needs: not one while the main thread waits, or is about to.
        if (going || hiding || !canDraw()) return@FrameCallback
        if (drewNs == 0L) drewNs = ns // counts a wait for the very first picture too
        sendWishes(ns)
        val cpu = Debug.threadCpuTimeNanos()
        when (Scene.tick(scene, ns)) {
            Scene.DREW -> {
                if (kind in cpuNs.indices) {
                    cpuNs[kind] += Debug.threadCpuTimeNanos() - cpu
                    cpuFrames[kind]++
                }
                resting = calm
                arrive(ns)
                drewNs = ns
                count(ns)
                drawn.run()
                // Under 60 a second, sleep through the vsyncs between: ask for the one the next picture is due on.
                // Counted from this vsync, not from now: however long the tick took, the wake comes just ahead of it.
                ask(if (sentFps >= FPS) 0L else (ns + SECOND_NS / paceOr(WINDING_FPS) - SLACK_NS - System.nanoTime()) / 1_000_000)
            }
            Scene.WAIT -> {
                if (kind in waits.indices) waits[kind]++
                ask()
            }
            Scene.LOST -> {
                stop()
                lost = true
                picture(NO_PICTURE)
                alive(false)
                Log.w("OpagentNext", "scene lost")
                paintPlain()
            }
            else -> {
                stop()
                resting = true
                if (sentFps == 0 && !calm) listen()
                // At rest nothing more of a change of kind is coming.
                if (crossing) {
                    crossing = false
                    picture(kind)
                }
            }
        }
    }

    /**
     * A picture of [kind] came out. After a change of kind it counts only once the old one has left: the scene crosses
     * over in [CROSSING_NS] of moving time, and moves at most [LONGEST_STEP_NS] a frame (`blood/scene/handover.blood`).
     */
    private fun arrive(ns: Long) {
        onShow = true
        synchronized(saying) { blank = false }
        if (crossing) {
            if (crossedAtNs != 0L) crossedNs += minOf(ns - crossedAtNs, LONGEST_STEP_NS)
            crossedAtNs = ns
            if (crossedNs < CROSSING_NS && !calm) return
            crossing = false
        }
        picture(kind)
    }

    /** Tells [drew] of a change, and says whether there was one. Either thread. */
    private fun picture(of: Int): Boolean = synchronized(saying) {
        if (of == pictured) return false
        pictured = of
        drew(of)
        true
    }

    /** Builds what will likely be needed next, a piece at a time while nothing moves, then stops asking. */
    private val prepare = object : Runnable {
        override fun run() {
            if (going || hiding || !canDraw() || calm) return
            var more = System.nanoTime() - lastMoved(System.nanoTime()) < SECOND_NS
            if (!more) {
                val from = System.nanoTime()
                ifThere { more = Scene.prepare(scene) }
                longestStepNs = maxOf(longestStepNs, System.nanoTime() - from)
            }
            if (more) handler.postDelayed(this, PREPARE_STEP_MS)
        }
    }

    private fun prepareSoon() {
        handler.removeCallbacks(prepare)
        handler.postDelayed(prepare, PREPARE_AFTER_MS)
    }

    private fun lastMoved(now: Long): Long {
        var onScreen = 0L
        ifThere { onScreen = Scene.moved(now) }
        return if (onScreen == 0L) movedNs else maxOf(movedNs, onScreen)
    }

    /** A softening panel over all of the window, but for a status bar's height at the top. */
    private fun coversWindow(values: FloatArray): Boolean = (0 until values.size / 6).any {
        val at = it * 6
        values[at] <= EDGE && values[at + 1] <= STATUS_BAR && values[at] + values[at + 2] >= 1 - EDGE &&
            values[at + 1] + values[at + 3] >= 1 - EDGE && values[at + 5] >= COVERS
    }

    private fun paceOr(still: Int) = if (sentFps > 0) sentFps else still

    private fun stir() {
        stirNs = System.nanoTime()
    }

    private fun tick() {
        tickNs = System.nanoTime()
    }

    private var listening = false
    private val gravity = FloatArray(3)
    private var felt = false

    /** While resting: the phone moved in the hand is a stir. Nothing is read while the pictures move. */
    private val pickUp = object : SensorEventListener {
        override fun onSensorChanged(event: SensorEvent) {
            val v = event.values
            if (!felt) {
                felt = true
                v.copyInto(gravity, 0, 0, 3)
            } else if (abs(v[0] - gravity[0]) + abs(v[1] - gravity[1]) + abs(v[2] - gravity[2]) > PICKED_UP) {
                stir()
                ask()
            }
        }

        override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) = Unit
    }

    private fun listen() {
        val sensor = sensors?.getDefaultSensor(Sensor.TYPE_ACCELEROMETER) ?: return
        if (listening) return
        felt = false
        listening = sensors.registerListener(pickUp, sensor, SensorManager.SENSOR_DELAY_NORMAL, handler)
    }

    private fun deafen() {
        if (listening) sensors?.unregisterListener(pickUp)
        listening = false
    }

    /** Adds the time since the last look to the kind on show. */
    private fun spent() {
        val now = System.nanoTime()
        if (sinceNs != 0L && kind in showNs.indices) showNs[kind] += now - sinceNs
        sinceNs = if (shown) now else 0
    }

    /** What each kind has cost since the last time it was hidden: numbers only. */
    private fun report() {
        // The interface's frames presented, repeats skipped and draw calls since the last event, whichever scene it is about.
        val ui = LongArray(9)
        ifThere { Scene.meter(ui) }
        measured().forEach { figures ->
            val at = figures.getValue("kind").toInt()
            val now = longArrayOf(showNs[at] / SECOND_NS, figures.getValue("frames"), figures.getValue("gpu_ms"))
            if (now[0] == told[at][0] && now[1] == told[at][1]) return@forEach
            Telemetry.event(
                "scene.smoothness",
                figures + why(at) + mapOf(
                    "seconds" to now[0] - told[at][0], "frames" to now[1] - told[at][1], "gpu_ms" to now[2] - told[at][2],
                    "cpu_us" to cpuNs[at] / maxOf(cpuFrames[at], 1L) / 1000, "late" to lateFrames[at], "waits" to waits[at],
                    "ui_frames" to ui[6] - toldUi[0], "ui_repeats" to ui[7] - toldUi[1], "ui_draws" to ui[8] - toldUi[2],
                ) + if (awayPssKb > 0) mapOf("hidden_pss_kb" to awayPssKb) else emptyMap(),
            )
            cpuNs[at] = 0
            cpuFrames[at] = 0
            lateFrames[at] = 0
            waits[at] = 0
            ui.copyInto(toldUi, 0, 6, 9)
            awayPssKb = 0
            now.copyInto(told[at])
        }
    }

    /** Why a scale below the most stays: as 8 to 10 of `scene_host_figure`. */
    private fun why(at: Int): Map<String, Long> = try {
        mapOf(
            "room" to SceneFigures.read(scene, at, 8), "judged" to SceneFigures.read(scene, at, 9),
            "held_s" to SceneFigures.read(scene, at, 10),
        )
    } catch (_: UnsatisfiedLinkError) {
        emptyMap()
    }

    private fun canDraw() = scene != 0L && surface != null && shown && !lost

    private fun ask(delayMs: Long = 0) {
        deafen()
        if (!canDraw()) return
        // A frame for now can't wait behind one posted for later: a touch never sits out a slow pace.
        if (scheduled && (delayMs > 0 || !later)) return
        if (scheduled) Choreographer.getInstance().removeFrameCallback(frame)
        later = delayMs > 0
        scheduled = true
        Choreographer.getInstance().postFrameCallbackDelayed(frame, delayMs.coerceAtLeast(0))
    }

    private fun stop() {
        drawn.run()
        if (scheduled) Choreographer.getInstance().removeFrameCallback(frame)
        scheduled = false
        deafen()
        fps = 0
        drewNs = 0
        secondNs = 0
        restartCounts()
        vote(0f)
    }

    /** For what the scene's library may not know yet. */
    private inline fun ifThere(call: () -> Unit) {
        try {
            call()
        } catch (_: UnsatisfiedLinkError) {
        }
    }

    private fun sendWishes(ns: Long) {
        if (kindStale) {
            kindStale = false
            ifThere { Scene.kind(scene, kind) }
        }
        if (seatStale) {
            seatStale = false
            ifThere { Scene.view(scene, seat) }
        }
        if (yearStale) {
            yearStale = false
            ifThere { Scene.year(scene, year) }
        }
        if (agentsStale) {
            agentsStale = false
            ifThere { Scene.agents(scene, agents) }
        }
        if (panelsStale) {
            panelsStale = false
            // The one place that calls opagent_scene_set_panels.
            ifThere { Scene.panels(scene, panels) }
        }
        if (ambienceStale) {
            ambienceStale = false
            ambience?.let { values -> ifThere { Scene.ambience(scene, values) } }
        }
        if (petStale) {
            petStale = false
            ifThere { Scene.pet(scene, petInput?.let { petValues(it) }) }
        }
        // A drag on the dock row moves nothing the scene is told of, and no shader may be compiled under a finger.
        val dragged = movedNs
        if (dragged != stirredNs) {
            stirredNs = dragged
            ifThere { Scene.stir(scene) }
        }
        val x = pointerX
        val y = pointerY
        if (x != sentX || y != sentY) stir()
        if (stateStale || x != sentX || y != sentY) {
            Scene.state(scene, day, x, y, calm)
            stateStale = false
            sentX = x
            sentY = y
        }
        val moving = !calm && ns - lastMoved(ns) < HOLD_NS
        val now = System.nanoTime()
        // Low on battery or warm: half the pace, and a rest sooner, whatever the owner chose.
        val low = hot || flat
        val stirred = maxOf(stirNs, movedNs)
        val restNs = maxOf(stirred + if (low) REST_LOW_NS else REST_NS, tickNs + TICK_NS)
        var wanted = when {
            calm -> FPS
            (low || (!always && !charging)) && now >= restNs -> 0 // the library runs time down, then answers REST
            moving -> FAST_FPS
            now - stirred < AWAKE_NS -> FPS
            else -> pace().let { if (covered) minOf(it, COVERED_FPS) else it }
        }
        if (low && !calm) wanted = minOf(wanted, LOW_FPS)
        if (wanted != sentFps || scale != sentScale) {
            Scene.quality(scene, scale, wanted)
            sentFps = wanted
            sentScale = scale
            restartCounts()
        }
        // Never under 60: the display would slow the interface down with it.
        vote(if (calm) 0f else maxOf(wanted, FPS).toFloat())
    }

    /** The frames a second the look on show needs for its own motion. */
    private fun pace(): Int {
        var pace = 0L
        ifThere { pace = SceneFigures.read(scene, kind, PACE) }
        return if (pace > 0) pace.toInt() else IDLE_FPS
    }

    /** `OpagentPet`, field for field. A warm phone gets the coarser him. */
    private fun petValues(him: PetInput): FloatArray = floatArrayOf(
        him.state.toFloat(), him.weather.toFloat(), him.hat.toFloat(), him.calm.toFloat(), him.touches.toFloat(),
        him.busy, him.lookX, him.lookY, petPlace.feet, petPlace.tall, if (petPlace.shown) 1f else 0f, if (hot) 1f else 0f,
        him.kind.toFloat(), if (petPlace.roams) 1f else 0f, petPlace.head, him.feel.toFloat(), petPlace.x,
        petPlace.suit,
    ) + FloatArray(TOY) { petPlace.toy.getOrElse(it) { 0f } }

    /** Lets the display itself slow down to the scene. Only when it can without a flicker, which is what two arguments ask. */
    private fun vote(hz: Float) {
        val target = surface ?: return
        if (hz == voted || !target.isValid) return
        target.setFrameRate(hz, Surface.FRAME_RATE_COMPATIBILITY_DEFAULT)
        voted = hz
    }

    /** For the late frames only: the count of the last second goes on through a change of pace. */
    private fun restartCounts() {
        lastNs = 0
        seen = 0
        late = 0
    }

    private fun count(ns: Long) {
        // Late: half a frame or more past its time.
        if (lastNs != 0L && sentFps > 0) {
            val gap = ns - lastNs
            val missed = gap > SECOND_NS * 3 / (2 * sentFps)
            if (missed && kind in lateFrames.indices) lateFrames[kind]++
            ifThere { Scene.counted(missed, (gap / 1000).toInt()) }
        }
        if (secondNs == 0L) {
            secondNs = ns
            secondFrames = 0
        } else {
            secondFrames++
            val passed = ns - secondNs
            if (passed >= SECOND_NS) {
                fps = (secondFrames * SECOND_NS.toDouble() / passed).roundToInt()
                secondNs = ns
                secondFrames = 0
            }
        }
        // Only judged at 60: a display that stays at 60 makes every frame of 120 look late.
        if (lastNs != 0L && sentFps == FPS) {
            seen++
            if (ns - lastNs > LATE_NS) late++
            if (seen == JUDGED_FRAMES) {
                if (late > LATE_ALLOWED && scale > LEAST_SCALE) scale -= SCALE_STEP
                seen = 0
                late = 0
            }
        }
        lastNs = ns
    }

    private fun paintPlain() {
        val target = surface ?: return
        try {
            val canvas = target.lockCanvas(null)
            canvas.drawColor(ground)
            target.unlockCanvasAndPost(canvas)
        } catch (e: RuntimeException) {
            // Still black behind the interface, which is near enough.
            Log.w("OpagentNext", "no plain ground: ${e.javaClass.simpleName}")
        }
    }

    internal companion object {
        /** The interface counts already reported: they are the process's, so this is too. */
        private val toldUi = LongArray(3)

        /** [drew] before the first picture, during a change of kind and once the scene is lost. */
        const val NO_PICTURE = -1
        private const val CROSSING_NS = 950_000_000L
        private const val LONGEST_STEP_NS = 34_000_000L

        const val SEED = 7
        const val START = 0.55f
        const val DRAWN_LIMIT_MS = 500L
        /** For the interface to hear there is no picture and draw its ground: a few frames. */
        const val GROUND_MS = 100L
        const val AWAY_MS = 5 * 60 * 1000L

        const val FPS = 60
        const val FAST_FPS = 120
        const val SECOND_NS = 1_000_000_000L
        const val COVERED_FPS = 30
        const val IDLE_FPS = 30

        /** `OpagentPet.toy`. */
        const val TOY = 12
        /** 60 lasts this long after the last thing told or touched. */
        const val AWAKE_NS = 5 * SECOND_NS / 2
        /** Untouched for this long, the pictures come to a rest; sooner on a low or warm phone. */
        const val REST_NS = 30 * SECOND_NS
        const val REST_LOW_NS = 10 * SECOND_NS
        /** What the minute or a change on show wakes a resting scene for. */
        const val TICK_NS = 2 * SECOND_NS
        const val LOW = 20
        const val LOW_FPS = 30
        /** The library's own pace while it runs down. */
        const val WINDING_FPS = 30
        /** A delayed frame callback lands on the first vsync after it: ask this much early, under a vsync at 120 Hz. */
        const val SLACK_NS = 6_000_000L
        /** m/s² of change over the three axes that says a hand has the phone. */
        const val PICKED_UP = 1.5f
        /** `scene_host_figure`: the look's own pace. */
        const val PACE = 7
        /** 120 lasts this long after the last movement, so a finger that pauses mid-drag doesn't switch the display. */
        const val HOLD_NS = 400_000_000L
        const val PREPARE_AFTER_MS = 2_000L
        const val PREPARE_STEP_MS = 500L
        const val EDGE = 0.01f
        const val STATUS_BAR = 0.06f
        const val COVERS = 0.5f

        const val FIRST_SCALE = 0.75f
        const val LEAST_SCALE = 0.5f
        const val SCALE_STEP = 0.125f

        /**
         * Between the 25 ms of a frame that missed one vsync at 120 Hz and the 22.2 ms that 60 a second can take on time on
         * a 90 Hz display (20.8 at 96 or 48).
         */
        const val LATE_NS = 23_500_000L
        const val JUDGED_FRAMES = 120
        const val LATE_ALLOWED = 18
    }
}
