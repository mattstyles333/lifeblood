package com.folio.launcher.next

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.os.SystemClock
import android.provider.Settings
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
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.folio.launcher.FolioApp
import com.folio.launcher.HomeViewModel
import com.folio.launcher.onboarding.AccessScreen
import com.folio.launcher.data.HomeUiState
import com.folio.launcher.data.PrintController
import com.folio.launcher.data.RingerController
import com.folio.launcher.home.HomePage
import com.folio.launcher.home.HomeScreen
import com.folio.launcher.home.PageLayout
import com.folio.launcher.notify.LineActions
import com.folio.launcher.roleRefusedWithoutAsking
import com.folio.launcher.settings.OpenCodeConnectForm
import com.folio.launcher.settings.SettingsScreen
import com.folio.launcher.ui.FolioTheme

/**
 * Opagent's Compose screens, for what Blood does not draw yet: [open] takes "settings", "connect", "onboarding" or a page's
 * wire name. On top of the Blood home in the same task; Back, or a swipe to the home page, returns to it. The callbacks are
 * `MainActivity`'s, without the hub, the phone tools' permissions and the updates, which this app leaves to Opagent.
 */
class ClassicActivity : ComponentActivity() {
    private var bare = false

    override fun onCreate(savedInstanceState: Bundle?) {
        val dark = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT)
        enableEdgeToEdge(dark, dark)
        super.onCreate(savedInstanceState)
        bare = (application as FolioApp).safeMode
        val screen = intent.getStringExtra(SCREEN).orEmpty()
        if (bare || !known(screen)) {
            bare = true
            finish()
            return
        }
        val model = Services.viewModel(this)
        setContent { FolioTheme { Classic(model, screen) } }
    }

    override fun onStart() {
        super.onStart()
        if (!bare) Services.started(this)
    }

    override fun onResume() {
        super.onResume()
        if (bare) return
        Services.viewModel(this).refreshSystemState()
        Services.viewModel(this).ensureTodaysPrint()
    }

    override fun onStop() {
        if (!bare) {
            Services.stopped(this)
            // The docket belongs to this screen: it must not be waiting behind the Blood home.
            if (isFinishing) Services.viewModel(this).closePeek()
        }
        super.onStop()
    }

    @Composable
    private fun Classic(model: HomeViewModel, first: String) {
        val live by model.state.collectAsStateWithLifecycle()
        var screen by rememberSaveable { mutableStateOf(first) }
        fun back() = if (screen == first) finish() else screen = first

        val pickPhoto = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
            uri?.let(model::setWallpaper)
        }
        val pickPhotos = rememberLauncherForActivityResult(
            ActivityResultContracts.PickMultipleVisualMedia(PrintController.ROLL_MAX),
        ) { uris -> if (uris.isNotEmpty()) model.setPhotos(uris) }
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
            "settings", "settings_health" -> SettingsScreen(
                startHealth = screen == "settings_health",
                state = live,
                onBack = ::back,
                onPickPhoto = onePhoto,
                onPickPhotos = { pickPhotos.launch(PickVisualMediaRequest(ImageOnly, isOrderedSelection = true)) },
                onNextBing = model::nextBingPrint,
                onPreviousPrint = model::previousPrint,
                onShowClock = model::setShowClock,
                onDiagnostics = model::setDiagnostics,
                onResetPins = model::resetPins,
                onSetDefault = askRole,
                onUnhideApp = model::unhideApp,
                onCycleAi = model::cycleAi,
                onHomeStyle = model::setHomeStyle,
                onCycleMotionSpeed = model::cycleMotionSpeed,
                onSetOpenRouterKey = model::setOpenRouterKey,
                onClearOpenRouterKey = model::clearOpenRouterKey,
                onRetryOpenRouterKey = model::retryOpenRouterKey,
                onConnectOpenCode = model::connectOpenCode,
                onOpenCodeSaved = model::savedOpenCode,
                onClearOpenCode = model::clearOpenCode,
                onOpenUsageAccess = { model.openAccess(AccessScreen.Usage) },
                onOpenNotificationAccess = { model.openAccess(AccessScreen.Media) },
                onUndoAgentChange = model::undoAgentChange,
            )
            "connect" -> Box(Modifier.fillMaxSize().background(Color.Black)) {
                OpenCodeConnectForm(
                    accent = live.accent,
                    onLoad = model::savedOpenCode,
                    onConnect = model::connectOpenCode,
                    onDisconnect = model::clearOpenCode,
                    onDismiss = ::back,
                )
            }
            else -> Pages(model, live, screen, onSettings = { screen = it }, onPhoto = onePhoto, onRole = askRole)
        }
    }

    @Composable
    private fun Pages(
        model: HomeViewModel,
        live: HomeUiState,
        screen: String,
        onSettings: (String) -> Unit,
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
            onOpenSettings = { onSettings("settings") },
            onOpenHealth = { onSettings("settings_health") },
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
        )
        if (onboarding) BackHandler { finish() }
    }

    private fun go(intent: Intent) {
        try {
            startActivity(intent)
        } catch (_: ActivityNotFoundException) {
        }
    }

    companion object {
        private const val SCREEN = "screen"

        private fun known(screen: String) =
            screen in setOf("settings", "connect", "onboarding") ||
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
