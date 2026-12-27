package com.folio.launcher.next

import android.app.Activity
import android.content.Intent
import android.graphics.Rect
import android.os.Build
import android.os.SystemClock
import android.provider.Settings
import android.util.Log
import android.view.HapticFeedbackConstants
import android.view.View
import android.view.accessibility.AccessibilityManager
import android.widget.Toast
import com.folio.launcher.FolioApp
import com.folio.launcher.HomeViewModel
import com.folio.launcher.data.HomeLink
import com.folio.launcher.onboarding.AccessScreen
import com.folio.launcher.data.AppShortcut
import com.folio.launcher.data.FolioBuzz
import com.folio.launcher.data.HomeUiState
import com.folio.launcher.data.LaunchableApp
import com.folio.launcher.data.Ranking
import com.folio.launcher.data.RingerVisual
import com.folio.launcher.data.SearchTarget
import com.folio.launcher.data.StatusShade
import com.folio.launcher.home.HomePage
import com.folio.launcher.next.pages.PageCommands
import com.folio.launcher.next.pages.SettingsCommands
import com.folio.launcher.next.pages.notOpened
import com.folio.launcher.next.pages.Shown
import com.folio.launcher.notify.LineActions
import com.folio.launcher.phone.ScreenSource
import java.util.concurrent.ConcurrentHashMap
import kotlin.math.roundToInt
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import com.folio.launcher.next.pages.Doubts
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.intOrNull

/**
 * The interface names each opening of Search itself; Opagent's services want a number no other opening has used, the
 * Compose Ask's included. The same name always gets the same number, so what refuses a second send there works here too.
 */
internal class AskTokens(private val mint: () -> Long) {
    private val ours = HashMap<String, Long>()
    private val names = ConcurrentHashMap<Long, String>()

    /** Main thread. */
    fun of(name: String): Long = ours.getOrPut(name) { mint().also { names[it] = name } }

    /** Main thread. A new interface counts its openings from the start again. */
    fun forget() {
        ours.clear()
        names.clear()
    }

    /** Any thread. Null for an outcome that belongs to the Compose Ask. */
    fun theirs(token: Long): String? = names[token]
}

/**
 * Does what the interface asks. Main thread only. Each command is one press and is carried out at most once: nothing here
 * waits, queues or tries again. What it doesn't know it ignores, logging the command's name and nothing else it reads.
 */
internal class Commands(
    private val activity: Activity,
    private val view: View,
    private val model: HomeViewModel,
    private val scope: CoroutineScope,
    private val themes: ThemeStore,
    private val pets: PetStore,
    private val pet: PetFeed,
    private val ears: Ears,
    private val tokens: AskTokens,
    private val numbers: () -> Unit,
    private val awaySeen: () -> Unit,
    private val post: (Int, ByteArray) -> Unit,
) {
    private val state: HomeUiState get() = model.state.value
    private val tilt = Tilt(activity) { post(Bridge.TILT, byteArrayOf(it.toByte())) }
    private val density get() = activity.resources.displayMetrics.density

    private var menuJob: Job? = null
    private var menuKey = ""
    private var menu: List<AppShortcut> = emptyList()

    /** When another app was last sent to the front: a second tap that lands before it is there must not send again. */
    private var leftAt = 0L
    private var searching = false

    /** Out of sight: a frame reported from before counts for nothing. */
    private var away = false

    /** Resumed: only then is anything said or buzzed. */
    private var front = false

    /** The page or layer on screen, by name only, for the `screen` phone tool. */
    var screen = "home"
        private set

    init {
        // The interface says when it has drawn an open card's line, so one that was never drawn is kept.
        model.reportsDrawnLines()
    }

    private val feel = Feel.of(activity).also { it.look = themes.worn.value.theme.wire }
    private val sessions = com.folio.launcher.next.pages.SessionCommands(activity, view, model, scope, post)
    private val felt = Felt(activity, model)

    init {
        sessions.look()
        scope.launch { model.state.collect { felt.see(it, screen, away) } }
    }

    private val openApp = { name: String ->
        state.apps.firstOrNull { it.packageName == name }?.let { model.launch(it) }
        Unit
    }

    private val openSession = { id: String ->
        val groups = state.sessionGroups
        val found = (state.openCodeSessions + groups.waiting + groups.running + groups.finished)
            .firstOrNull { it.openId == id || it.rootId == id }
        val page = if (state.pageLayout.indexOf(HomePage.Sessions) >= 0) HomePage.Sessions.wire else ""
        if (found != null) {
            sessions.open(found)
            route(page, reset = false, docket = true)
        } else {
            val why = com.folio.launcher.next.pages.notFound(state)
            if (page.isEmpty()) {
                Toast.makeText(activity, why, Toast.LENGTH_LONG).show()
            } else {
                sessions.tell(why)
                route(page, reset = false)
            }
        }
        Unit
    }

    private val lines = LineActions(
        context = activity,
        openPage = ::openPage,
        openHome = {},
        openApp = openApp,
        openSession = openSession,
        onCheck = {},
    )

    /** A notification can carry any action: a check opens Day without ticking it, and no action goes home. */
    private val notices = LineActions(
        context = activity,
        openPage = ::openPage,
        openHome = { route("home", reset = true) },
        openApp = openApp,
        openSession = openSession,
        onCheck = { openPage("day") },
    )

    fun notice(page: String?, action: String?, acts: Boolean) {
        page?.let(::openPage)
        if (acts) notices.perform(action)
    }

    private val pages = PageCommands(
        activity, view, model, scope, lines,
        openPage = ::openPage,
        askToken = tokens::of,
        opened = { route("", reset = true, sent = true) },
    )

    private val stills = Stills(activity.assets, scope, post)
    private val plates = Plates(activity.assets, scope, post)
    private val settings = SettingsCommands(activity, model, scope) { ClassicActivity.open(activity, it) }

    /** To a page in the pager; one that isn't there opens as today's screen, which says why it is empty. */
    private fun openPage(wire: String) {
        val page = HomePage.fromWire(wire) ?: return
        if (state.pageLayout.indexOf(page) >= 0) route(wire, reset = false) else ClassicActivity.open(activity, wire)
    }

    /** A permission dialog of a page or of Settings closed. */
    fun answered(
        request: Int,
        any: Boolean,
        permissions: Array<out String> = emptyArray(),
        grantResults: IntArray = IntArray(0),
    ) = pages.answered(request, any).also { settings.answered(request, permissions, grantResults) }

    /** The screen is being destroyed. */
    fun destroyed() = sessions.destroyed()

    fun stopped() {
        away = true
        tilt.listen(false)
        felt.see(state, screen, away)
        ScreenSource.detach(activity)
        drawn(emptyList(), quote = false)
    }

    /** The hub hears of the lines and the quote a frame showed, and of nothing else. Session ids stay on the phone. */
    private fun drawn(ids: List<String>, quote: Boolean) {
        val hub = (activity.application as FolioApp).hubOrNull ?: return
        val lines = state.homeLines.filter { it.id in ids }.filterNot { line ->
            val session = line.id.removePrefix("session-")
            session != line.id && line.action == "open_session:$session"
        }.map { it.id }
        if (lines.isEmpty()) hub.onLinesHidden() else hub.onLinesDrawn(lines)
        if (quote) hub.onQuoteDrawn() else hub.onQuoteHidden()
    }

    fun paused() {
        front = false
    }

    fun resumed() {
        front = true
        away = false
        sessions.look()
        felt.see(state, screen, away)
        ScreenSource.attach(activity, screen)
        leftAt = 0L
        settings.resumed()
        if (ringerAccess) {
            ringerAccess = false
            model.onAccessReturned()
        }
    }

    /** One of Android's access screens; the services hear the answer when home is back. */
    private var ringerAccess = false

    private fun askAccess(screen: AccessScreen, action: String) {
        if (ringerAccess) return
        ringerAccess = true
        model.openAccess(screen)
        scope.launch {
            model.accessRequests.first()
            runCatching { activity.startActivity(Intent(action)) }
        }
    }

    /** [sent]: another app has opened with the words. */
    fun route(page: String, reset: Boolean, docket: Boolean = false, group: String = "", sent: Boolean = false) {
        if (reset) pages.show("home")
        post(Bridge.ROUTE, wireJson.encodeToString(RouteEvent.serializer(), RouteEvent(page, reset, docket, group = group, sent = sent)).toByteArray())
    }

    /** Opagent is no longer in sight: questions that were open end. */
    fun away() {
        post(Bridge.ROUTE, wireJson.encodeToString(RouteEvent.serializer(), RouteEvent("", false, away = true)).toByteArray())
    }

    /** The keyboard of a field that was opened. */
    val keys = Keys(view)

    fun run(bytes: ByteArray) {
        val c = runCatching { Json.parseToJsonElement(bytes.decodeToString()) as? JsonObject }.getOrNull() ?: return
        when (c.text("do")) {
            "launch" -> app(c)?.let {
                ears.cancel()
                model.launch(it, bounds(c))
            }
            "app_info" -> app(c)?.let { model.openAppInfo(it) }
            "shortcuts" -> app(c)?.let(::shortcuts)
            "shortcut" -> if (c.text("key") == menuKey) menu.firstOrNull { it.id == c.text("id") }?.let { model.startShortcut(it) }
            "pin" -> app(c)?.let { found -> c.int("slot")?.takeIf { it in 0 until Ranking.RAIL_SLOTS }?.let { model.pin(it, found) } }
            "reorder" -> c.int("from")?.let { from -> c.int("to")?.let { to -> model.reorderRail(from, to) } }
            "hide" -> app(c)?.let(model::hideApp)
            "unhide" -> app(c)?.let(model::unhideApp)
            "ringer" -> when (c.text("to")) {
                "sound" -> model.setRinger(RingerVisual.Sound)
                "vibrate" -> model.setRinger(RingerVisual.Vibrate)
                "silent" -> model.setRinger(RingerVisual.Silent)
            }
            "ringer_access" -> askAccess(AccessScreen.Dnd, Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS)
            // A pull past the first or the last page, let go.
            "end_google" -> model.openGoogleSearch(activity)
            "end_ai" -> model.openAi(activity, "")
            "media" -> when (c.text("act")) {
                "toggle" -> model.playPause(activity)
                "next" -> model.skipTrack()
                "previous" -> model.previousTrack()
                "open" -> model.openPlayer(activity)
            }
            "query" -> query(c.text("text"))
            "pick" -> app(c)?.let { model.recordSearchPick(c.text("text"), it) }
            "send" -> send(c.text("target"), c.text("text"))
            "ask_opencode" -> ask(c)
            "mic" -> if (c.flag("on")) ears.on() else ears.off()
            "stills" -> stills.want(c.text("want"))
            "plates" -> plates.want(c.text("want"))
            "theme" -> {
                themes.choose(c.text("to"))
                // Before the buzz that follows it, so that the change is felt in the new look.
                feel.look = themes.worn.value.theme.wire
            }
            "sky" -> themes.sky(c.text("to"))
            "pet" -> pets.choose(c.text("to"))
            "extra" -> ExtrasStore(activity).set(c.text("key"), c.text("value"))
            // A line of the pet's page: where its fact comes from.
            "pet_open" -> when (c.text("to")) {
                "health" -> openPage("health")
                "look" -> route("settings", reset = true, group = "look")
                "limit" -> route("settings", reset = true, group = "home_limit")
            }
            "pet_touch" -> {
                pet.touch(c.float("x"), c.float("y"))
                if (front && pets.pet.value != Pet.OFF) feel.play(Moment.PET)
            }
            "tilt" -> tilt.listen(c.flag("on"))
            "pet_place" -> pet.place(PetPlace(c.flag("shown"), c.float("feet"), c.float("tall"), c.flag("roams"), c.float("head"), c.float("x"), c.float("suit"), c.floats("toy")))
            "buzz" -> buzz(c.text("kind"))
            "feel_try" -> if (front) feel.play(Moment.YES)
            "field" -> keys.opened(c.text("name"))
            "say" -> say(c.text("text"))
            "away" -> awaySeen()
            "copy" -> activity.getSystemService(android.content.ClipboardManager::class.java)
                .setPrimaryClip(android.content.ClipData.newPlainText("Search", c.text("text")))
            // Settings is Blood's own page, whoever asks for it.
            "classic" -> c.text("screen").let {
                if (it == "settings") route("settings", reset = true) else ClassicActivity.open(activity, it)
            }
            "line_tap" -> state.homeLines.firstOrNull { it.id == c.text("id") }?.let { line ->
                model.tapHomeLine(line.id)
                line.action?.let(lines::perform)
            }
            "line_dismiss" -> state.homeLines.firstOrNull { it.id == c.text("id") }?.let { model.dismissHomeLine(it.id) }
            "shade" -> StatusShade.expand(activity)
            "drawn" -> if (!away) {
                drawn(
                    (c["lines"] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.contentOrNull }.orEmpty(),
                    c.flag("quote"),
                )
                if (c.flag("notice")) state.peek?.let { card -> card.notice?.let { model.noticeShown(card.token, it) } }
            }
            "screen" -> {
                screen = c.text("name")
                // The name still arrives as Next leaves; only one in sight is attached.
                if (!away) ScreenSource.attach(activity, screen)
                felt.see(state, screen, away)
            }
            "skip_role" -> model.skipRole()
            "numbers" -> numbers()
            // Each handler says whether the command was its own. The name only: the fields are never logged.
            else -> if (!sessions.run(c) && !settings.run(c) && !pages.run(c) && !com.folio.launcher.next.pages.Import.run(c)) {
                Log.w("OpagentNext", "command not taken: ${c.text("do")}")
            }
        }
    }

    private fun shortcuts(app: LaunchableApp) {
        menuJob?.cancel()
        menuKey = app.key
        menu = emptyList()
        menuJob = scope.launch {
            menu = model.shortcuts(app)
            val answer = ShortcutsEvent(app.key, menu.map { ShortcutRow(it.id, it.label) })
            post(Bridge.SHORTCUTS, wireJson.encodeToString(ShortcutsEvent.serializer(), answer).toByteArray())
        }
    }

    /** Search sends every change of its field, and "" when it opens and closes. */
    private fun query(text: String) {
        ears.typed(text)
        if (text.isBlank()) {
            Shown.searches.value++
            searching = false
        } else if (!searching) {
            searching = true
            model.onSearchOpened()
        }
        model.onSearchQuery(text)
    }

    private fun send(to: String, text: String) {
        if (text.isBlank() || (leftAt != 0L && SystemClock.elapsedRealtime() - leftAt < LEAVING_MS)) return
        ears.cancel()
        val left = if (to == "music") {
            model.playMusic(activity, text)
        } else {
            // A connected OpenCode is never sent to from here: that is a session, and has its own command and checks.
            val target = searchTargets(state).firstOrNull { wire(it, state.searchOpenCode) == to } ?: return
            if (target is SearchTarget.Ai && to == "opencode") return
            model.sendTo(activity, target, text)
        }
        // Opened: Search closes. Not: it keeps the words and says so.
        if (left) {
            leftAt = SystemClock.elapsedRealtime()
            route("", reset = true, sent = true)
        } else {
            ears.failed(to)
            if (Shown.page.value == "ask") notOpened(activity)
        }
    }

    private fun ask(c: JsonObject) {
        val token = c.text("token")
        val ticket = c.text("ticket").toLongOrNull() ?: return
        if (token.isEmpty()) return
        ears.cancel()
        val number = tokens.of(token)
        val before = Doubts.sending(number, c.text("text"), search = true)
        val taken = model.askOpenCode(c.text("text"), c.text("project"), ticket, number, fromSearch = true)
        if (!taken) Doubts.undo(number, before)
    }

    /** A status that changed, for a screen reader that is on. Fixed words only: never a title, note or question. */
    private fun say(words: String) {
        val reader = activity.getSystemService(AccessibilityManager::class.java)?.isTouchExplorationEnabled == true
        @Suppress("DEPRECATION")
        if (front && reader && words.isNotEmpty()) view.announceForAccessibility(words)
    }

    private fun buzz(kind: String) {
        if (!front || feel.buzz(kind)) return
        // The classic home's own waveform, on the vibrator.
        if (kind == "play") return FolioBuzz.play(activity)
        view.performHapticFeedback(
            when (kind) {
                "tick", "look" -> HapticFeedbackConstants.CLOCK_TICK
                "press", "no" -> HapticFeedbackConstants.KEYBOARD_TAP
                "hold" -> HapticFeedbackConstants.LONG_PRESS
                "confirm", "swipe_no" -> HapticFeedbackConstants.CONFIRM
                // The app sheet come to rest open.
                "sheet" -> if (Build.VERSION.SDK_INT >= 34) HapticFeedbackConstants.GESTURE_START else HapticFeedbackConstants.KEYBOARD_TAP
                "reject" -> HapticFeedbackConstants.REJECT
                else -> return
            },
        )
    }

    private fun app(c: JsonObject): LaunchableApp? = c.text("key").let { key -> state.apps.firstOrNull { it.key == key } }

    /** Where the icon is, in points, for the opening animation to grow from. */
    private fun bounds(c: JsonObject): Rect? {
        val x = c.px("x") ?: return null
        val y = c.px("y") ?: return null
        val w = c.px("w")?.takeIf { it > 0 } ?: return null
        val h = c.px("h")?.takeIf { it > 0 } ?: return null
        return Rect(x, y, x + w, y + h)
    }

    private fun JsonObject.value(name: String) = this[name] as? JsonPrimitive
    private fun JsonObject.text(name: String) = value(name)?.contentOrNull.orEmpty()
    private fun JsonObject.int(name: String) = value(name)?.intOrNull
    private fun JsonObject.float(name: String) = value(name)?.doubleOrNull?.takeIf { it.isFinite() }?.toFloat() ?: 0f
    private fun JsonObject.floats(name: String) =
        (this[name] as? JsonArray)?.map { (it as? JsonPrimitive)?.doubleOrNull?.takeIf { v -> v.isFinite() }?.toFloat() ?: 0f }.orEmpty()
    private fun JsonObject.flag(name: String) = value(name)?.booleanOrNull == true
    private fun JsonObject.px(name: String) =
        value(name)?.doubleOrNull?.takeIf { it.isFinite() }?.let { (it * density).coerceIn(-1e6, 1e6).roundToInt() }

    private companion object {
        const val LEAVING_MS = 3_000L
    }
}
