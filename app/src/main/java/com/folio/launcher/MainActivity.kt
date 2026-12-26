package com.folio.launcher

import android.app.KeyguardManager
import android.content.Intent
import android.content.pm.ActivityInfo
import android.content.pm.PackageManager
import android.content.res.Resources
import android.os.Build
import android.os.Bundle
import android.os.PowerManager
import android.os.Process
import android.os.SystemClock
import android.provider.Settings
import android.view.SurfaceView
import android.view.WindowManager
import android.widget.Toast
import androidx.activity.SystemBarStyle
import androidx.activity.addCallback
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.core.tween
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.core.view.WindowCompat
import androidx.core.net.toUri
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.navigation.NavController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import com.folio.launcher.handover.HandoverBanner
import com.folio.launcher.telemetry.Telemetry
import com.folio.launcher.data.HomeLine
import com.folio.launcher.data.PrintController
import com.folio.launcher.data.RingerController
import com.folio.launcher.face.DRAW_DEADLINE_MS
import com.folio.launcher.face.Face
import com.folio.launcher.face.FaceWatch
import com.folio.launcher.face.HOME_DEADLINE_MS
import com.folio.launcher.face.LASTED_MS
import com.folio.launcher.next.BloodActivity
import com.folio.launcher.next.Services
import com.folio.launcher.home.HomePage
import com.folio.launcher.home.HomeScreen
import com.folio.launcher.notify.LineActions
import com.folio.launcher.notify.NoticeOnce
import com.folio.launcher.onboarding.AccessScreen
import com.folio.launcher.phone.ScreenSource
import com.folio.launcher.safemode.SafeModeHome
import com.folio.launcher.settings.SettingsScreen
import com.folio.launcher.ui.FolioTheme
import com.folio.launcher.update.AfterUpdateReceiver
import com.folio.launcher.update.HomeInFront
import java.lang.ref.WeakReference
import com.folio.launcher.routine.RoutineDay
import java.time.Instant
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.collectLatest

class MainActivity : BloodActivity() {
    /** Classic Home's state owner. A Blood home takes [Services]' instead, and never touches this one. */
    private val viewModel: HomeViewModel by viewModels()

    /** This instance draws the Blood home. Never true for Classic or bare: everything of [BloodActivity]'s then does nothing. */
    private var blood = false

    /** Home was pressed on this home, or to come back to it: a frame must follow. */
    private var homePressed = false

    /** The window lost focus and has not had it back: something of the system's is over it. */
    @Volatile
    private var covered = false

    private val watch = FaceWatch(
        ledger = { (application as FolioApp).face },
        away = { covered || !isInteractive() || getSystemService(KeyguardManager::class.java)?.isKeyguardLocked == true },
        front = { resumed && hasWindowFocus() },
        surface = { home?.let { view -> (0 until view.childCount).firstNotNullOfOrNull { view.getChildAt(it) as? SurfaceView } } },
    )

    /** Blood has been visible long enough to count as one that works. */
    private val lasted = Runnable { (application as FolioApp).face?.lasted(this) }

    /** When the Home role was last asked for (elapsedRealtime). */
    private var roleAskedAt = 0L

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT),
        )
        super.onCreate(savedInstanceState)
        WindowCompat.setDecorFitsSystemWindows(window, false)
        WindowCompat.getInsetsController(window, window.decorView).apply {
            isAppearanceLightStatusBars = false
            isAppearanceLightNavigationBars = false
        }
        requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_PORTRAIT
        if (Build.VERSION.SDK_INT >= 31) {
            window.attributes = window.attributes.apply { preferredRefreshRate = 120f }
        }
        // Back on the idle print stays there, as on any home screen (unhandled, the system finishes
        // Opagent). Added before setContent, so the sheet, search, Ask and Settings handlers come first.
        onBackPressedDispatcher.addCallback {}

        // Rules B' and C': every activity create re-arms the crash window and restarts the one
        // healthy timer the process owns (FolioApp holds it, so it outlives and holds no activity,
        // and the countdown is not cancelled on stop: living on in the background is a healthy start).
        val app = application as FolioApp
        // Bare mode: two starts in a row died before the home was up.
        bare = app.safeMode
        app.armStart()

        // The after-update repair's instance is an ordinary task (an app can't make a Home one).
        // Decided once, at this create: the extra on the launching intent, the receiver's one-shot
        // flag (consumed here), and no saved state — a re-create from the recorded intent is an
        // ordinary instance. The repair instance then lives like any MainActivity until a proper
        // one is created, which retires it below.
        val repairPending = AfterUpdateReceiver.consumeRepairPending()
        val repair = intent?.getBooleanExtra(AfterUpdateReceiver.EXTRA_AFTER_UPDATE, false) == true &&
            savedInstanceState == null &&
            repairPending
        if (repair) {
            // Never two: a second repair start replaces the first.
            runCatching { repairInstance?.get()?.finishAndRemoveTask() }
            repairInstance = WeakReference(this)
        } else {
            // A proper home instance exists now: the repair one has done its job.
            runCatching { repairInstance?.get()?.finishAndRemoveTask() }
            repairInstance = null
        }

        // Classic and safe mode are dark: a Blood home's splash must not stay with them. `showBlood` sets its own.
        if (bare) splashScreen.setSplashScreenTheme(Resources.ID_NULL)

        // Rule E: in bare mode the normal tree is never composed and the ViewModel is never touched.
        if (bare) {
            setContent { FolioTheme { SafeModeHome() } }
            return
        }

        // A restored or recents launch brings the intent the activity was first started with: its notice has acted.
        NoticeOnce.admit(
            this, intent,
            relaunch = savedInstanceState != null || intent.flags and Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY != 0,
        )

        // Outside bare mode: the face this process was given, before anything native is loaded.
        if (app.face?.face == Face.BLOOD && !classicForProcess) {
            if (showBlood()) {
                readNotice(intent)
                return
            }
            // A second instance of a process that already runs Blood can't be Classic: that is a second state owner.
            if (BloodActivity.drawsHere) app.face?.restart()
            classicForProcess = true
        }

        splashScreen.setSplashScreenTheme(Resources.ID_NULL)
        setContent {
            FolioTheme {
                val state by viewModel.state.collectAsStateWithLifecycle()
                val searchHint by viewModel.searchHint.collectAsStateWithLifecycle()
                val searchPicks by viewModel.searchPicks.collectAsStateWithLifecycle()
                val updatePanel by app.updates.panel.collectAsStateWithLifecycle()
                val hubStatus by app.hub.status.collectAsStateWithLifecycle()
                val nav = rememberNavController()
                var requestedPage by remember { mutableStateOf<String?>(null) }
                var idleEpoch by remember { mutableIntStateOf(0) }
                var passPage by remember { mutableStateOf(false) }
                val backStack by nav.currentBackStackEntryAsState()
                val screenLabel = when {
                    backStack?.destination?.route == "settings?start={start}" -> "settings"
                    state.onboarding != null -> "onboarding"
                    state.peek != null -> "docket"
                    passPage -> "home_pass"
                    else -> "home_print"
                }
                LaunchedEffect(screenLabel) {
                    ScreenSource.setLabel(this@MainActivity, screenLabel)
                }


                fun openPageAction(page: String) {
                    requestedPage = page
                    idleEpoch++
                }
                fun openHomeAction() {
                    nav.popToHome()
                    requestedPage = "home"
                    idleEpoch++
                }
                fun openAppAction(pkg: String) {
                    viewModel.state.value.apps.firstOrNull { it.packageName == pkg }?.let { viewModel.launch(it) }
                }
                fun openSessionAction(id: String) {
                    val now = viewModel.state.value
                    val sessions = now.openCodeSessions +
                        now.sessionGroups.waiting + now.sessionGroups.running + now.sessionGroups.finished
                    sessions.firstOrNull { it.openId == id || it.rootId == id }?.let {
                        viewModel.reportsDrawnLines()
                        viewModel.openPeek(it)
                    }
                }
                // A line tap is already home: null/talk does nothing and a check: line is ticked by
                // the tap recording, so only the action itself runs. A notification tap can open any
                // action, check: goes to Day without ticking, and talk or none goes Home.
                val lineActions = LineActions(
                    context = this@MainActivity,
                    openPage = { wire ->
                        val layout = viewModel.state.value.pageLayout
                        val page = HomePage.fromWire(wire)
                        if (page != null && layout.indexOf(page) >= 0) openPageAction(wire)
                    },
                    openHome = {},
                    openApp = { openAppAction(it) },
                    openSession = { openSessionAction(it) },
                    onCheck = {},
                )
                val noticeActions = LineActions(
                    context = this@MainActivity,
                    openPage = { openPageAction(it) },
                    openHome = { openHomeAction() },
                    openApp = { openAppAction(it) },
                    openSession = { openSessionAction(it) },
                    onCheck = { openPageAction("day") },
                )

                LaunchedEffect(Unit) {
                    fun routeHome() {
                        val hasHubAction = intent.hasExtra("hub_action")
                        val hubAction = intent.getStringExtra("hub_action")
                        intent.removeExtra("hub_action")
                        requestedPage = intent.getStringExtra("open_page") ?: intent.action
                            ?.takeIf { it.startsWith("open_page:") }?.removePrefix("open_page:")
                        intent.removeExtra("open_page")
                        if (intent.action?.startsWith("open_page:") == true) intent.action = null
                        // An open_session: action opens its docket, which the idle reset would close.
                        if (hubAction?.startsWith("open_session:") != true) idleEpoch++
                        if (hasHubAction) noticeActions.perform(hubAction)
                        NoticeOnce.use(this@MainActivity, intent)
                    }
                    if (intent.hasExtra("open_page") || intent.action?.startsWith("open_page:") == true ||
                        intent.hasExtra("hub_action")
                    ) {
                        nav.popToHome()
                        routeHome()
                    }
                    nav.followIdle(idleTick = viewModel.idleTick) { routeHome() }
                }

                val pickPhoto = rememberLauncherForActivityResult(
                    ActivityResultContracts.PickVisualMedia(),
                ) { uri -> uri?.let { viewModel.setWallpaper(it) } }

                // Your photos: copied in at once, so nothing waits on the picker's grant.
                val pickPhotos = rememberLauncherForActivityResult(
                    ActivityResultContracts.PickMultipleVisualMedia(PrintController.ROLL_MAX),
                ) { uris -> if (uris.isNotEmpty()) viewModel.setPhotos(uris) }

                val roleLauncher = rememberLauncherForActivityResult(
                    ActivityResultContracts.StartActivityForResult(),
                ) {
                    viewModel.refreshSystemState()
                    val elapsed = SystemClock.elapsedRealtime() - roleAskedAt
                    if (roleRefusedWithoutAsking(RingerController.isDefaultHome(this@MainActivity), elapsed)) {
                        openHomeSettings()
                    }
                }

                val accessLauncher = rememberLauncherForActivityResult(
                    ActivityResultContracts.StartActivityForResult(),
                ) { viewModel.onAccessReturned() }

                // Phone tools: Android permissions a tool's switch needs. A denial Android will no
                // longer ask about is remembered so the row opens App info instead of re-asking.
                var phonePermissionsDeniedForGood by remember { mutableStateOf(emptySet<String>()) }
                val phonePermissionLauncher = rememberLauncherForActivityResult(
                    ActivityResultContracts.RequestMultiplePermissions(),
                ) { result ->
                    viewModel.refreshPhonePermissions()
                    val next = phonePermissionsDeniedForGood.toMutableSet()
                    val denied = HashSet<String>()
                    for ((permission, granted) in result) {
                        if (granted) {
                            next.remove(permission)
                        } else {
                            denied.add(permission)
                            if (!shouldShowRequestPermissionRationale(permission)) next.add(permission)
                        }
                    }
                    phonePermissionsDeniedForGood = next
                    // A tool whose permission was refused goes back off: it is staged on only while
                    // its permissions are granted (a system revocation still leaves it off in state
                    // until the coordinator sees the grants again).
                    if (denied.isNotEmpty()) {
                        for (tool in state.phoneTools.tools) {
                            if (tool.on && tool.needs.any { it in denied }) {
                                viewModel.setPhoneTool(tool.name, false)
                            }
                        }
                    }
                }
                // A permission granted on the App info page: forget any old "denied for good".
                LaunchedEffect(state.phoneTools) {
                    if (phonePermissionsDeniedForGood.any { checkSelfPermission(it) == PackageManager.PERMISSION_GRANTED }) {
                        phonePermissionsDeniedForGood = phonePermissionsDeniedForGood
                            .filterTo(HashSet()) { checkSelfPermission(it) != PackageManager.PERMISSION_GRANTED }
                    }
                }

                LaunchedEffect(Unit) {
                    viewModel.accessRequests.collect { screen ->
                        accessLauncher.launch(Intent(screen.settingsAction()))
                    }
                }

                LaunchedEffect(state.needsDndAccess) {
                    if (state.needsDndAccess) viewModel.consumeDndRequest()
                }

                fun openPhotoPicker() {
                    pickPhoto.launch(
                        PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly),
                    )
                }

                // Numbered as they're picked, where the picker can: the roll goes round in that order.
                fun openPhotosPicker() {
                    pickPhotos.launch(
                        PickVisualMediaRequest(
                            ActivityResultContracts.PickVisualMedia.ImageOnly,
                            isOrderedSelection = true,
                        ),
                    )
                }

                fun openHomeRole() {
                    roleAskedAt = SystemClock.elapsedRealtime()
                    roleLauncher.launch(RingerController.roleIntent(this@MainActivity))
                }

                // One home line's tap: record it, then carry out its action. Line text and action
                // are content and never logged; a missing app or docket simply does nothing.
                fun tapHomeLine(line: HomeLine) {
                    viewModel.tapHomeLine(line.id)
                    val action = line.action ?: return
                    lineActions.perform(action)
                }

                NavHost(
                    navController = nav,
                    startDestination = "home",
                    modifier = Modifier.fillMaxSize(),
                    enterTransition = { fadeIn(tween(220)) },
                    exitTransition = { fadeOut(tween(180)) },
                ) {
                    composable("home") {
                        Box {
                            HomeScreen(
                                state = state,
                                idleEpoch = idleEpoch,
                                requestedPage = requestedPage,
                                onPageHandled = { requestedPage = null },
                                launches = state.launches,
                                onLaunch = { viewModel.launch(it) },
                                onAppInfo = { viewModel.openAppInfo(it) },
                                onPin = { slot, app -> viewModel.pin(slot, app) },
                                onReorder = { from, to -> viewModel.reorderRail(from, to) },
                                onSetRinger = { viewModel.setRinger(it) },
                                onOpenSettings = { nav.navigate("settings") },
                                onOpenHealth = { nav.navigate("settings?start=health") },
                                onPickPhoto = { openPhotoPicker() },
                                onSetDefault = { openHomeRole() },
                                onSkipRole = { viewModel.skipRole() },
                                onSkipWallpaper = { viewModel.skipWallpaper() },
                                onUseSystemWallpaper = { viewModel.useSystemWallpaper() },
                                onOpenDnd = { viewModel.startAccessWalk() },
                                onSkipAccess = { viewModel.skipAccess() },
                                onSilentHint = {
                                    viewModel.dismissSilentHint()
                                    viewModel.openAccess(AccessScreen.Dnd)
                                },
                                onMediaHint = {
                                    viewModel.dismissMediaHint()
                                    viewModel.openAccess(AccessScreen.Media)
                                },
                                onNextBing = { viewModel.nextPrint() },
                                onPreviousTrack = { viewModel.previousTrack() },
                                onPlayPause = { viewModel.playPause(this@MainActivity) },
                                onSkipTrack = { viewModel.skipTrack() },
                                onOpenPlayer = { viewModel.openPlayer(this@MainActivity) },
                                onHideApp = { viewModel.hideApp(it) },
                                onAskAi = { viewModel.openAi(this@MainActivity, it) },
                                onAskOpenCode = { text, project, ticket, token ->
                                    viewModel.askOpenCode(text, project, ticket, token)
                                },
                                onAskResultShown = { viewModel.clearAskResult() },
                                onNewAskToken = { viewModel.mintAskToken() },
                                onOpenGoogleSearch = { viewModel.openGoogleSearch(this@MainActivity) },
                                searchHint = searchHint,
                                onSearchQuery = viewModel::onSearchQuery,
                                onSearchOpen = viewModel::onSearchOpened,
                                searchPicks = searchPicks,
                                onSearchPick = viewModel::recordSearchPick,
                                onSearchSend = { target, text -> viewModel.sendTo(this@MainActivity, target, text) },
                                onSearchMusic = { viewModel.playMusic(this@MainActivity, it) },
                                onSearchOpenCode = { text, project, ticket, token ->
                                    viewModel.askOpenCode(text, project, ticket, token, fromSearch = true)
                                },
                                shortcuts = { viewModel.shortcuts(it) },
                                onShortcut = { viewModel.startShortcut(it) },
                                onOpenPeek = { session ->
                                    viewModel.reportsDrawnLines()
                                    viewModel.openPeek(session)
                                },
                                onOpenInOpenCode = { viewModel.openSession(this@MainActivity, it) },
                                onHoldSession = {
                                    viewModel.reportsDrawnLines()
                                    viewModel.openInOpenCode(this@MainActivity, it)
                                },
                                peekOnce = viewModel::peekOnce,
                                onHomeLineTap = { line -> tapHomeLine(line) },
                                onOpenLink = noticeActions::openLink,
                                onHomeLineDismiss = viewModel::dismissHomeLine,
                                onSendPeekAnswer = viewModel::sendFormAnswer,
                                onDenyPeekPermission = { id, fingerprint -> viewModel.answerPermission(id, fingerprint, approve = false) },
                                onApprovePeekPermission = { id, fingerprint -> viewModel.answerPermission(id, fingerprint, approve = true) },
                                onSendFollowUp = viewModel::sendFollowUp,
                                onTogglePassHeld = viewModel::togglePassHeld,
                                onServicePlayed = viewModel::markServicePlayed,
                                onQuickAnswer = viewModel::sendQuickAnswer,
                                onClosePeek = { viewModel.closePeek() },
                                onPeekNoticeShown = viewModel::noticeShown,
                                onPassPageShown = { passPage = it },
                            )
                            HandoverBanner(
                                Modifier.align(Alignment.TopCenter).statusBarsPadding().padding(16.dp),
                            )
                        }
                    }
                    composable(
                        "settings?start={start}",
                        arguments = listOf(androidx.navigation.navArgument("start") { defaultValue = "main" }),
                    ) { entry ->
                        val settingsLifecycle = LocalLifecycleOwner.current.lifecycle
                        SettingsScreen(
                            startHealth = entry.arguments?.getString("start") == "health",
                            state = state,
                            onBack = { nav.popToHome() },
                            onPickPhoto = { openPhotoPicker() },
                            onPickPhotos = { openPhotosPicker() },
                            onNextBing = { viewModel.nextBingPrint() },
                            onPreviousPrint = { viewModel.previousPrint() },
                            onShowClock = { viewModel.setShowClock(it) },
                            onDiagnostics = { viewModel.setDiagnostics(it) },
                            onResetPins = { viewModel.resetPins() },
                            onSetDefault = { openHomeRole() },
                            onUnhideApp = { viewModel.unhideApp(it) },
                            onCycleAi = { viewModel.cycleAi() },
                            onHomeStyle = { viewModel.setHomeStyle(it) },
                            onCycleMotionSpeed = { viewModel.cycleMotionSpeed() },
                            onSetOpenRouterKey = viewModel::setOpenRouterKey,
                            onClearOpenRouterKey = { viewModel.clearOpenRouterKey() },
                            onRetryOpenRouterKey = viewModel::retryOpenRouterKey,
                            onConnectOpenCode = viewModel::connectOpenCode,
                            onOpenCodeSaved = viewModel::savedOpenCode,
                            onClearOpenCode = { viewModel.clearOpenCode() },
                            onSetPhoneTools = viewModel::setPhoneTools,
                            onSetPhoneTool = viewModel::setPhoneTool,
                            onRequestPhonePermissions = { permissions ->
                                phonePermissionLauncher.launch(permissions.toTypedArray())
                            },
                            phonePermissionsDeniedForGood = phonePermissionsDeniedForGood,
                            onOpenUsageAccess = { viewModel.openAccess(AccessScreen.Usage) },
                            onOpenNotificationAccess = { viewModel.openAccess(AccessScreen.Media) },
                            onUndoAgentChange = viewModel::undoAgentChange,
                            updatePanel = updatePanel,
                            onUpdateAutomatic = { app.updates.setAutomatic(it) },
                            onUpdateCheck = { app.updates.checkNow() },
                            onUpdateDownload = { app.updates.download() },
                            // Rule 8: only a finger here ever opens the system's sheet, and only once
                            // the controller has rechecked the session's release is still newest; a
                            // dead activity keeps the tap for later.
                            onUpdateInstall = {
                                if (updatePanel.needsConfirm) {
                                    app.updates.confirm(
                                        canLaunch = {
                                            settingsLifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)
                                        },
                                    ) { confirm ->
                                        runCatching { startActivity(confirm) }.isSuccess
                                    }
                                } else {
                                    app.updates.install()
                                }
                            },
                            onUpdatePermission = { openUnknownSources() },
                            hubStatus = hubStatus,
                            onHubLoad = { app.hub.saved() },
                            onHubConnect = { address, token -> app.hub.connect(address, token) },
                            onHubSyncNow = { app.hub.syncNow() },
                            onHubDisconnect = { app.hub.disconnect() },
                        )
                    }
                }
            }
        }
    }

    /** The Blood home, or false with nothing loaded. Anything thrown on the way ends this process, and the next is Classic. */
    private fun showBlood(): Boolean {
        val face = (application as FolioApp).face ?: return false
        blood = true
        // The scene runs under the cut-out too; BloodView keeps the interface clear of it.
        window.attributes = window.attributes.apply {
            layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS
        }
        window.setBackgroundDrawableResource(R.color.ground)
        try {
            showHome(withScene = true)
        } catch (_: Throwable) {
            face.silentFailure(this)
            face.restart()
        }
        blood = home != null
        return blood
    }

    override fun opened(): Boolean {
        val face = (application as FolioApp).face ?: return false
        if (!face.opening(this)) {
            // A later start: a home that is loaded and can't be counted must not stay.
            if (home != null) face.restart()
            return false
        }
        watch.opening()
        watch.arm(this, DRAW_DEADLINE_MS)
        main.removeCallbacks(lasted)
        main.postDelayed(lasted, LASTED_MS + LASTED_SLACK_MS)
        return true
    }

    override fun failed(why: String) {
        (application as FolioApp).face?.silentFailure(this)
    }

    override fun watchDrawn() {
        if (!blood) return
        if (homePressed) {
            homePressed = false
            watch.arm(this, HOME_DEADLINE_MS)
        } else if ((application as FolioApp).face?.drawn != true) {
            watch.arm(this, DRAW_DEADLINE_MS)
        } else {
            // Left before the verdict: take it now.
            watch.look(this)
        }
    }

    override fun unwatchDrawn() = watch.cancel()

    /** This instance left the screen or is gone: the ledger hears it last, and another one still up takes over. */
    private fun closeBlood() {
        if (!blood) return
        main.removeCallbacks(lasted)
        watch.cancel()
        (application as FolioApp).face?.stopped(this)
        up.remove(this)
        up.lastOrNull()?.reopen()
    }

    private fun reopen() {
        takeBridge()
        opened()
        sayTime()
    }

    /** A notice's page or action, for the Blood home; Classic reads the same extras inside its own tree. */
    private fun readNotice(intent: Intent) {
        val acts = intent.hasExtra("hub_action")
        val action = intent.getStringExtra("hub_action")
        val page = intent.getStringExtra("open_page")
            ?: intent.action?.takeIf { it.startsWith("open_page:") }?.removePrefix("open_page:")
        if (page == null && !acts) return
        intent.removeExtra("hub_action")
        intent.removeExtra("open_page")
        if (intent.action?.startsWith("open_page:") == true) intent.action = null
        follow(page, action, acts) { NoticeOnce.use(this, intent) }
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        covered = !hasFocus
        super.onWindowFocusChanged(hasFocus)
    }

    private fun AccessScreen.settingsAction(): String = when (this) {
        AccessScreen.Dnd -> Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS
        AccessScreen.Usage -> Settings.ACTION_USAGE_ACCESS_SETTINGS
        AccessScreen.Media -> Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS
    }

    /** The system's Home app page, which can't refuse; its default apps list where there is none. */
    private fun openHomeSettings() {
        runCatching { startActivity(Intent(Settings.ACTION_HOME_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
            .recoverCatching {
                startActivity(Intent(Settings.ACTION_MANAGE_DEFAULT_APPS_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            }
    }

    /** The one-time "install unknown apps" allow for Opagent (contract 12), on the system's page. */
    private fun openUnknownSources() {
        runCatching {
            startActivity(
                Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, "package:$packageName".toUri())
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            )
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        if (!bare) NoticeOnce.admit(this, intent, relaunch = false)
        // The system's own Home start routed to this instance (singleTask): it is home now, so it
        // must never be retired as the repair one. A repair broadcast that reaches it again carries
        // the extra and changes nothing.
        if (repairInstance?.get() === this &&
            !intent.getBooleanExtra(AfterUpdateReceiver.EXTRA_AFTER_UPDATE, false) &&
            intent.action == Intent.ACTION_MAIN && intent.hasCategory(Intent.CATEGORY_HOME)
        ) {
            repairInstance = null
        }
        if (blood) {
            // BloodActivity has closed every layer and gone to the home page.
            if (intent.hasCategory(Intent.CATEGORY_HOME)) {
                homePressed = true
                // onResume takes it, unless this arrived without a pause: then it is taken here, afterwards.
                main.post {
                    if (homePressed && resumed) {
                        watchDrawn()
                        sayTime()
                    }
                }
            }
            readNotice(intent)
        } else if (!bare) {
            viewModel.requestIdle()
        }
    }

    override fun onStart() {
        // Focus lost on the way out says nothing about this return: a hang before it comes back must still be judged.
        covered = false
        super.onStart()
        // Visible again, in normal and bare mode alike: an update installed from here must never
        // pull Opagent over the app in front (see AfterUpdateReceiver).
        HomeInFront.homeStarted = true
        HomeInFront.set(this, false)
        ScreenSource.attach(this, if (bare) "safe_mode" else if (blood) "home" else null)
        if (bare) return
        if (blood) {
            up.remove(this)
            up.add(this)
        } else {
            viewModel.onStarted(true)
        }
    }

    override fun onStop() {
        ScreenSource.detach(this)
        // The display is sleeping on Opagent's own home: only then may an update installed asleep
        // bring it back. Both modes, before any bare-mode return. A stop while the phone is in use
        // means the user left for another app, so the in-memory half goes false too.
        if (isInteractive()) {
            HomeInFront.homeStarted = false
        } else {
            HomeInFront.set(this, true)
        }
        if (!bare && !blood) viewModel.onStarted(false)
        super.onStop()
        closeBlood()
    }

    /** True while the display is on; unreadable counts as on, so doubt never arms the repair. */
    private fun isInteractive(): Boolean = try {
        getSystemService(PowerManager::class.java)?.isInteractive ?: true
    } catch (e: Exception) {
        true
    }

    override fun onDestroy() {
        // This instance is gone: never point a later create at a dead one.
        if (repairInstance?.get() === this) repairInstance = null
        super.onDestroy()
        closeBlood()
    }

    override fun onResume() {
        super.onResume()
        // Both modes: today's check happens on the normal home, in Settings and in the bare home
        // (contract 3, 10). The controller is safe when the process was just rebuilt for a result.
        runCatching { (application as FolioApp).updates.onResume() }
        if (bare) return
        (application as FolioApp).face?.takeNote()?.let { Toast.makeText(this, it, Toast.LENGTH_LONG).show() }
        if (!startReported) {
            startReported = true
            // Process start to the first resumed home screen (cold start when the process is new).
            Telemetry.event("home.start", mapOf("start_ms" to SystemClock.uptimeMillis() - Process.getStartUptimeMillis()))
        }
        // BloodActivity has refreshed Blood's already.
        val model = if (blood) Services.viewModel(this) else viewModel
        if (!blood) model.refreshSystemState()
        lifecycleScope.launch(Dispatchers.IO) {
            val app = application as FolioApp
            val day = RoutineDay.current(Instant.now(), app.hubConfig.state.value)
            app.healthReader.warmDay(day.date, day.zone)
        }
        model.ensureTodaysPrint()
    }

    private companion object {
        /** A minute by `elapsedRealtime` can arrive a millisecond early, which the ledger ignores. */
        const val LASTED_SLACK_MS = 1_000L

        /** Blood couldn't be opened here, so this process stays Classic. Main thread only. */
        var classicForProcess = false

        /** The Blood homes on screen, newest last: there is one, save when a second instance starts. Main thread only. */
        val up = ArrayList<MainActivity>()

        /** Once per process. */
        var startReported = false

        /**
         * The one repair instance of this process (main thread only): a later ordinary create
         * finishes it, so the phone never keeps a non-home Opagent task beside the real home one.
         */
        var repairInstance: WeakReference<MainActivity>? = null
    }
}

/** Back to the idle print. Does nothing once home is on top, so a second tap can't pop home itself. */
internal fun NavController.popToHome(): Boolean = popBackStack("home", inclusive = false)

/** Home ([idleTick], from onNewIntent): back to the idle print, Settings included, then [toIdle] resets home's own state. */
internal suspend fun NavController.followIdle(
    idleTick: Flow<Unit>,
    toIdle: () -> Unit,
) {
    idleTick.collectLatest {
        popToHome()
        toIdle()
    }
}

/**
 * The Home role request came back with Opagent still not Home, sooner than anyone could read the
 * dialog: the system refused without asking ("Don't ask again").
 */
internal fun roleRefusedWithoutAsking(isDefaultHome: Boolean, elapsedMs: Long): Boolean =
    !isDefaultHome && elapsedMs < ROLE_UNASKED_MS

/** A refusal with no dialog is back within a few hundred ms; the dialog alone takes longer to read. */
private const val ROLE_UNASKED_MS = 500L
