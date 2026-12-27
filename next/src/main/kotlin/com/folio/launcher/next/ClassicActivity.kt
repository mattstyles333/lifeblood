package com.folio.launcher.next

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.location.Location
import android.os.Bundle
import android.os.PowerManager
import android.os.SystemClock
import android.provider.Settings
import android.view.View
import android.view.ViewTreeObserver
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.result.contract.ActivityResultContracts.PickVisualMedia.ImageOnly
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.folio.launcher.BuildConfig
import com.folio.launcher.FolioApp
import com.folio.launcher.HomeViewModel
import com.folio.launcher.data.HomeUiState
import com.folio.launcher.data.PrintController
import com.folio.launcher.data.RingerController
import com.folio.launcher.home.HomePage
import com.folio.launcher.home.HomeScreen
import com.folio.launcher.home.PageLayout
import com.folio.launcher.next.pages.trial
import com.folio.launcher.notify.LineActions
import com.folio.launcher.onboarding.AccessScreen
import com.folio.launcher.phone.ScreenSource
import com.folio.launcher.phone.actions.HubControl
import com.folio.launcher.roleRefusedWithoutAsking
import com.folio.launcher.search.AppPicker
import com.folio.launcher.settings.HubSettingsPage
import com.folio.launcher.settings.OpenCodeConnectForm
import com.folio.launcher.settings.PlaceConfirm
import com.folio.launcher.ui.FolioTheme
import com.folio.launcher.update.HomeInFront
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

private const val PRINT_WAIT_MS = 500L

/**
 * Opagent's Compose screens, for what Blood does not draw yet: [open] takes "connect", "onboarding", a picker or a
 * page's wire name. Settings are not among them: Blood draws all of them.
 * On top of the Blood home in the same task; Back, or a swipe to the home page, returns to it. The callbacks are
 * `MainActivity`'s.
 */
class ClassicActivity : ComponentActivity() {
    private var bare = false

    override fun onCreate(savedInstanceState: Bundle?) {
        val dark = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT)
        enableEdgeToEdge(dark, dark)
        super.onCreate(savedInstanceState)
        bare = (application as FolioApp).safeMode
        val screen = intent.getStringExtra(SCREEN).orEmpty()
        // In Opagent it stands only on a Blood home this process has shown: restored after a restart into Classic it would
        // bring a second state owner with it.
        if (bare || !known(screen) || (!BuildConfig.TRIAL && !BloodActivity.drawsHere)) {
            bare = true
            finish()
            return
        }
        val model = Services.viewModel(this)
        model.showsPrint(true)
        setContent { FolioTheme { Classic(model, screen) } }
        awaitPrint(model)
    }

    override fun onStart() {
        super.onStart()
        if (bare) return
        Services.started(this)
        if (!BuildConfig.TRIAL) {
            HomeInFront.set(this, false)
            ScreenSource.attach(this, "settings")
        }
    }

    override fun onResume() {
        super.onResume()
        if (bare) return
        // Today's update check happens on every screen of Opagent's.
        if (!BuildConfig.TRIAL) runCatching { (application as FolioApp).updates.onResume() }
        Services.viewModel(this).refreshSystemState()
        Services.viewModel(this).ensureTodaysPrint()
    }

    /**
     * The print isn't held under Blood's home: the first frame waits for it, the home still showing, so that it never
     * pops in. Not for longer than [PRINT_WAIT_MS].
     */
    private fun awaitPrint(model: HomeViewModel) {
        if (!(application as FolioApp).wallpaper.exists()) return
        val until = SystemClock.uptimeMillis() + PRINT_WAIT_MS
        val view = findViewById<View>(android.R.id.content)
        view.viewTreeObserver.addOnPreDrawListener(object : ViewTreeObserver.OnPreDrawListener {
            override fun onPreDraw(): Boolean {
                if (model.state.value.wallpaper == null && SystemClock.uptimeMillis() < until) return false
                view.viewTreeObserver.removeOnPreDrawListener(this)
                return true
            }
        })
    }

    override fun onDestroy() {
        if (!bare) Services.viewModel(this).showsPrint(false)
        super.onDestroy()
    }

    override fun onStop() {
        if (!bare) {
            if (!BuildConfig.TRIAL) {
                ScreenSource.detach(this)
                // The display sleeping on an Opagent screen: an update installed asleep may bring it back.
                if (getSystemService(PowerManager::class.java)?.isInteractive == false) HomeInFront.set(this, true)
            }
            Services.stopped(this)
            // The docket belongs to this screen: it must not be waiting behind the Blood home.
            if (isFinishing) Services.viewModel(this).closePeek()
        }
        super.onStop()
    }

    @Composable
    private fun Classic(model: HomeViewModel, first: String) {
        val live by model.state.collectAsStateWithLifecycle()
        val screen = first
        fun back() = finish()

        val pickPhoto = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
            uri?.let(model::setWallpaper)
            // Opened only for this picker: its answer is the way back.
            if (first == "photo") finish()
        }
        val pickPhotos = rememberLauncherForActivityResult(
            ActivityResultContracts.PickMultipleVisualMedia(PrintController.ROLL_MAX),
        ) { uris ->
            if (uris.isNotEmpty()) model.setPhotos(uris)
            if (first == "roll") finish()
        }
        var roleAskedAt by remember { mutableStateOf(0L) }
        val role = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) {
            model.refreshSystemState()
            val waited = SystemClock.elapsedRealtime() - roleAskedAt
            if (roleRefusedWithoutAsking(RingerController.isDefaultHome(this), waited)) {
                go(Intent(Settings.ACTION_HOME_SETTINGS))
            }
        }
        val access = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) {
            model.onAccessReturned()
        }
        LaunchedEffect(Unit) {
            model.accessRequests.collect { asked ->
                access.launch(
                    Intent(
                        when (asked) {
                            AccessScreen.Dnd -> Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS
                            AccessScreen.Usage -> Settings.ACTION_USAGE_ACCESS_SETTINGS
                            AccessScreen.Media -> Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS
                        },
                    ),
                )
            }
        }
        LaunchedEffect(live.needsDndAccess) { if (live.needsDndAccess) model.consumeDndRequest() }

        val onePhoto = { pickPhoto.launch(PickVisualMediaRequest(ImageOnly)) }
        val askRole = {
            roleAskedAt = SystemClock.elapsedRealtime()
            role.launch(RingerController.roleIntent(this))
        }
        when (screen) {
            "connect" -> Box(Modifier.fillMaxSize().background(Color.Black)) {
                OpenCodeConnectForm(
                    accent = live.accent,
                    onLoad = model::savedOpenCode,
                    onConnect = model::connectOpenCode,
                    onDisconnect = model::clearOpenCode,
                    onDismiss = ::back,
                )
            }
            "connect_hub" -> HubForm(model, ::back)
            "photo", "roll" -> {
                // Once: the picker's answer comes back to the launcher above even after a recreation.
                var launched by rememberSaveable { mutableStateOf(false) }
                LaunchedEffect(Unit) {
                    if (!launched) {
                        launched = true
                        if (screen == "photo") onePhoto()
                        else pickPhotos.launch(PickVisualMediaRequest(ImageOnly, isOrderedSelection = true))
                    }
                }
            }
            "guard_protected", "guard_messaging" -> GuardPicker(live, screen == "guard_protected", ::back)
            "limit_add" -> LimitPicker(live, ::back)
            else -> if (screen.startsWith(PLACE)) PlaceHere(screen.removePrefix(PLACE), ::back) else Pages(model, live, screen, onPhoto = onePhoto, onRole = askRole)
        }
    }

    /** Opagent's own hub form: the address and token are typed here and nowhere in the Blood interface. */
    @Composable
    private fun HubForm(model: HomeViewModel, back: () -> Unit) {
        val app = application as FolioApp
        val live by model.state.collectAsStateWithLifecycle()
        val status by app.hub.status.collectAsStateWithLifecycle()
        Box(Modifier.fillMaxSize().background(Color.Black).systemBarsPadding().imePadding().padding(24.dp)) {
            HubSettingsPage(
                accent = live.accent,
                status = status,
                onLoad = app.hub::saved,
                onConnect = app.hub::connect,
                onSyncNow = app.hub::syncNow,
                onDisconnect = app.hub::disconnect,
                onHubControl = { toSettings("agents_control") },
                onBackToSettings = back,
            )
        }
    }

    /** Adds one app to the protected or the messaging list. */
    @Composable
    private fun GuardPicker(live: HomeUiState, protect: Boolean, back: () -> Unit) {
        val scope = rememberCoroutineScope()
        Box(Modifier.fillMaxSize().background(Color.Black)) {
            AppPicker(
                title = if (protect) "Protect app" else "Messaging app",
                placeholder = "Find app",
                empty = "No apps",
                apps = live.apps,
                launches = live.launches,
                accent = live.accent,
                onPick = { picked ->
                    scope.launch {
                        withContext(Dispatchers.IO) {
                            val control = HubControl(applicationContext)
                            if (protect) control.setProtectedApps(control.protectedApps() + picked.packageName)
                            else control.setMessagingApps(control.messagingApps() + picked.packageName)
                        }
                        back()
                    }
                },
                onDismiss = back,
            )
        }
    }

    /** Adds one app to those the scroll limit counts. */
    @Composable
    private fun LimitPicker(live: HomeUiState, back: () -> Unit) {
        Box(Modifier.fillMaxSize().background(Color.Black)) {
            AppPicker(
                title = "Count an app",
                placeholder = "Find app",
                empty = "No apps",
                apps = live.apps,
                launches = live.launches,
                accent = live.accent,
                onPick = { picked ->
                    (application as FolioApp).limit?.let {
                        it.store.count(picked.packageName, true)
                        it.changed()
                    }
                    back()
                },
                onDismiss = back,
            )
        }
    }

    /** One fix, then the confirmation: the only press that moves a place. */
    @Composable
    private fun PlaceHere(id: String, back: () -> Unit) {
        val app = application as FolioApp
        val places by app.places.store.places.collectAsStateWithLifecycle()
        val place = places.firstOrNull { it.id == id } ?: return LaunchedEffect(Unit) { back() }
        var here by remember { mutableStateOf<Location?>(null) }
        var looked by remember { mutableStateOf(false) }
        LaunchedEffect(id) {
            here = app.places.fix(true)
            looked = true
        }
        Box(Modifier.fillMaxSize().background(Color.Black)) {
            if (looked) PlaceConfirm(place, here, onSet = { app.places.set(place, it) }, onDismiss = back)
            else Text("Finding where you are…", color = Color.White, modifier = Modifier.align(Alignment.Center))
        }
    }

    @Composable
    private fun Pages(
        model: HomeViewModel,
        live: HomeUiState,
        screen: String,
        onPhoto: () -> Unit,
        onRole: () -> Unit,
    ) {
        val onboarding = screen == "onboarding"
        val page = HomePage.fromWire(screen) ?: HomePage.Home
        val hint by model.searchHint.collectAsStateWithLifecycle()
        val picks by model.searchPicks.collectAsStateWithLifecycle()
        var requested by remember { mutableStateOf<String?>(null) }
        var epoch by remember { mutableStateOf(0) }
        val lines = remember {
            LineActions(
                context = this,
                openPage = {
                    requested = it
                    epoch++
                },
                openHome = ::finish,
                openApp = { name -> model.state.value.apps.firstOrNull { it.packageName == name }?.let { model.launch(it) } },
                openSession = { id ->
                    val groups = model.state.value.sessionGroups
                    (groups.waiting + groups.running + groups.finished)
                        .firstOrNull { it.openId == id || it.rootId == id }?.let(model::openPeek)
                },
                onCheck = {},
            )
        }
        // Without the hub or OpenCode the page is not in the layout, and still opens here to say so.
        val layout = if (live.pageLayout.indexOf(page) >= 0) live.pageLayout else PageLayout(listOf(HomePage.Home, page), 0)
        if (onboarding) LaunchedEffect(live.onboarding == null) { if (live.onboarding == null) finish() }

        HomeScreen(
            state = live.copy(
                pageLayout = layout,
                pageLayoutReady = true,
                onboarding = if (onboarding) live.onboarding else null,
            ),
            openOn = page,
            onPageSettled = { if (it == HomePage.Home && page != HomePage.Home) finish() },
            idleEpoch = epoch,
            requestedPage = requested,
            onPageHandled = { requested = null },
            launches = live.launches,
            onLaunch = { model.launch(it) },
            onAppInfo = { model.openAppInfo(it) },
            onPin = model::pin,
            onReorder = model::reorderRail,
            onSetRinger = model::setRinger,
            onOpenSettings = { toSettings() },
            onOpenHealth = { toSettings("health") },
            onPickPhoto = onPhoto,
            onSetDefault = onRole,
            onSkipRole = model::skipRole,
            onSkipWallpaper = model::skipWallpaper,
            onUseSystemWallpaper = model::useSystemWallpaper,
            onOpenDnd = model::startAccessWalk,
            onSkipAccess = model::skipAccess,
            onSilentHint = {
                model.dismissSilentHint()
                model.openAccess(AccessScreen.Dnd)
            },
            onMediaHint = {
                model.dismissMediaHint()
                model.openAccess(AccessScreen.Media)
            },
            onNextBing = model::nextPrint,
            onPreviousTrack = model::previousTrack,
            onPlayPause = { model.playPause(this) },
            onSkipTrack = model::skipTrack,
            onOpenPlayer = { model.openPlayer(this) },
            onHideApp = model::hideApp,
            onAskAi = { model.openAi(this, it) },
            onAskOpenCode = { text, project, ticket, token -> model.askOpenCode(text, project, ticket, token) },
            onAskResultShown = model::clearAskResult,
            onNewAskToken = model::mintAskToken,
            onOpenGoogleSearch = { model.openGoogleSearch(this) },
            searchHint = hint,
            onSearchQuery = model::onSearchQuery,
            onSearchOpen = model::onSearchOpened,
            searchPicks = picks,
            onSearchPick = model::recordSearchPick,
            onSearchSend = { target, text -> model.sendTo(this, target, text) },
            onSearchMusic = { model.playMusic(this, it) },
            onSearchOpenCode = { text, project, ticket, token ->
                model.askOpenCode(text, project, ticket, token, fromSearch = true)
            },
            shortcuts = { model.shortcuts(it) },
            onShortcut = { model.startShortcut(it) },
            onOpenPeek = model::openPeek,
            onOpenInOpenCode = { model.openSession(this, it) },
            onHoldSession = { model.openInOpenCode(this, it) },
            peekOnce = model::peekOnce,
            onHomeLineTap = { line ->
                model.tapHomeLine(line.id)
                line.action?.let(lines::perform)
            },
            onOpenLink = lines::openLink,
            onHomeLineDismiss = model::dismissHomeLine,
            onSendPeekAnswer = model::sendFormAnswer,
            onDenyPeekPermission = { id, print -> model.answerPermission(id, print, approve = false) },
            onApprovePeekPermission = { id, print -> model.answerPermission(id, print, approve = true) },
            onSendFollowUp = model::sendFollowUp,
            onTogglePassHeld = model::togglePassHeld,
            onServicePlayed = model::markServicePlayed,
            onQuickAnswer = model::sendQuickAnswer,
            onClosePeek = model::closePeek,
            onPeekNoticeShown = model::noticeShown,
        )
        if (onboarding) BackHandler { finish() }
    }

    /** Settings are Blood's page: close this and let the home under it show them. */
    private fun toSettings(group: String = "") {
        BloodActivity.settingsAsked = group
        finish()
    }

    private fun go(intent: Intent) {
        try {
            startActivity(intent)
        } catch (_: ActivityNotFoundException) {
        }
    }

    companion object {
        private const val SCREEN = "screen"
        private const val PLACE = "place_"

        private fun known(screen: String) =
            screen in setOf("connect", "onboarding") ||
                // Settings' native screens. Nothing of the hub or the phone-control lists opens in the trial.
                screen in setOf("photo", "roll") ||
                !trial && (screen in setOf("connect_hub", "guard_protected", "guard_messaging", "limit_add") || screen.startsWith(PLACE)) ||
                HomePage.fromWire(screen).let { it != null && it != HomePage.Home }

        /** Does nothing for a screen there isn't. */
        fun open(from: Context, screen: String) {
            if (!known(screen)) return
            // A second quick tap must not put a second copy on top.
            from.startActivity(
                Intent(from, ClassicActivity::class.java)
                    .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP)
                    .putExtra(SCREEN, screen),
            )
        }
    }
}
