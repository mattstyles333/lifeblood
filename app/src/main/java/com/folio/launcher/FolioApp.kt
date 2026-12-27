package com.folio.launcher

import com.folio.launcher.handover.Handover
import com.folio.launcher.handover.HandoverSnapshot
import com.folio.launcher.handover.HandoverState
import com.folio.launcher.handover.stopWork
import com.folio.launcher.handover.HandoverRole
import com.folio.launcher.handover.take.TakeEngine
import com.folio.launcher.handover.take.TakeSource
import com.folio.launcher.next.pages.Import
import android.app.Application
import android.content.ComponentCallbacks2
import android.content.Context
import android.os.Handler
import android.os.Looper
import com.folio.launcher.telemetry.DiagnosticsEndpoint
import com.folio.launcher.telemetry.Telemetry
import com.folio.launcher.data.AppRepository
import com.folio.launcher.data.Connectivity
import com.folio.launcher.data.PrefsStore
import com.folio.launcher.data.RingerController
import com.folio.launcher.places.PlaceTracker
import com.folio.launcher.data.SearchPicks
import com.folio.launcher.data.UsageStore
import com.folio.launcher.data.DeviceSignals
import com.folio.launcher.face.Face
import com.folio.launcher.face.FaceLedger
import com.folio.launcher.next.NativeLibraries
import com.folio.launcher.next.StartParts
import com.folio.launcher.data.WallpaperRepository
import com.folio.launcher.health.HealthReader
import com.folio.launcher.hub.HubSync
import com.folio.launcher.hub.ConfigPart
import com.folio.launcher.hub.GymPart
import com.folio.launcher.hub.WeatherPart
import com.folio.launcher.hub.WeatherStore
import com.folio.launcher.hub.HubEventsStore
import com.folio.launcher.gym.GymStore
import com.folio.launcher.feed.FeedStore
import com.folio.launcher.hub.HubConfigStore
import com.folio.launcher.hub.OutboxPart
import com.folio.launcher.hub.OutboxReceipts
import com.folio.launcher.hub.snapshot
import com.folio.launcher.notify.SoundChannels
import com.folio.launcher.phone.AgentChangesStore
import com.folio.launcher.phone.TidbitsStore
import com.folio.launcher.push.PushSetup
import com.folio.launcher.safemode.START_WINDOW_MS
import com.folio.launcher.safemode.StartDecision
import com.folio.launcher.safemode.StartLedger
import com.folio.launcher.update.UpdateController
import androidx.work.Configuration
import java.io.File
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch

class FolioApp : Application(), Configuration.Provider {
    /**
     * WorkManager starts at its first use, not with every process on the main thread (the manifest drops its
     * initialiser): the hub's own thread, or the system's job service. Opagent Next has no WorkManager, and
     * asking for it there fails as it did.
     */
    override val workManagerConfiguration: Configuration
        get() {
            check(!BuildConfig.TRIAL) { "no WorkManager in the trial" }
            return Configuration.Builder().build()
        }

    /** Cached in memory from [StartLedger] + [prefsStore] so telemetry never blocks on DataStore. */
    @Volatile
    private var diagnosticsEnabled: Boolean = true

    /** The endpoint in force (lock-free, never blocks on DataStore). */
    private fun diagnosticsEndpoint(): String? =
        diagnosticsEndpoint(BuildConfig.DIAGNOSTICS_URL) { diagnosticsEnabled }

    private var ledger: StartLedger? = null

    /** For the diagnostics copy a healthy start makes, off the main thread. */
    private val healthyScope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    /**
     * The one healthy timer this process has (rule C'): main looper, owned here so it holds no
     * activity. Every MainActivity.onCreate cancels the pending tick and posts a new one, so
     * "healthy" always means the window after the *latest* arm passed with the process alive.
     */
    private val healthyHandler = Handler(Looper.getMainLooper())
    private val markHealthy = Runnable { declareHealthy() }

    /** True when this process shows the bare home: two starts in a row died before the home was up. */
    var safeMode: Boolean = false
        private set

    /** Classic or Blood outside safe mode, and the count of Blood's deaths; null only if it couldn't be built. */
    internal var face: FaceLedger? = null
        private set

    /** True once [onCreate] has finished; until then the hand-over answers `busy`. */
    @Volatile
    internal var ready = false
        private set

    lateinit var prefsStore: PrefsStore
        private set
    lateinit var usageStore: UsageStore
        private set
    lateinit var searchPicks: SearchPicks
        private set
    internal lateinit var tidbitsStore: TidbitsStore
        private set
    internal lateinit var agentChangesStore: AgentChangesStore
        private set
    internal val healthHistory by lazy {
        com.folio.launcher.health.HealthHistoryRepo(this, com.folio.launcher.health.HealthHistoryReader(this))
    }
    /** Health Connect reader for Settings › Health, the `health` tool and the hub snapshot. */
    internal lateinit var healthReader: HealthReader
        private set
    lateinit var appRepository: AppRepository
        private set
    lateinit var ringer: RingerController
        private set
    lateinit var wallpaper: WallpaperRepository
        private set
    lateinit var signals: DeviceSignals
        private set
    /** The one app-wide view of the default network (brief folio-off-1); the OpenCode poll runs on it. */
    lateinit var connectivity: Connectivity
        private set
    lateinit var updates: UpdateController
        private set
    /** The hub link (Settings › Hub): background sync, connect/disconnect and the Home lines it brings. */
    internal lateinit var hub: HubSync
        private set
    /** Push wake: hub-provided FCM client config, token and last-sent token (never in the APK). */
    internal lateinit var push: PushSetup
        private set
    /** Outbox receipts shared by hub sync and the no-UI approval activity (`hub_receipts.json`). */
    internal lateinit var receipts: OutboxReceipts
        private set
    internal lateinit var hubEvents: HubEventsStore
        private set
    internal lateinit var places: PlaceTracker
        private set
    internal lateinit var hubConfig: HubConfigStore
        private set
    /** This and [feed] read their files when first asked for: no first frame has either. */
    internal val gym: GymStore by lazy { GymStore(this, hubEvents) }
    internal lateinit var weather: WeatherStore
        private set
    internal val feed: FeedStore by lazy { FeedStore(this, hubEvents) }
    internal lateinit var routine: com.folio.launcher.routine.RoutineAlarms
        private set
    /** The scroll limit (Settings › Home and apps); null in the trial and in safe mode. */
    internal var limit: com.folio.launcher.limit.ScrollLimit? = null
        private set
    private lateinit var phoneEventMonitors: com.folio.launcher.hub.PhoneEventMonitors

    internal val hubOrNull: HubSync?
        get() = if (::hub.isInitialized) hub else null

    internal val pushOrNull: PushSetup?
        get() = if (::push.isInitialized) push else null

    internal val routineOrNull: com.folio.launcher.routine.RoutineAlarms?
        get() = if (::routine.isInitialized) routine else null

    internal val placesOrNull: PlaceTracker?
        get() = if (::places.isInitialized) places else null

    /** A restart we ask for ourselves is not a crash. */
    internal fun beforeRestart() {
        face?.leaving()
        if (!safeMode) runCatching { ledger?.markHealthy() }
    }

    override fun attachBaseContext(base: Context) {
        super.attachBaseContext(base)
        running = this
        // Before any provider and onCreate, so the gate is right whoever asks first.
        Handover.attach(this)
    }

    override fun onCreate() {
        super.onCreate()
        // First, before Telemetry and before anything else is constructed or any native library
        // loads: the home's ledger picks the face and claims the deaths that were Blood's, then the
        // start ledger decides normal or bare from the rest (rules A, D). Neither throws; any
        // failure is classic and normal mode.
        val safe = runCatching { StartLedger(this).also { ledger = it } }.getOrNull()
        val judged = runCatching {
            FaceLedger(this).also { face = it }.begin(BuildConfig.VERSION_CODE, safe?.crashMarked() == true)
        }.getOrNull()
        val start = runCatching {
            safe?.begin(
                BuildConfig.VERSION_CODE,
                judged?.claimed.orEmpty(),
                judged?.claimsMark == true,
                judged?.seen,
            )
        }.getOrNull() ?: StartDecision.NORMAL
        diagnosticsEnabled = runCatching { ledger?.diagnostics() }.getOrNull() ?: true
        safeMode = start.bare
        if (!start.bare && !BuildConfig.TRIAL && face?.face == Face.BLOOD) NativeLibraries.preload(this)
        // Still first, so a crash anywhere below is caught. The endpoint is asked on the telemetry
        // thread: none in debug/local builds; in release, off when Settings › Diagnostics is off.
        runCatching { Telemetry.install(this, "folio", BuildConfig.VERSION_NAME) { diagnosticsEndpoint() } }
        // Read before anything starts, safe mode too: a run-out freeze ends here.
        runCatching { Handover.onProcessStart() }
        // Opagent's hand-over copy that outlived its freeze holds keys.
        healthyScope.launch { runCatching { HandoverSnapshot.sweep(this@FolioApp) } }
        // Lifeblood only: a staged import goes in (or a refused one out) before any store below opens.
        val take = if (!BuildConfig.TRIAL && Handover.role == HandoverRole.TAKER) {
            runCatching { TakeEngine(this) }.getOrNull()?.also { runCatching { it.prepare() } }
        } else {
            null
        }
        // The updater runs in both modes (contract 10), so a crashing build can still check and
        // download its fixed release. Installing it from the bare home is the next brief; rules 9
        // and 11 run here, before anything can draw the row.
        updates = UpdateController(this)
        if (!BuildConfig.TRIAL) updates.start()
        // Push wake: initialise Firebase from the hub's runtime values before safe-mode returns, so
        // a push-started process has the default app ready for WakeService. Touches only folio_push.
        runCatching { PushSetup(this).also { push = it }.let { if (!BuildConfig.TRIAL) it.restore() } }
        // Stores no content and reads nothing until used; ready for the approval activity in normal mode.
        receipts = OutboxReceipts(this)
        if (start.bare) {
            // Rule E: bare mode shares nothing with the code that may be crashing. Only telemetry
            // (one event, counts only) and the ringer's restore of the user's own DND policy start,
            // so a crash loop can never leave the phone silenced.
            if (start.enteredBare) {
                runCatching { Telemetry.event("safe_mode.enter", mapOf("failures" to start.count)) }
            }
            runCatching { RingerController(this).start() }
            // A half-done move still finishes: it only talks to Opagent and the hand-over record.
            runCatching { take?.start() }
            ready = true
            return
        }
        prefsStore = PrefsStore(this)
        healthyScope.launch {
            runCatching {
                prefsStore.data.collect { prefs ->
                    diagnosticsEnabled = prefs.diagnostics
                }
            }
        }
        usageStore = UsageStore(this)
        searchPicks = SearchPicks(this)
        healthyScope.launch {
            val migrations = getSharedPreferences("folio_migrations", MODE_PRIVATE)
            if (!migrations.getBoolean("repliesRemoved", false)) {
                runCatching { File(filesDir, "datastore/folio_replies.preferences_pb").delete() }
                migrations.edit().putBoolean("repliesRemoved", true).apply()
            }
        }
        tidbitsStore = TidbitsStore(this)
        agentChangesStore = AgentChangesStore(this)
        healthReader = HealthReader(this)
        appRepository = AppRepository(this)
        ringer = RingerController(this)
        wallpaper = WallpaperRepository(this)
        signals = DeviceSignals(this)
        connectivity = Connectivity(this)
        hubConfig = HubConfigStore(this)
        places = PlaceTracker(this)
        val events = HubEventsStore(this).also { hubEvents = it }
        weather = WeatherStore(this)
        routine = com.folio.launcher.routine.RoutineAlarms(this, healthyScope)
        hub = HubSync(
            this, prefsStore, tidbitsStore, connectivity,
            eventsStore = events,
            clearFeed = { feed.clear() },
            parts = listOf(ConfigPart(hubConfig), OutboxPart(this), GymPart(lazy { gym }), WeatherPart(weather)),
            clearConfig = { hubConfig.clear(); gym.clear(); weather.clear() },
            placeSource = { places.current.value },
            placeChangedAtMs = { places.store.changedAtMs() },
            healthSource = healthReader::snapshot,
            tick = { id, at -> routine.tick(id, atMs = at) },
            push = push,
        )
        // The trial app lives beside Opagent: one of them may act on the hub and the phone, and it isn't the trial.
        // From here on a change back to ACTIVE needs a new process.
        Handover.started()
        if (!BuildConfig.TRIAL) {
            hub.start()
            phoneEventMonitors = com.folio.launcher.hub.PhoneEventMonitors(this)
            phoneEventMonitors.start() // registers activity transitions only while Hub control is on
            runCatching { com.folio.launcher.power.shizuku.ShizukuState.start() }
            healthyScope.launch { SoundChannels.ensure(this@FolioApp) }
            routine.start()
            runCatching { limit = com.folio.launcher.limit.ScrollLimit(this).also { it.start() } }
        }
        // Once per process, never stopped: a MainActivity going away (Back, or one opened from a
        // drawer or the installer) must not take the app list or ringer away from the home one.
        appRepository.start()
        ringer.start()
        if (!BuildConfig.TRIAL) places.start()
        signals.start()
        // Handed over, frozen or going back: repeat the stop, in case a process died half way.
        if (Handover.record()?.state in STOPPED) healthyScope.launch { stopWork(this@FolioApp) }
        take?.let {
            Import.source = TakeSource(this, it)
            it.start()
        }
        ready = true
        StartParts.appMade()
    }

    /**
     * The one place the app gives memory back. Hidden or worse: the icons Compose screens drew again. Blood's home has its
     * own copy and asks for none on the way back; the classic home draws these, so it keeps them. The rest goes by itself:
     * the renderer with its surface, the scene's targets and textures in the scene's own thread, the print with its screens.
     */
    override fun onTrimMemory(level: Int) {
        super.onTrimMemory(level)
        if (level < ComponentCallbacks2.TRIM_MEMORY_UI_HIDDEN || safeMode || !::appRepository.isInitialized) return
        if (BuildConfig.TRIAL || face?.face == Face.BLOOD) appRepository.releaseIcons()
    }

    /** The healthy tick: an activity create has been alive for the start window, in normal mode (rule C'). */
    private fun declareHealthy() {
        runCatching { ledger?.markHealthy() }
        if (safeMode || !::prefsStore.isInitialized) return
        // Settings › Diagnostics, copied into the ledger so bare mode can honour it without reading
        // DataStore (rule E); off the main thread, as the store may have to be opened.
        healthyScope.launch {
            runCatching { ledger?.copyDiagnostics(prefsStore.data.first().diagnostics) }
        }
    }

    /** Keeps the lock-free telemetry flag in step immediately when toggled in Settings. */
    fun setDiagnosticsFlag(enabled: Boolean) {
        diagnosticsEnabled = enabled
    }

    /** Every MainActivity.onCreate re-arms the crash window and restarts the healthy timer (rules B', C'). */
    fun armStart() {
        runCatching { ledger?.arm() }
        // Outside safe mode only MainActivity arms, so it was built: an earlier failure in this process is over.
        runCatching { ledger?.clearFailed() }
        healthyHandler.removeCallbacks(markHealthy)
        healthyHandler.postDelayed(markHealthy, START_WINDOW_MS)
    }

    /**
     * The home could not be built and the bare one stands in ([com.folio.launcher.safemode.StartFactory]). Counted as a
     * failed start, so the second one in a row is safe mode, and the healthy timer stops until a MainActivity is built
     * ([armStart]). No Blood home is open, so the failure is safe mode's and not Blood's alone.
     */
    internal fun homeFailed() {
        healthyHandler.removeCallbacks(markHealthy)
        face?.leaving()
        ledger?.markFailed()
    }

    companion object {
        /** This process's application, for [com.folio.launcher.safemode.StartFactory]. */
        @Volatile
        internal var running: FolioApp? = null
            private set

        private val STOPPED = setOf(HandoverState.FROZEN, HandoverState.HANDED, HandoverState.RETURNING)

        /**
         * Opagent's diagnostics endpoint: the build's default ([builtIn], from release CI; "" in
         * local and debug builds, so off) unless Settings › Diagnostics is off. No override in
         * Opagent; [enabled] is read only when there is a URL.
         */
        fun diagnosticsEndpoint(builtIn: String, enabled: () -> Boolean): String? {
            if (builtIn.isBlank()) return null
            return DiagnosticsEndpoint.effective(enabled = enabled(), override = null, buildDefault = builtIn)
        }
    }
}
