package com.folio.launcher.next.pages

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.os.SystemClock
import android.provider.Settings
import androidx.core.net.toUri
import com.folio.launcher.FolioApp
import com.folio.launcher.HomeViewModel
import com.folio.launcher.data.BrainStatus
import com.folio.launcher.data.MotionSpeed
import com.folio.launcher.data.OpenCodeLink
import com.folio.launcher.data.RingerController
import com.folio.launcher.hub.ConfigApi
import com.folio.launcher.hub.ConfigResult
import com.folio.launcher.hub.HubConfig
import com.folio.launcher.hub.PhoneEventMonitors
import com.folio.launcher.notebook.voiceSource
import com.folio.launcher.notify.PhoneSounds
import com.folio.launcher.notify.SoundChannels
import com.folio.launcher.notify.SoundRole
import com.folio.launcher.phone.actions.HubControl
import com.folio.launcher.phone.actions.Needs
import com.folio.launcher.phone.actions.PhoneActions
import com.folio.launcher.power.shizuku.ShizukuState
import com.folio.launcher.roleRefusedWithoutAsking
import com.folio.launcher.settings.SoundPreview
import com.folio.launcher.settings.clearClipIfStill
import com.folio.launcher.settings.clipText
import com.folio.launcher.settings.hubRuntimePermissions
import com.folio.launcher.settings.hubSpecialIntent
import com.folio.launcher.settings.lineSources
import com.folio.launcher.settings.runtimeGroups
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.dropWhile
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import org.json.JSONArray
import org.json.JSONObject

/**
 * The commands of Settings. Main thread only, each one press from the interface: nothing else may call [run], so no tool,
 * hub or intent reaches a switch here. A switch is set only to the `on` the press carried. No command is logged.
 * [open] shows one of `ClassicActivity`'s screens.
 */
internal class SettingsCommands(
    private val activity: Activity,
    private val model: HomeViewModel,
    private val scope: CoroutineScope,
    private val open: (String) -> Unit,
) {
    private val app = activity.application as FolioApp
    private val preview by lazy { SoundPreview(activity.applicationContext) }
    private var jevJob: Job? = null

    /** One at a time, in the order pressed. */
    @OptIn(ExperimentalCoroutinesApi::class)
    private val disk = Dispatchers.IO.limitedParallelism(1)

    fun resumed() {
        // A dialog's result arrives before the resume: one still marked open here was lost.
        SettingsDesk.asked = emptyList()
        SettingsDesk.touch()
    }

    /** False for a command that is not Settings'. */
    fun run(c: JsonObject): Boolean {
        val name = c.text("do")
        if (name !in NAMES) {
            // The Health page's refresh stays its own; on Settings it is "Read now".
            if (name != "health_refresh" || Shown.page.value != "settings") return false
            readHealth()
            return true
        }
        SettingsDesk.change { it.copy(notice = "") }
        val on = (c["on"] as? JsonPrimitive)?.booleanOrNull
        val id = c.text("id")
        when (name) {
            "set_motion" -> MotionSpeed.entries.firstOrNull { it.name.lowercase() == c.text("to") }
                ?.let(model::setMotionSpeed)
            "set_clock" -> on?.let(model::setShowClock)
            "photo" -> when (c.text("act")) {
                "choose" -> open("photo")
                "roll" -> open("roll")
                "bing" -> model.nextBingPrint()
                "previous" -> model.previousPrint()
            }
            "classic_home" -> SettingsDesk.notice("Not yet")
            "set_default" -> setDefault()
            "set_ai" -> model.setAi(c.text("key"))
            "reset_pins" -> model.resetPins()
            "connect" -> when (c.text("which")) {
                "opencode" -> open("connect")
                "hub" -> if (!trial) open("connect_hub")
            }
            "disconnect" -> when (c.text("which")) {
                "opencode" -> model.clearOpenCode()
                "hub" -> if (!trial) app.hub.disconnect()
            }
            "sync_now" -> if (!trial) app.hub.syncNow()
            "jev_paste" -> pasteKey()
            "jev_remove" -> {
                jevJob?.cancel()
                SettingsDesk.change { it.copy(keyMissing = false) }
                model.clearOpenRouterKey()
            }
            "line_source" -> on?.let { wanted -> lineSource(id, wanted) }
            "gym_days" -> gymDays(c["days"] as? JsonArray)
            "rain" -> (c["pct"] as? JsonPrimitive)?.intOrNull?.takeIf { it in 30..90 }?.let { pct ->
                saveLines(JSONObject().put("rain_pct", pct)) { it.copy(lines = it.lines.copy(rainPct = pct)) }
            }
            "auto_file" -> on?.let { wanted ->
                save("notes", JSONObject().put("auto_file", wanted)) {
                    it.copy(notes = it.notes.copy(autoFile = wanted))
                }
            }
            "routine" -> if (!trial && on != null) write { app.routine.enable(on) }
            "places" -> if (!trial && on != null) {
                app.places.enable(on)
                SettingsDesk.touch()
            }
            "place_here" -> if (!trial && app.places.store.places.value.any { it.id == id }) open("place_$id")
            "voice" -> voice(c.text("to"))
            "tools" -> if (toolsUsable() && on != null) model.setPhoneTools(on)
            "tool" -> if (toolsUsable() && on != null) tool(c.text("name"), on)
            "tools_allow" -> if (toolsUsable()) allowTools()
            "change_undo" -> if (!trial && id.isNotEmpty()) model.undoAgentChange(id)
            "control" -> if (!trial && on != null) write {
                HubControl(app).setEnabled(on)
                PhoneEventMonitors.syncActivityTransitions(app)
            }
            "a11y" -> if (!trial && on != null) write { HubControl(app).setAccessibilityEnabled(on) }
            "shizuku" -> if (!trial && on != null) write { HubControl(app).setShizukuEnabled(on) }
            "shizuku_grant" -> if (!trial) {
                ShizukuState.requestPermission()
                SettingsDesk.touch()
            }
            "app_guard" -> if (!trial && on != null) guard(c.text("list"), c.text("pkg"), on)
            "fix" -> fix(id)
            "fix_dismiss" -> if (id == "samsung") write { SettingsDesk.dismissSamsung(app) }
            "grant" -> grant(id)
            "grant_all" -> grantAll()
            "sound_play" -> role(id)?.let { role ->
                val said = preview.play(role)
                SettingsDesk.change { it.copy(soundNotice = said) }
            }
            "sound_open" -> role(id)?.let { role ->
                start(
                    Intent(Settings.ACTION_CHANNEL_NOTIFICATION_SETTINGS)
                        .putExtra(Settings.EXTRA_APP_PACKAGE, activity.packageName)
                        .putExtra(Settings.EXTRA_CHANNEL_ID, SoundChannels.id(role)),
                )
            }
            "sounds_add" -> addSounds()
            "updates_auto" -> if (!trial && on != null) app.updates.setAutomatic(on)
            "update" -> if (!trial) update(c.text("act"))
            "diagnostics" -> if (on != null && model.state.value.diagnosticsBuiltIn) model.setDiagnostics(on)
        }
        return true
    }

    /** A permission dialog, the role dialog or a system screen opened from here closed. */
    fun answered(request: Int) {
        when (request) {
            PERMISSIONS -> {
                val asked = SettingsDesk.asked
                SettingsDesk.asked = emptyList()
                val denied = asked.filterNot(::has).toSet()
                val forGood = denied.filterNot(activity::shouldShowRequestPermissionRationale).toSet()
                SettingsDesk.change { it.copy(blocked = it.blocked - asked.toSet() + forGood) }
                // A tool whose permission was refused goes back off.
                if (!trial) {
                    for (tool in model.state.value.phoneTools.tools) {
                        if (tool.on && tool.needs.any { it in denied }) model.setPhoneTool(tool.name, false)
                    }
                    model.refreshPhonePermissions()
                    write { PhoneEventMonitors.syncActivityTransitions(app) }
                }
            }
            ROLE -> {
                model.refreshSystemState()
                val waited = SystemClock.elapsedRealtime() - roleAskedAt
                if (roleRefusedWithoutAsking(RingerController.isDefaultHome(activity), waited)) {
                    start(Intent(Settings.ACTION_HOME_SETTINGS))
                }
            }
            else -> return
        }
        SettingsDesk.touch()
    }

    private fun has(permission: String) =
        activity.checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED

    private fun write(block: () -> Unit) {
        scope.launch(disk) {
            block()
            SettingsDesk.touch()
        }
    }

    private fun start(intent: Intent) {
        runCatching { activity.startActivity(intent) }.recoverCatching { activity.startActivity(appInfo()) }
    }

    private fun appInfo() =
        Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, "package:${activity.packageName}".toUri())

    private fun ask(permissions: List<String>) {
        if (permissions.isEmpty() || SettingsDesk.asked.isNotEmpty()) return
        SettingsDesk.asked = permissions
        activity.requestPermissions(permissions.toTypedArray(), PERMISSIONS)
    }

    private fun setDefault() {
        roleAskedAt = SystemClock.elapsedRealtime()
        runCatching {
            @Suppress("DEPRECATION")
            activity.startActivityForResult(RingerController.roleIntent(activity), ROLE)
        }.onFailure { start(Intent(Settings.ACTION_HOME_SETTINGS)) }
    }

    /** The key is read from the clipboard here and goes nowhere but Opagent's own prefs. */
    private fun pasteKey() {
        val text = clipText(activity)
        val brain = model.state.value.brain
        val pasted = model.setOpenRouterKey(text)
        // Out of credit and no new key: the saved one, after a top-up.
        val retried = !pasted && brain == BrainStatus.NoCredit
        if (retried) model.retryOpenRouterKey()
        SettingsDesk.change { it.copy(keyMissing = !pasted && !retried && brain != BrainStatus.Checking) }
        if (!pasted) return
        val key = text.trim()
        jevJob?.cancel()
        jevJob = scope.launch {
            val done = model.state.map { it.brain }.dropWhile { it != BrainStatus.Checking }
                .first { it != BrainStatus.Checking }
            // A key OpenRouter refused stays on the clipboard to paste again.
            if (done == BrainStatus.Ready || done == BrainStatus.Unverified) clearClipIfStill(activity, key)
        }
    }

    private fun lineSource(source: String, on: Boolean) {
        if (lineSources.none { it.first == source }) return
        saveLines(JSONObject().put("sources", JSONObject().put(source, on))) {
            it.copy(lines = it.lines.copy(sources = it.lines.sources + (source to on)))
        }
    }

    /** Seven booleans, Monday first. */
    private fun gymDays(values: JsonArray?) {
        val flags = values?.map { (it as? JsonPrimitive)?.booleanOrNull ?: return }?.takeIf { it.size == 7 } ?: return
        val days = (1..7).filter { flags[it - 1] }
        saveLines(JSONObject().put("gym_days", JSONArray(days))) { it.copy(lines = it.lines.copy(gymDays = days)) }
    }

    private fun saveLines(patch: JSONObject, next: (HubConfig) -> HubConfig) = save("lines", patch, next)

    /** One save at a time; the slice shows the new value while it is on its way and the old one if it fails. */
    private fun save(section: String, patch: JSONObject, next: (HubConfig) -> HubConfig) {
        if (trial) return
        val base = app.hubConfig.state.value
        if (base == null || SettingsDesk.local.value.pending != null) {
            SettingsDesk.notice(if (base == null) "Needs the hub" else "Still saving")
            return
        }
        SettingsDesk.change { it.copy(pending = next(base), saving = "") }
        // Not this activity's scope: leaving Settings must not leave "Saving…" behind.
        saving.launch {
            var said = "Needs the hub"
            try {
                said = when (ConfigApi.save(app, base, section, patch)) {
                    ConfigResult.Saved -> ""
                    ConfigResult.Stale -> "Changed elsewhere — try again"
                    ConfigResult.Failed -> "Needs the hub"
                }
            } catch (e: CancellationException) {
                throw e
            } finally {
                SettingsDesk.change { it.copy(pending = null, saving = said) }
            }
        }
    }

    private fun voice(to: String) {
        if (trial || (to != "hex" && to != "hub")) return
        write {
            if (to == "hex" && voiceSource(app).component == null) return@write
            app.getSharedPreferences("notebook", 0).edit().putBoolean("hub", to == "hub").apply()
        }
    }

    private fun toolsUsable() = !trial && model.state.value.openCodeLink != OpenCodeLink.NotSet

    private fun tool(name: String, on: Boolean) {
        val phone = model.state.value.phoneTools
        val tool = phone.tools.firstOrNull { it.name == name } ?: return
        if (!phone.on) return
        val needs = tool.needs.isNotEmpty() && !tool.granted
        val forGood = tool.needs.any { it in SettingsDesk.local.value.blocked && !has(it) }
        when {
            !on -> model.setPhoneTool(name, false)
            !needs -> model.setPhoneTool(name, true)
            forGood -> {
                // No dialog left to answer: App info, and the tool stays off.
                if (tool.on) model.setPhoneTool(name, false)
                start(appInfo())
            }
            else -> {
                model.setPhoneTool(name, true)
                ask(tool.needs)
            }
        }
    }

    /** Android's own dialog is the confirmation. */
    private fun allowTools() {
        val phone = model.state.value.phoneTools
        if (!phone.on) return
        ask(phone.tools.filter { it.on && it.needs.isNotEmpty() && !it.granted }.flatMap { it.needs }.distinct())
    }

    private fun guard(list: String, pkg: String, on: Boolean) {
        if (list != "protected" && list != "messaging") return
        // Adding is picked on the native screen.
        if (on) {
            open("guard_$list")
            return
        }
        write {
            val control = HubControl(app)
            if (list == "protected") control.setProtectedApps(control.protectedApps() - pkg)
            else control.setMessagingApps(control.messagingApps() - pkg)
        }
    }

    private fun fix(id: String) {
        when (id) {
            "default_home" -> setDefault()
            "now_playing" -> grant("notification_access")
            "ranking" -> grant("usage_access")
            "background_location" -> if (!trial) grant("background_location")
            "background_wake" -> if (!trial) grant("battery")
            "exact_times" -> if (!trial) grant("exact_alarms")
            "samsung" -> if (!trial) start(appInfo())
            "notifications" -> if (!trial) notifications()
        }
    }

    private fun notifications() {
        val store = app.routine.store
        val permission = Manifest.permission.POST_NOTIFICATIONS
        if (!has(permission) && !store.askedForNotifications) {
            store.askedForNotifications = true
            ask(listOf(permission))
        } else {
            start(
                Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                    .putExtra(Settings.EXTRA_APP_PACKAGE, activity.packageName),
            )
        }
    }

    /** One runtime group, one special access, or what one hub action is missing (`action:<id>`). */
    private fun grant(id: String) {
        val declared = SettingsDesk.declared(activity)
        val own = "package:${activity.packageName}".toUri()
        val blocked = SettingsDesk.local.value.blocked
        fun runtime(permissions: List<String>) {
            val missing = permissions.filter { it in declared && !has(it) }
            if (missing.any { it in blocked }) start(appInfo()) else ask(missing)
        }
        val group = runtimeGroups().firstOrNull { SettingsDesk.permId(it.title) == id }
        when {
            group != null -> runtime(group.permissions)
            id == "background_location" -> {
                val fine = listOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION)
                if (Manifest.permission.ACCESS_BACKGROUND_LOCATION !in declared) return
                if (fine.all(::has)) start(appInfo()) else runtime(fine)
            }
            id == "notification_access" -> start(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
            id == "usage_access" -> start(Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS))
            id == "dnd" -> start(Intent(Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS))
            id == "overlay" -> start(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, own))
            id == "write_settings" -> start(Intent(Settings.ACTION_MANAGE_WRITE_SETTINGS, own))
            id == "exact_alarms" -> start(Intent(Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM, own))
            id == "battery" -> {
                if (Manifest.permission.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS !in declared) return
                runCatching { activity.startActivity(Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, own)) }
                    .recoverCatching { start(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS)) }
            }
            id == "default_home" -> setDefault()
            trial -> return
            id == "app_info" -> start(appInfo())
            id == "a11y_settings" -> start(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
            id == "shizuku_get" -> start(Intent(Intent.ACTION_VIEW, "https://shizuku.rikka.app/".toUri()))
            id.startsWith("action:") -> {
                val action = PhoneActions.all().firstOrNull { it.id == id.removePrefix("action:") } ?: return
                val missing = action.needs(activity)
                val permissions = hubRuntimePermissions(missing)
                if (permissions.isNotEmpty()) {
                    runtime(permissions)
                } else if (missing.firstOrNull() == Needs.HOME_ROLE) {
                    // The role dialog closes at once unless it is opened for a result.
                    setDefault()
                } else {
                    missing.firstOrNull()?.let { hubSpecialIntent(activity, it) }?.let(::start)
                }
            }
        }
    }

    private fun grantAll() {
        val declared = SettingsDesk.declared(activity)
        val missing = runtimeGroups().flatMap { it.permissions }.distinct().filter { it in declared && !has(it) }
        val blocked = SettingsDesk.local.value.blocked
        // Android answers nothing for these any more: only App info can.
        if (missing.isNotEmpty() && missing.all { it in blocked }) start(appInfo()) else ask(missing - blocked)
    }

    private fun role(id: String) = SoundRole.entries.firstOrNull { it.wire == id }

    private fun addSounds() {
        if (SettingsDesk.local.value.adding) return
        SettingsDesk.change { it.copy(adding = true, added = "") }
        val context = activity.applicationContext
        saving.launch {
            var said = ""
            try {
                said = PhoneSounds.addAll(context).line
            } finally {
                SettingsDesk.change { it.copy(adding = false, added = said) }
            }
        }
    }

    private fun readHealth() {
        if (SettingsDesk.local.value.reading) return
        SettingsDesk.change { it.copy(reading = true, healthNote = "") }
        val reader = app.healthReader
        saving.launch {
            var note = ""
            try {
                withContext(Dispatchers.IO) { reader.read(System.currentTimeMillis()) }
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                note = "Could not read Health Connect."
            } finally {
                SettingsDesk.change { it.copy(reading = false, healthNote = note, tick = it.tick + 1) }
            }
        }
    }

    private fun update(act: String) {
        when (act) {
            "check" -> app.updates.checkNow()
            "download" -> app.updates.download()
            "install" -> when {
                // The live system permission, not the last install ask's latch.
                !runCatching { activity.packageManager.canRequestPackageInstalls() }.getOrDefault(false) ->
                    start(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, "package:${activity.packageName}".toUri()))
                app.updates.panel.value.needsConfirm -> app.updates.confirm(
                    canLaunch = { !activity.isDestroyed && activity.hasWindowFocus() },
                ) { confirm -> runCatching { activity.startActivity(confirm) }.isSuccess }
                else -> app.updates.install()
            }
        }
    }

    private fun JsonObject.text(name: String) = (this[name] as? JsonPrimitive)?.contentOrNull.orEmpty()

    private companion object {
        /** Request codes, apart from the pages' own. */
        const val PERMISSIONS = 31
        const val ROLE = 32

        var roleAskedAt = 0L

        /** For work that must finish and clear its "busy" even if the screen goes. */
        val saving = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)

        val NAMES = setOf(
            "set_motion", "set_clock", "photo", "classic_home", "set_default", "set_ai", "reset_pins", "connect",
            "disconnect", "sync_now", "jev_paste", "jev_remove", "line_source", "gym_days", "rain", "auto_file",
            "routine", "places", "place_here", "voice", "tools", "tool", "tools_allow", "change_undo", "control", "a11y",
            "shizuku", "shizuku_grant", "app_guard", "fix", "fix_dismiss", "grant", "grant_all", "sound_play",
            "sound_open", "sounds_add", "updates_auto", "update", "diagnostics",
        )
    }
}
