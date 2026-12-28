package com.folio.launcher.next

import android.Manifest
import android.animation.ValueAnimator
import android.annotation.SuppressLint
import android.app.Activity
import android.app.KeyguardManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.os.Process
import android.provider.Settings
import android.text.format.DateFormat
import android.util.Log
import android.view.GestureDetector
import android.view.Gravity
import android.view.HapticFeedbackConstants
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.View
import android.view.accessibility.AccessibilityManager
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import androidx.activity.ComponentActivity
import androidx.activity.addCallback
import androidx.core.graphics.drawable.toDrawable
import androidx.core.view.WindowCompat
import com.folio.launcher.FolioApp
import com.folio.launcher.R
import com.folio.launcher.next.pages.Gym
import com.folio.launcher.places.PlaceState
import com.folio.launcher.quiet.quiet
import com.folio.launcher.safemode.StartLedger as SafeStartLedger
import java.time.LocalDate
import java.time.LocalTime
import java.time.ZoneId
import java.util.Date
import java.util.Locale
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.Job
import kotlinx.coroutines.MainScope
import kotlinx.coroutines.cancelChildren
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.callbackFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.onEach
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import org.bloodlang.ui.BloodView

/**
 * The home that Blood draws over the 3D scene: the view, the scene, the two directions between them and Opagent's services,
 * and the clock. Opagent Next's [HomeActivity], below, and Opagent's `MainActivity` are built on it; each brings its own
 * judge of whether it may show and what happens when it can't. Until [showHome] every callback here does nothing.
 */
open class BloodActivity : ComponentActivity(), Bridge.Home {
    protected val main = Handler(Looper.getMainLooper())
    protected var home: BloodView? = null
        private set
    private var scene: SceneView? = null
    private lateinit var holds: GestureDetector

    private val scope = MainScope()
    private val themes by lazy { ThemeStore(this) { daylight(application as FolioApp) } }
    private val calm = MutableStateFlow(false)
    private val pets by lazy { PetStore(this) }
    private val pet = PetFeed()
    private val hour = MutableStateFlow(12f)
    /** Counts each return to the front, and each look at the clock. */
    private val fronts = MutableStateFlow(0)
    private val looks = MutableStateFlow(0)
    /** The date as the clock last had it, for the season and the day. */
    private val date = MutableStateFlow(LocalDate.now())
    private val ears = Ears(this, ready = { hasWindowFocus() && resumed }) {
        requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), MIC)
    }
    protected var resumed = false
        private set
    protected var bare = false
    private var visible = false

    /** A tapped notice still waiting for the pages. Leaving the screen or a Home press drops it. */
    private var following: Job? = null

    private val away by lazy { Away(this, scope, Services.viewModel(this).state) }

    // Both null without a home.
    private var publisher: Publisher? = null
    private var commands: Commands? = null

    /** Blood is about to be on screen: at [showHome], before its library loads, and at every later start. False: don't load it. */
    protected open fun opened(): Boolean = true

    /** Blood left the screen. */
    protected open fun closed() = Unit

    /** The interface's library can't be loaded. */
    protected open fun failed(why: String) = Unit

    /** This return to the screen should put a frame on it: called before anything that makes one. */
    protected open fun watchDrawn() = Unit

    protected open fun unwatchDrawn() = Unit

    private val changes = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            when (intent.action) {
                Intent.ACTION_SCREEN_OFF -> scene?.onScreen = false
                // The sun may have turned while the screen slept: the look is right before the scene draws again.
                Intent.ACTION_SCREEN_ON -> {
                    tellScene()
                    scene?.onScreen = true
                }
                PowerManager.ACTION_POWER_SAVE_MODE_CHANGED -> tellScene()
                else -> {
                    sendClock()
                    tellScene()
                }
            }
        }
    }

    // Once a second, and only while the numbers line shows. [countNow] starts it, so that there is only one.
    private val count = object : Runnable {
        override fun run() {
            if (home == null || !Bridge.counting()) return
            sendNumbers()
            main.postDelayed(this, SECOND_MS)
        }
    }

    protected fun showHome(withScene: Boolean) {
        StartParts.homeAsked()
        if (!opened()) return
        try {
            NativeLibraries.load()
        } catch (e: LinkageError) {
            failed(e.javaClass.simpleName)
            return
        }
        NativeLibraries.worked(this)
        val view = BloodView(this, BloodView.Blending.SRGB, BloodView.SurfaceMode.TRANSLUCENT)
        view.id = R.id.blood
        home = view
        // Even without the scene its surface stays, plain: the interface's hole in the window needs something behind it.
        val ground = SceneView(this, allowed = withScene)
        scene = ground
        ground.seat(ExtrasStore(application).state.value.voyageView == "seat")
        // Before the first frame, so that neither it nor the scene starts in another theme's colours.
        dress(themes.worn.value)
        holds = GestureDetector(this, object : GestureDetector.SimpleOnGestureListener() {
            override fun onLongPress(e: MotionEvent) = heldAt(e.x, e.y)
        })
        connect(view, ground)
        // The keyboard's own route skips the activity: repeats are stopped there too.
        setContentView(object : FrameLayout(this) {
            override fun dispatchKeyEventPreIme(event: KeyEvent) = swallow(event) || super.dispatchKeyEventPreIme(event)
        }.apply {
            // Heard on the way to the view, which still takes them.
            setOnApplyWindowInsetsListener { parent, insets ->
                commands?.keys?.insets(insets)
                parent.onApplyWindowInsets(insets)
            }
            setWindowInsetsAnimationCallback(commands?.keys?.animation)
            addView(ground)
            addView(view)
        })
        drawsHere = true
    }

    /** Whether Android accessibility is on, with or without touch exploration, now and as it changes. */
    private fun explored() = callbackFlow {
        val manager = getSystemService(AccessibilityManager::class.java)
        val listener = AccessibilityManager.AccessibilityStateChangeListener { trySend(it) }
        manager.addAccessibilityStateChangeListener(listener)
        trySend(manager.isEnabled)
        awaitClose { manager.removeAccessibilityStateChangeListener(listener) }
    }

    /** Joins the interface to Opagent's services, both ways. */
    @OptIn(ExperimentalCoroutinesApi::class)
    private fun connect(view: BloodView, ground: SceneView) {
        val model = Services.viewModel(this)
        val tokens = AskTokens(model::mintAskToken)
        // Collected on the main thread, where [PetFeed] lives; the publisher reads the result from its own.
        val petSlice = MutableStateFlow(PetSlice(false, "", ""))
        val app = application as FolioApp
        // The hour is in it so that the sun is put away soon after sunset with no new sync.
        val weather = combine(app.weather.state, app.places.states, hour) { sky, place, _ ->
            petWeather(sky, place, System.currentTimeMillis())
        }
        val look = combine(
            combine(themes.worn, model.state, ::Pair), calm, hour, ground.alive, weather,
        ) { (worn, state), calm, hour, alive, outside ->
            LookSlice(worn.theme.wire, worn.chosen, state.motionSpeed.scale, calm, hour, alive, outside, worn.sky, worn.day)
        }.combine(explored()) { slice, explored -> slice.copy(explored = explored) }
            .combine(ground.drawn) { slice, kind -> slice.copy(drawn = Theme.of(slice.theme).scene == kind) }
            // Home's composition and the scene change view together.
            .combine(ExtrasStore(app).state.map { it.voyageView == "seat" }.onEach(ground::seat)) { slice, seat -> slice.copy(seat = seat) }
        scope.launch {
            ExtrasStore(app).state.map { it.moving }.distinctUntilChanged().collect(ground::moving)
        }
        // Read only while there is a pet to say it.
        val around = pets.pet.map { it != Pet.OFF }.distinctUntilChanged().flatMapLatest { on ->
            if (on) combine(app.weather.state, app.places.states, ::Pair) else flowOf(null to PlaceState.Unknown)
        }
        // Health is read for him only as Home comes to the front, and only when the last read is old.
        val healthKnown = MutableStateFlow(false)
        scope.launch {
            combine(pets.pet.map { it != Pet.OFF }.distinctUntilChanged(), fronts) { on, _ -> on }.collect { on ->
                if (!on || !resumed || !withContext(Dispatchers.IO) { app.healthReader.available() }) return@collect
                val zone = ZoneId.systemDefault()
                val sinceMidnight = System.currentTimeMillis() - LocalDate.now(zone).atStartOfDay(zone).toInstant().toEpochMilli()
                if (app.healthHistory.refresh(maxAgeMs = minOf(HEALTH_OLD_MS, sinceMidnight))) healthKnown.value = true
            }
        }
        val day = pets.pet.map { it != Pet.OFF }.distinctUntilChanged().flatMapLatest { on ->
            if (!on) return@flatMapLatest flowOf(PetDay() to "")
            combine(app.healthHistory.history, healthKnown, looks) { history, known, _ ->
                val gives = history?.granted.orEmpty().any { it == "steps" || it == "sleep" || it == "exercise" }
                val health = if (gives) "ok" else if (known) "connect" else ""
                petDay(history, app.limit?.standing(), System.currentTimeMillis(), ZoneId.systemDefault()) to health
            }
        }
        // The suit: on as soon as enough agents work at once, off only once they have been fewer for a while.
        val suit = MutableStateFlow(false)
        scope.launch {
            combine(model.state, ExtrasStore(app).state) { state, extras ->
                if ("mech" in Extras.READY && extras.mech) agentsAtWork(state) >= extras.mechAt else null
            }.distinctUntilChanged().collectLatest { on ->
                if (on == false) delay(SUIT_HOLD_MS) // switched off (null) takes it off at once
                suit.value = on == true
            }
        }
        scope.launch {
            // With an ask open the beads of "while you were away" hold him in his still wave, the red one at his hand.
            val held = combine(calm, away.slice) { still, beads -> still || (beads.on && beads.asks > 0) }
            val mood = combine(model.state, held, hour) { state, still, at -> Triple(state, still, at) }
            combine(pets.pet, mood, around, day, suit) { chosen, (state, still, at), (weather, place), (his, health), worn ->
                // The hour moves each quarter, so the sun is put away soon after sunset with no new sync.
                val dress = petWeather(weather, place, System.currentTimeMillis())
                pet.update(chosen, petMood(state, at), still, petAround(weather, place), dress, his, health, worn)
            }.collect { petSlice.value = it }
        }
        val beads = Slice(Bridge.AWAY, away.slice) { wireJson.encodeToString(it).toByteArray() }
        val sender = Publisher(scope, slices(model, look, petSlice, ears, tokens) + beads, view::postEvent)
        publisher = sender
        commands = Commands(this, view, model, scope, themes, pets, pet, ears, tokens, ::countNow, away::seen) { code, data ->
            view.postEvent(code, data)
        }
        Bridge.home = this
        view.addOnAttachStateChangeListener(object : View.OnAttachStateChangeListener {
            // The view starts its own thread as it is attached, with nothing in it. Posted, so that the thread is there.
            override fun onViewAttachedToWindow(v: View) {
                v.post {
                    if (publisher !== sender) return@post
                    tokens.forget()
                    if (visible) sender.again()
                }
            }

            override fun onViewDetachedFromWindow(v: View) = sender.stop()
        })
        scope.launch { themes.worn.collect(::dress) }
        scope.launch {
            ground.drawn.first { it != SceneLoop.NO_PICTURE }
            StartParts.firstScene()
        }
        // The lock screen's picture follows the look, set only with Home in front (and as the screen goes off).
        val lock = LockLook.of(app)
        scope.launch {
            combine(themes.worn, pets.pet, ExtrasStore(app).state, fronts, looks) { worn, pet, _, _, _ -> worn to pet }
                .collect { (worn, pet) -> if (resumed) lock.look(worn, pet) }
        }
        // Weather and music change the whole scene, with a pet or without.
        scope.launch {
            combine(
                combine(app.weather.state, app.places.states, hour) { sky, place, _ -> sky to place },
                app.signals.musicPlaying, app.signals.musicColour, ExtrasStore(app).state,
            ) { (sky, place), playing, colour, extras ->
                ambienceOf(sky, place, System.currentTimeMillis(), playing, colour, extras)
            }.distinctUntilChanged { a, b -> a.contentEquals(b) }.collect(ground::ambience)
        }
        // The scene draws him from here on.
        pet.toScene = ground::pet
        scope.launch {
            Gym.restOver.collect {
                if (resumed && !quiet(this@BloodActivity) && !Feel.of(this@BloodActivity).play(Moment.HOLD, message = true)) {
                    view.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS)
                }
            }
        }
        scope.launch { model.state.map(::agentsWorking).distinctUntilChanged().collect(ground::agents) }
        // The season and the day, looked at again on each return to the front and when the clock's date changes.
        scope.launch {
            combine(ExtrasStore(app).state, fronts, date) { extras, _, today -> extras to today }.collect { (extras, today) ->
                if ("seasons" !in Extras.READY) return@collect
                val birthday = extras.birthdays && withContext(Dispatchers.IO) { Season.birthday(app, today) }
                ground.year(Season.word(today, extras.seasons, extras.specialDays, birthday))
            }
        }
        scope.launch {
            model.state.map { it.needsDndAccess }.distinctUntilChanged().collect { if (it) model.consumeDndRequest() }
        }
    }

    /**
     * The scene, the window behind it, the bar icons and the next start's splash, all in [worn]'s colours. The window
     * keeps them under sheets and the keyboard, and has them again when another activity leaves.
     */
    private fun dress(worn: Worn) {
        val (theme, _, day) = worn
        Feel.of(this).look = theme.wire
        scene?.show(theme, day)
        // Every ground is dark, so the bars' icons are light by day too.
        home?.setDarkStatusBarIcons(false)
        WindowCompat.getInsetsController(window, window.decorView).apply {
            isAppearanceLightStatusBars = false
            isAppearanceLightNavigationBars = false
        }
        window.setBackgroundDrawable(theme.ground(day).toDrawable())
        splashScreen.setSplashScreenTheme(theme.splash(worn.auto))
    }

    /**
     * A notice was tapped: [page] is a page to show, [action] a line action when [acts]. It waits for the pages to be read
     * and sent, since before that the interface knows no page but home; a new interface has none of them. [done] runs once it
     * has acted or been dropped, not when the process dies first.
     */
    protected fun follow(page: String?, action: String?, acts: Boolean, done: () -> Unit) {
        val sender = publisher ?: return
        following?.cancel()
        following = scope.launch {
            withTimeoutOrNull(FOLLOW_LIMIT_MS) {
                Services.viewModel(this@BloodActivity).state.first { it.pageLayoutReady }
                sender.holds(Bridge.PAGES)
            }
            commands?.notice(page, action, acts)
        }.apply { invokeOnCompletion { done() } }
    }

    /** As [follow]: a recreated view takes no route until it has the pages. */
    private fun openAskedSettings() {
        val group = settingsAsked ?: return
        val sender = publisher ?: run {
            settingsAsked = null
            return
        }
        following?.cancel()
        following = scope.launch {
            withTimeoutOrNull(FOLLOW_LIMIT_MS) {
                Services.viewModel(this@BloodActivity).state.first { it.pageLayoutReady }
                sender.holds(Bridge.PAGES)
            }
            commands?.route("settings", reset = true, group = group)
        }.apply { invokeOnCompletion { settingsAsked = null } }
    }

    /** From [Bridge.command], on the main thread. */
    override fun command(json: ByteArray) {
        commands?.run(json)
    }

    override fun panels(values: FloatArray) {
        scene?.panels(values)
    }

    /** Takes the home down for good: nothing is sent or heard after this. */
    protected fun dropHome() {
        main.removeCallbacks(count)
        disconnect()
        home = null
        scene = null
    }

    private fun disconnect() {
        publisher?.stop()
        publisher = null
        commands = null
        ears.cancel()
        if (Bridge.home === this) Bridge.home = null
        scope.coroutineContext.cancelChildren()
        if (!bare) Services.stopped(this)
    }

    override fun onStart() {
        super.onStart()
        visible = true
        if (home == null) return
        opened()
        Services.started(this)
        Bridge.home = this
        // Not attached yet at the first start: attaching starts it then.
        if (home?.isAttachedToWindow == true) publisher?.start()
        val filter = IntentFilter().apply {
            addAction(Intent.ACTION_TIME_TICK)
            addAction(Intent.ACTION_TIME_CHANGED)
            addAction(Intent.ACTION_TIMEZONE_CHANGED)
            addAction(Intent.ACTION_LOCALE_CHANGED)
            addAction(Intent.ACTION_SCREEN_OFF)
            addAction(Intent.ACTION_SCREEN_ON)
            addAction(PowerManager.ACTION_POWER_SAVE_MODE_CHANGED)
        }
        registerReceiver(changes, filter)
        tellScene()
        scene?.onScreen = getSystemService(PowerManager::class.java).isInteractive
        countNow()
    }

    override fun onResume() {
        super.onResume()
        resumed = true
        fronts.value++
        commands?.let {
            it.resumed()
            ears.look()
            Services.viewModel(this).refreshSystemState()
        }
        openAskedSettings()
        lookAway(hasWindowFocus())
        // The time's event presents a frame even when nothing changed or "Show clock" is off (Model.read), so this
        // return to the screen can be checked.
        watchDrawn()
        sayTime()
    }

    /** View.post waits until the view is attached: before that it takes no events. */
    protected fun sayTime() {
        home?.post(::sendClock)
    }

    /** Takes over the home's place as the one Blood talks to, when another instance of it has gone. */
    protected fun takeBridge() {
        if (home != null) Bridge.home = this
    }

    override fun onPause() {
        resumed = false
        commands?.paused()
        unwatchDrawn()
        ears.cancel()
        super.onPause()
    }

    override fun onStop() {
        super.onStop()
        visible = false
        StartParts.send(leaving = true)
        following?.cancel()
        if (home != null) away.left()
        commands?.away()
        publisher?.stop()
        commands?.stopped()
        home?.postEvent(Bridge.STOPPED, ByteArray(0))
        if (home != null) Services.stopped(this)
        scene?.onScreen = false
        main.removeCallbacks(count)
        numbersRun++
        closed()
        runCatching { unregisterReceiver(changes) }
    }

    /** Home was pressed while this is the home: everything closes. */
    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        following?.cancel()
        ears.cancel()
        commands?.let {
            Services.viewModel(this).closePeek()
            it.route("home", reset = true)
        }
    }

    // Lint takes ComponentActivity's own marking for a restriction on every subclass.
    @SuppressLint("RestrictedApi")
    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        return swallow(event) || super.dispatchKeyEvent(event)
    }

    private fun swallow(event: KeyEvent) = home != null &&
        com.folio.launcher.next.pages.swallowKey(event, currentFocus?.onCheckIsTextEditor() == true)

    override fun onDestroy() {
        commands?.destroyed()
        disconnect()
        super.onDestroy()
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (home == null) return
        if (requestCode == MIC && grantResults.isNotEmpty()) {
            ears.answered(grantResults[0] == PackageManager.PERMISSION_GRANTED)
        } else if (requestCode != MIC) {
            val any = grantResults.any { it == PackageManager.PERMISSION_GRANTED }
            commands?.answered(requestCode, any, permissions, grantResults)
        }
    }

    /** Health Connect below Android 14 asks on a screen of its own. */
    @Deprecated("A plain Activity has no result registry")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        @Suppress("DEPRECATION")
        super.onActivityResult(requestCode, resultCode, data)
        if (home == null) return
        commands?.answered(requestCode, resultCode == RESULT_OK)
    }

    /** "Remove animations" can change in quick settings, over this window, and nothing is broadcast. */
    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (home == null) return
        if (hasFocus) tellScene()
        lookAway(hasFocus)
        away.focus(hasFocus)
        commands?.keys?.windowFocus(hasFocus)
        // The permission's own dialog takes focus before the mic is on, so this only stops one that is.
        if (!hasFocus) ears.off()
        // The notification shade and dialogs take focus without stopping this: an open question ends with it.
        if (!hasFocus) commands?.away()
        if (!hasFocus) com.folio.launcher.next.pages.forgetKeys()
    }

    override fun dispatchTouchEvent(event: MotionEvent): Boolean {
        if (home != null) {
            scene?.watch(event)
            holds.onTouchEvent(event)
            com.folio.launcher.next.pages.seeTouch(this, event) { home?.postEvent(Bridge.SLIP, ByteArray(0)) }
        }
        val taken = super.dispatchTouchEvent(event)
        // Once the finger is up and has been delivered, so that a press on the beads' own words still finds them.
        if (home != null && event.actionMasked == MotionEvent.ACTION_UP) away.end()
        return taken
    }

    /** Home with the focus on an unlocked phone: a look, for "while you were away". */
    private fun lookAway(focused: Boolean) {
        // Safe mode and the plain page have no home, and must not build the ViewModel `away` reads.
        if (home != null && focused && resumed && !getSystemService(KeyguardManager::class.java).isKeyguardLocked) away.look()
    }

    /** Blood knows what was held: if that turns the numbers line on or off, it says so with a command. */
    private fun heldAt(x: Float, y: Float) {
        home?.postEvent(Bridge.HOLD, Bridge.hold(x, y, resources.displayMetrics.density))
    }

    /** Which run of the numbers line a number was asked in: one that comes after it has ended is dropped. */
    private var numbersRun = 0

    /** A line at once and then each second while the numbers line shows; nothing while it doesn't. */
    private fun countNow() {
        main.removeCallbacks(count)
        numbersRun++
        if (visible) main.post(count)
    }

    private fun sendNumbers() {
        val view = home ?: return
        val run = numbersRun
        scene?.numbers {
            main.post { if (run == numbersRun) view.postEvent(Bridge.NUMBERS, (line(it) + " · " + themes.worn.value.theme.title + ": " + smoothness() + it.memory).toByteArray()) }
        }
    }

    private fun line(now: SceneNumbers): String = when (now.state) {
        SceneNumbers.State.OFF -> getString(R.string.scene_off)
        SceneNumbers.State.LOST -> getString(R.string.scene_lost)
        SceneNumbers.State.MEASURING -> getString(R.string.scene_measuring)
        SceneNumbers.State.WAITING -> getString(R.string.scene_waiting)
        SceneNumbers.State.STILL -> getString(R.string.scene_still, now.width, now.height)
        SceneNumbers.State.RUNNING -> getString(R.string.scene_running, now.fps, now.width, now.height)
    }

    private fun tellScene() {
        val still = getSystemService(PowerManager::class.java).isPowerSaveMode || !ValueAnimator.areAnimatorsEnabled()
        calm.value = still
        // "Day and night" changes over here, on the minute's tick and on every return.
        themes.look()
        val day = LocalTime.now().toSecondOfDay() / DAY_SECONDS
        // Past midnight, or after the date or zone is changed.
        date.value = LocalDate.now()
        // To the quarter hour: the colours move no faster, and the slice is not sent for less.
        hour.value = (day * 96).toInt() / 4f
        scene?.set(day, still)
    }

    private fun sendClock() {
        looks.value++
        val now = Date()
        val time = DateFormat.format(if (DateFormat.is24HourFormat(this)) "HH:mm" else "h:mm", now)
        val day = DateFormat.format(DateFormat.getBestDateTimePattern(Locale.getDefault(), "EEEEdMMMM"), now)
        home?.postEvent(Bridge.CLOCK, Bridge.clock("$time", "$day"))
        // The scene and Land follow the hour, minute by minute.
        tellScene()
    }

    companion object {
        /**
         * A Compose screen closed itself for Settings: the home under it shows them as it comes back. The group's
         * wire name, "" for the top, null when not asked.
         */
        internal var settingsAsked: String? = null

        /** This process has shown the Blood home, so [ClassicActivity] may stand on it. */
        internal var drawsHere = false
            private set

        private const val SECOND_MS = 1_000L
        private const val FOLLOW_LIMIT_MS = 5_000L
        private const val MIC = 1
        private const val DAY_SECONDS = 86_400f
    }
}

/** Opagent Next's home. If Blood can't run, a plain page with a way out. */
class HomeActivity : BloodActivity() {
    private lateinit var ledger: StartLedger

    // A renderer that fails without crashing leaves an empty screen, so ask whether anything was drawn.
    private val checkDrawn = Runnable { if (home != null && Bridge.drawn() == 0) showPlain("nothing drawn") }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // BloodView keeps clear of the bars itself.
        window.setDecorFitsSystemWindows(false)
        // There is nowhere to go back to from home.
        onBackPressedDispatcher.addCallback(this) {}
        ledger = StartLedger(this)
        val app = application as FolioApp
        if (app.safeMode) {
            // Opagent's services died twice before any activity came up, and were not built this time.
            bare = true
            showPlain("services died")
            return
        }
        // While this ledger still has something to leave out, it alone counts, or Opagent's would give up first. A death
        // on the plain page is the services' own: Opagent's ledger counts that one, and the next start goes without them.
        val start = ledger.next()
        if (start != StartLedger.Start.PLAIN) SafeStartLedger(this).markHealthy()
        when (start) {
            StartLedger.Start.FULL -> showHome(withScene = true)
            StartLedger.Start.NO_SCENE -> showHome(withScene = false)
            StartLedger.Start.PLAIN -> showPlain("died again")
        }
    }

    override fun opened(): Boolean {
        ledger.open()
        return true
    }

    override fun closed() = ledger.close()

    override fun failed(why: String) = showPlain(why)

    override fun watchDrawn() {
        if (home != null) Bridge.drawn()
        main.postDelayed(checkDrawn, DRAW_LIMIT_MS)
    }

    override fun unwatchDrawn() = main.removeCallbacks(checkDrawn)

    private fun showPlain(why: String) {
        Log.w("OpagentNext", "plain home: $why")
        main.removeCallbacks(checkDrawn)
        dropHome()
        ledger.close()
        val page = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
        }
        page.addView(TextView(this).apply {
            setText(R.string.plain_reason)
            textSize = 17f
            gravity = Gravity.CENTER
        })
        page.addView(Button(this).apply {
            setText(R.string.plain_choose_home)
            setOnClickListener { startActivity(Intent(Settings.ACTION_HOME_SETTINGS)) }
        })
        page.addView(Button(this).apply {
            setText(R.string.plain_retry)
            setOnClickListener {
                ledger.forget()
                if (!bare) {
                    recreate()
                } else if (SafeStartLedger(this@HomeActivity).tryNormal()) {
                    // The services are built as the process starts, so only a new one can try them again.
                    Process.killProcess(Process.myPid())
                }
            }
        })
        setContentView(page)
    }

    private companion object {
        const val DRAW_LIMIT_MS = 5_000L
    }
}
