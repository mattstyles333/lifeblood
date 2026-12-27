package com.folio.launcher.next.pages

import com.folio.launcher.quiet.QuietStore
import android.Manifest
import android.app.Activity
import android.app.AlarmManager
import android.app.NotificationManager
import android.content.Context
import android.content.pm.PackageManager
import android.location.Location
import android.os.Build
import android.os.PowerManager
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.HealthConnectFeatures
import androidx.health.connect.client.permission.HealthPermission
import com.folio.launcher.BuildConfig
import com.folio.launcher.FolioApp
import com.folio.launcher.HomeViewModel
import android.icu.text.BreakIterator
import com.folio.launcher.data.BrainStatus
import com.folio.launcher.data.HomeStyle
import com.folio.launcher.data.HomeUiState
import com.folio.launcher.data.MotionSpeed
import com.folio.launcher.data.OpenCodeLink
import com.folio.launcher.data.Ranking
import com.folio.launcher.health.HealthReader
import com.folio.launcher.health.HealthStatus
import com.folio.launcher.hub.HubConfig
import com.folio.launcher.hub.HubText
import com.folio.launcher.next.Extras
import com.folio.launcher.next.ExtrasStore
import com.folio.launcher.notebook.voiceSource
import com.folio.launcher.notify.SoundChannels
import com.folio.launcher.notify.SoundRole
import com.folio.launcher.phone.actions.HubControl
import com.folio.launcher.phone.actions.Needs
import com.folio.launcher.phone.actions.PhoneActions
import com.folio.launcher.places.background
import com.folio.launcher.places.distance
import com.folio.launcher.places.precise
import com.folio.launcher.power.a11y.NEED_ACCESSIBILITY_TOGGLE
import com.folio.launcher.power.a11y.NEED_MODULE_ACCESSIBILITY
import com.folio.launcher.power.a11y.OpagentAccessibilityService
import com.folio.launcher.power.shizuku.NEED_MODULE_SHIZUKU
import com.folio.launcher.power.shizuku.NEED_SHIZUKU
import com.folio.launcher.power.shizuku.NEED_SHIZUKU_PERMISSION
import com.folio.launcher.power.shizuku.ShizukuState
import com.folio.launcher.routine.todayRows
import com.folio.launcher.settings.DIAGNOSTICS_PRIVACY
import com.folio.launcher.settings.PERMISSION_ROWS
import com.folio.launcher.settings.actionTimeLabel
import com.folio.launcher.settings.away
import com.folio.launcher.settings.changeTimeLabel
import com.folio.launcher.settings.hexWhy
import com.folio.launcher.settings.hubGrantable
import com.folio.launcher.settings.jevWords
import com.folio.launcher.settings.lastReadLabel
import com.folio.launcher.settings.lastReadLine
import com.folio.launcher.settings.lineSources
import com.folio.launcher.settings.phoneToolsStatus
import com.folio.launcher.settings.placeWhere
import com.folio.launcher.settings.routineSummary
import com.folio.launcher.settings.runtimeGroups
import com.folio.launcher.settings.words
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.conflate
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.emptyFlow
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.flowOn
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.merge
import kotlinx.coroutines.flow.onStart
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

// Slice 23, Settings. Text is ready to draw; "", an empty list or a null object means don't draw. No key, address,
// password, token or host name ever goes in here.

@Serializable
internal data class FixRow(val id: String, val label: String, val detail: String, val action: String)

@Serializable
internal data class PhotoBlock(val note: String, val rollSize: Int, val rollMax: Int, val hasPrevious: Boolean, val busy: Boolean)

@Serializable
internal data class LookBlock(val clock: Boolean, val motion: String, val classic: Boolean, val photo: PhotoBlock)

@Serializable
internal data class KeyLabel(val key: String, val label: String)

@Serializable
internal data class AiChoice(val key: String, val label: String, val on: Boolean)

@Serializable
internal data class HomeBlock(
    val isDefault: Boolean,
    val aiLabel: String,
    val ais: List<AiChoice>,
    val hidden: List<KeyLabel>,
    val sessions: Boolean,
    val openCodeSet: Boolean,
    val usageAccess: Boolean,
    val mediaAccess: Boolean,
)

/** [state] is "not_set", "checking", "ok", "refused" or "unreachable". */
@Serializable
internal data class OpenCodeRow(val set: Boolean, val status: String, val ok: Boolean, val state: String)

@Serializable
internal data class HubRow(val set: Boolean, val status: String, val syncing: Boolean, val notice: String)

@Serializable
internal data class JevRow(val state: String, val status: String)

@Serializable
internal data class LinksBlock(val openCode: OpenCodeRow, val hub: HubRow?, val jev: JevRow)

@Serializable
internal data class SourceRow(val id: String, val label: String, val on: Boolean)

@Serializable
internal data class TodayRow(val label: String, val detail: String)

@Serializable
internal data class RoutineRow(
    val on: Boolean,
    val summary: String,
    val today: List<TodayRow>,
    val exact: String,
    val notices: String,
)

@Serializable
internal data class PlaceRow(val id: String, val label: String, val detail: String)

@Serializable
internal data class PlacesBlock(val on: Boolean, val where: String, val rows: List<PlaceRow>)

@Serializable
internal data class DayBlock(
    val why: String,
    val saving: String = "",
    /** A save is on its way: [saving] also holds why the last one failed. */
    val busy: Boolean = false,
    val sources: List<SourceRow> = emptyList(),
    val gymDays: List<Boolean> = emptyList(),
    val rainPct: Int = 60,
    val autoFile: Boolean = false,
    val routine: RoutineRow? = null,
    val places: PlacesBlock? = null,
    val noHub: Boolean = false,
    val voice: String = "",
    val voiceWhy: String = "",
)

/** [needs] is "" when nothing is missing. [waiting] is stored on, and not live until its permission is granted. */
@Serializable
internal data class ToolRow(val name: String, val title: String, val detail: String, val on: Boolean, val needs: String, val waiting: Boolean)

@Serializable
internal data class ToolsBlock(val on: Boolean, val status: String, val rows: List<ToolRow>, val lacking: Int)

/** `id` is "" for a change already undone. */
@Serializable
internal data class ChangeRow(val id: String, val label: String, val time: String)

@Serializable
internal data class ModuleRow(val on: Boolean, val status: String)

@Serializable
internal data class ShizukuRow(val on: Boolean, val status: String, val action: String)

@Serializable
internal data class GuardRow(val pkg: String, val label: String)

/**
 * [missing] is "" when the hub can run it, else what it needs in words; [grantable] means `grant {id:"action:<id>"}`
 * does something. [access] names what it lacks, as the permission rows' ids.
 */
@Serializable
internal data class ActionRow(
    val id: String,
    val label: String,
    val missing: String,
    val grantable: Boolean,
    val access: List<String>,
)

@Serializable
internal data class RecentRow(val label: String, val time: String)

@Serializable
internal data class ControlBlock(
    val on: Boolean,
    val a11y: ModuleRow,
    val shizuku: ShizukuRow,
    val protected: List<GuardRow>,
    val messaging: List<GuardRow>,
    val actions: List<ActionRow>,
    val recent: List<RecentRow>,
)

@Serializable
internal data class AgentsBlock(val tools: ToolsBlock?, val changes: List<ChangeRow>, val control: ControlBlock?)

@Serializable
internal data class PermRow(val id: String, val label: String, val detail: String, val granted: Boolean, val blocked: Boolean, val partial: Boolean = false)

@Serializable
internal data class GrantedRow(val label: String, val granted: Boolean)

@Serializable
internal data class HealthBlock(
    val why: String,
    val status: String,
    val rows: List<GrantedRow>,
    val last: String,
    val reading: Boolean,
)

@Serializable
internal data class RoleRow(val id: String, val label: String, val off: Boolean)

@Serializable
internal data class SoundsBlock(
    val notice: String, val roles: List<RoleRow>, val adding: Boolean, val added: String,
    /** Why notifications can't show, "" when they can: command `fix` with `notifications`. */
    val blocked: String,
    /** The sleep window (`quiet/Quiet.kt`). */
    val quiet: Boolean, val from: String, val until: String,
)

@Serializable
internal data class UpdatesBlock(
    val auto: Boolean,
    val status: String,
    val busy: Boolean,
    val canCheck: Boolean,
    val canDownload: Boolean,
    val canInstall: Boolean,
)

@Serializable
internal data class DiagnosticsBlock(val on: Boolean, val builtIn: Boolean, val text: String)

@Serializable
internal data class AboutBlock(val updates: UpdatesBlock?, val diagnostics: DiagnosticsBlock)

@Serializable
internal data class CountRow(val pkg: String, val label: String, val on: Boolean)

/** [watch] is "exact" (Accessibility), "usage" or "none"; [why] says why there is no switch. */
@Serializable
internal data class LimitBlock(
    val why: String,
    val on: Boolean = false,
    val minutes: Int = 9,
    val apps: List<CountRow> = emptyList(),
    val watch: String = "none",
)

/** [Extras] with its own names, the finished features in [ready], and what only the phone knows. */
@Serializable
internal data class ExtrasBlock(
    val ready: List<String>,
    val bedsideLook: String,
    val bedsideNext: Boolean,
    val bedsideAlarm: Boolean,
    val bedsideCharge: Boolean,
    val mech: Boolean,
    val mechAt: Int,
    val away: Boolean,
    val awayAfter: Int,
    val feel: String,
    val feelSound: Boolean,
    val seasons: Boolean,
    val specialDays: Boolean,
    val birthdays: Boolean,
    val lockScreen: Boolean,
    val voyageView: String,
    val weatherInScene: Boolean,
    val musicInScene: Boolean,
    val moving: String,
    /** Android's screen saver is on and is ours. */
    val chosen: Boolean,
    /** Why the lock screen's picture could not be set. */
    val why: String,
)

@Serializable
internal data class SettingsSlice(
    val trial: Boolean,
    val version: String,
    /** Why the last press was refused. */
    val notice: String,
    val fix: List<FixRow>,
    val look: LookBlock,
    @SerialName("home") val home: HomeBlock,
    val links: LinksBlock,
    val day: DayBlock,
    val agents: AgentsBlock,
    val perms: List<PermRow>,
    val health: HealthBlock,
    val sounds: SoundsBlock?,
    val about: AboutBlock,
    val limit: LimitBlock,
    val extras: ExtrasBlock,
)

/** What Settings remembers between presses. It outlives the activity, so a dialog's answer finds it. */
internal object SettingsDesk {
    private const val ROUTINE_ITEMS = 50
    private const val ROUTINE_TITLE = 200

    data class Local(
        val tick: Int = 0,
        val notice: String = "",
        /** The config as it will be, while a save is on its way. */
        val pending: HubConfig? = null,
        val saving: String = "",
        val keyMissing: Boolean = false,
        val soundNotice: String = "",
        val adding: Boolean = false,
        val added: String = "",
        val reading: Boolean = false,
        val healthNote: String = "",
        /** Permissions Android refused without asking. */
        val blocked: Set<String> = emptySet(),
        /** The last reads of what is too slow for a rebuild; null until the first. */
        val fix: Location? = null,
        val health: Result<HealthStatus>? = null,
    )

    /** One permission request: [tool] is the tool that press wants on, [wasOn] how it was stored before. */
    data class Ask(val permissions: List<String>, val tool: String?, val wasOn: Boolean, val at: Long)

    val local = MutableStateFlow(Local())

    /** The last request not yet answered, and whether its dialog is still up. Main thread only. */
    var asked: Ask? = null
    var dialogOpen = false

    fun change(edit: (Local) -> Local) = local.update(edit)

    /** Off Settings: nothing said or read there is still true next time. */
    private fun leave() = change {
        Local(tick = it.tick, pending = it.pending, adding = it.adding, reading = it.reading)
    }

    /** Reads on each of [triggers], apart from the rebuild, so a slow read holds nothing back. */
    private fun <T> reads(triggers: Flow<Any?>, read: suspend () -> T, keep: (Local, T) -> Local): Flow<Nothing> = flow {
        triggers.conflate().collect {
            val value = read()
            change { keep(it, value) }
        }
    }

    /** Something outside this app's flows may have changed: read again. */
    fun touch() = change { it.copy(tick = it.tick + 1) }

    fun notice(text: String) = change { it.copy(notice = text, tick = it.tick + 1) }

    private const val FIX_TIMEOUT_MS = 3_000L
    private const val PREFS = "next_settings"
    private const val SAMSUNG = "samsung_dismissed"

    private fun prefs(context: Context) = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun samsungDismissed(context: Context) = prefs(context).getBoolean(SAMSUNG, false)

    fun dismissSamsung(context: Context) {
        prefs(context).edit().putBoolean(SAMSUNG, true).apply()
        touch()
    }

    /** The permissions this app's own manifest has: no other can be asked for, so no row offers it. */
    fun declared(context: Context): Set<String> = runCatching {
        context.packageManager.getPackageInfo(context.packageName, PackageManager.GET_PERMISSIONS)
            .requestedPermissions?.toSet()
    }.getOrNull().orEmpty()

    /** Settings is read only while it is on screen, and off the main thread. */
    @OptIn(ExperimentalCoroutinesApi::class)
    fun slices(model: HomeViewModel): Flow<SettingsSlice> = Shown.active("settings").flatMapLatest { on ->
        if (!on) {
            leave()
            return@flatMapLatest emptyFlow()
        }
        val app = model.getApplication<FolioApp>()
        val others = buildList<Flow<Any?>> {
            add(local)
            add(app.hubConfig.state)
            add(HealthDesk.granted)
            add(ExtrasStore(app).state)
            add(ExtrasStore.lockWhy)
            if (!trial) {
                add(app.hub.status)
                add(app.push.state)
                add(app.updates.panel)
                add(app.places.store.enabled)
                add(app.places.store.current)
                add(app.places.store.places)
                add(app.routine.store.revision)
                add(ShizukuState.statusFlow)
            }
        }
        val slices = combine(model.state, merge(*others.toTypedArray())) { state, _ -> state }
            .onStart { if (!trial) runCatching { SoundChannels.ensure(app) } }
            .conflate()
            .map { slice(app, it, local.value) }
        val tick = local.map { it.tick }.distinctUntilChanged()
        val health = reads(merge(tick, HealthDesk.granted), {
            try {
                Result.success(app.healthReader.status())
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                Result.failure(e)
            }
        }) { now, read ->
            now.copy(health = read)
        }
        val places = app.places.store
        val fix = if (trial) emptyFlow() else reads(
            merge(tick, places.current, places.places),
            { if (app.precise()) withTimeoutOrNull(FIX_TIMEOUT_MS) { app.places.fix(false) } else null },
        ) { now, read -> now.copy(fix = read) }
        merge(slices, health, fix).flowOn(Dispatchers.IO)
    }

    private fun slice(app: FolioApp, s: HomeUiState, now: Local): SettingsSlice {
        val declared = declared(app)
        return SettingsSlice(
            trial = trial,
            version = "${BuildConfig.APP_NAME} ${s.versionName} (${BuildConfig.VERSION_CODE})",
            notice = now.notice,
            fix = fixes(app, s, declared),
            look = look(s),
            home = home(s),
            links = links(app, s, now),
            day = day(app, s, now),
            agents = agents(app, s),
            perms = perms(app, declared, now.blocked),
            health = health(app, declared, now),
            sounds = if (trial) null else sounds(app, now),
            about = about(app, s),
            limit = limit(app, s),
            extras = extras(app),
        )
    }

    private fun extras(app: FolioApp): ExtrasBlock {
        val e = ExtrasStore(app).state.value
        return ExtrasBlock(
            ready = Extras.READY.toList(),
            bedsideLook = e.bedsideLook,
            bedsideNext = e.bedsideNext,
            bedsideAlarm = e.bedsideAlarm,
            bedsideCharge = e.bedsideCharge,
            mech = e.mech,
            mechAt = e.mechAt,
            away = e.away,
            awayAfter = e.awayAfter,
            feel = e.feel,
            feelSound = e.feelSound,
            seasons = e.seasons,
            specialDays = e.specialDays,
            birthdays = e.birthdays,
            lockScreen = e.lockScreen,
            voyageView = e.voyageView,
            weatherInScene = e.weatherInScene,
            musicInScene = e.musicInScene,
            moving = e.moving,
            chosen = ExtrasStore.screenSaver(app),
            why = ExtrasStore.lockWhy.value,
        )
    }

    private fun limit(app: FolioApp, s: HomeUiState): LimitBlock {
        val store = app.limit?.store ?: return LimitBlock(if (trial) "Comes with Lifeblood 3.0." else "Not available now.")
        val counted = store.counted()
        val listed = store.listed()
        return LimitBlock(
            why = "",
            on = store.on,
            minutes = store.minutes,
            apps = s.apps.filter { it.packageName in listed }
                .distinctBy { it.packageName }
                .sortedWith(compareBy(Ranking.labelOrder()) { it.label })
                .map { CountRow(it.packageName, it.label, it.packageName in counted) },
            watch = when {
                OpagentAccessibilityService.isBound() -> "exact"
                Needs.hasUsageAccess(app) -> "usage"
                else -> "none"
            },
        )
    }

    private fun granted(context: Context, permission: String) =
        context.checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED

    private fun batteryExempt(context: Context) = runCatching {
        context.getSystemService(PowerManager::class.java)?.isIgnoringBatteryOptimizations(context.packageName) == true
    }.getOrDefault(false)

    private fun exactAlarms(context: Context) = runCatching {
        context.getSystemService(AlarmManager::class.java)?.canScheduleExactAlarms() == true
    }.getOrDefault(false)

    private fun fixes(app: FolioApp, s: HomeUiState, declared: Set<String>): List<FixRow> = buildList {
        if (!s.isDefaultHome) add(FixRow("default_home", "Set as default launcher", "${BuildConfig.APP_NAME} isn't Home yet", "Set"))
        if (!s.hasNowPlayingAccess) {
            add(
                FixRow(
                    "now_playing", "Now playing",
                    "Allow notification access so ${BuildConfig.APP_NAME} can see what’s playing. Switch greyed out? " +
                        "Settings › Apps › ${BuildConfig.APP_NAME} › ⋮ › Allow restricted settings.",
                    "Allow",
                ),
            )
        }
        if (!s.hasUsageAccess) {
            add(FixRow("ranking", "Better ranking", "Without this, ranking is only apps you open from ${BuildConfig.APP_NAME}", "Allow"))
        }
        // Everything below serves the hub, places or nudges, none of which the trial has.
        if (trial) return@buildList
        val hub = app.hub.status.value.configured
        if (hub && app.places.store.enabled.value && !app.background()) {
            add(FixRow("background_location", "Background location", "Needed to notice when you arrive", "Allow"))
        }
        if (hub && !batteryExempt(app)) {
            add(FixRow("background_wake", "Background wake", "So a hub push can wake ${BuildConfig.APP_NAME}", "Allow"))
        }
        if (hub && Build.MANUFACTURER.equals("samsung", ignoreCase = true) && !samsungDismissed(app)) {
            add(
                FixRow(
                    "samsung", "Never auto sleeping apps",
                    "Samsung: add ${BuildConfig.APP_NAME} in Settings › Battery › Background usage limits", "App info",
                ),
            )
        }
        if (app.routine.store.enabled && !exactAlarms(app)) {
            add(FixRow("exact_times", "Exact times", "Nudges can be up to ~10 min late", "Allow"))
        }
        val notices = app.getSystemService(NotificationManager::class.java)
        if (Manifest.permission.POST_NOTIFICATIONS in declared && notices?.areNotificationsEnabled() == false) {
            add(FixRow("notifications", "Notifications", "Reminders and send approvals can't show", "Allow"))
        }
    }

    private fun look(s: HomeUiState) = LookBlock(
        clock = s.showClock,
        motion = when (s.motionSpeed) {
            MotionSpeed.Calm -> "calm"
            MotionSpeed.Normal -> "normal"
            MotionSpeed.Lively -> "lively"
        },
        classic = false,
        photo = PhotoBlock(
            note = s.wallpaperCaption.ifEmpty { s.rollNote },
            rollSize = s.rollSize,
            rollMax = com.folio.launcher.data.PrintController.ROLL_MAX,
            hasPrevious = s.hasPreviousPrint,
            busy = s.wallpaperBusy,
        ),
    )

    private fun home(s: HomeUiState) = HomeBlock(
        isDefault = s.isDefaultHome,
        aiLabel = s.aiLabel,
        ais = s.aiInstalled.map { AiChoice(it.name, it.label, s.aiPackage in it.packages) },
        hidden = s.apps.filter { it.packageName in s.hiddenPackages }
            .distinctBy { it.packageName }
            .sortedWith(compareBy(Ranking.labelOrder()) { it.label })
            .map { KeyLabel(it.key, it.label) },
        sessions = s.homeStyle == HomeStyle.Sessions,
        openCodeSet = s.openCodeLink != OpenCodeLink.NotSet,
        usageAccess = s.hasUsageAccess,
        mediaAccess = s.hasNowPlayingAccess,
    )

    private fun links(app: FolioApp, s: HomeUiState, now: Local): LinksBlock {
        val link = s.openCodeLink
        val status = if (trial) null else app.hub.status.value
        return LinksBlock(
            openCode = OpenCodeRow(
                set = link != OpenCodeLink.NotSet,
                status = when (link) {
                    OpenCodeLink.NotSet -> ""
                    OpenCodeLink.Checking -> "Checking…"
                    OpenCodeLink.Ok -> s.openCodeSummary
                    OpenCodeLink.Unauthorized -> "It refused the password."
                    OpenCodeLink.Unreachable -> "It isn't answering."
                },
                ok = link == OpenCodeLink.Ok,
                state = when (link) {
                    OpenCodeLink.NotSet -> "not_set"
                    OpenCodeLink.Checking -> "checking"
                    OpenCodeLink.Ok -> "ok"
                    OpenCodeLink.Unauthorized -> "refused"
                    OpenCodeLink.Unreachable -> "unreachable"
                },
            ),
            hub = status?.let {
                var line = HubText.statusLine(it, System.currentTimeMillis())
                if (it.configured) line += "\n${app.push.state.value.text}"
                HubRow(it.configured, line, it.syncing, "")
            },
            jev = JevRow(
                state = if (now.keyMissing) "no_clip" else when (s.brain) {
                    BrainStatus.Off -> "off"
                    BrainStatus.Checking -> "checking"
                    BrainStatus.Ready -> "ready"
                    BrainStatus.Unverified -> "unverified"
                    BrainStatus.Rejected -> "rejected"
                    BrainStatus.NoCredit -> "no_credit"
                    BrainStatus.Refused -> "refused"
                    BrainStatus.Kept -> "kept"
                },
                status = jevWords(s.brain, now.keyMissing),
            ),
        )
    }

    private fun day(app: FolioApp, s: HomeUiState, now: Local): DayBlock {
        if (trial) return DayBlock(why = TRIAL_WHY)
        val base = app.hubConfig.state.value
        val shown = now.pending ?: base
        val lines = shown?.lines ?: HubConfig.Lines()
        val voice = voiceSource(app)
        val hub = app.hub.status.value.configured
        return DayBlock(
            why = if (base == null) "Needs the hub" else "",
            saving = if (now.pending != null) "Saving…" else now.saving,
            busy = now.pending != null,
            sources = lineSources.map { (id, title, _) -> SourceRow(id, title, lines.enabled(id)) },
            gymDays = (1..7).map { it in lines.gymDays },
            rainPct = lines.rainPct,
            autoFile = shown?.notes?.autoFile == true,
            routine = routine(app, hub, base),
            noHub = !hub,
            places = places(app, hub && base != null, now.fix),
            voice = if (voice.hex == null) "hub" else "hex",
            voiceWhy = if (voice.component == null) hexWhy(voice.installed) else "",
        )
    }

    private fun routine(app: FolioApp, hub: Boolean, config: HubConfig?) = RoutineRow(
        on = app.routine.store.enabled,
        summary = routineSummary(hub, config?.routine),
        today = config?.let { app.routine.todayRows(it) }.orEmpty().capped(ROUTINE_ITEMS)
            .map { (label, detail) -> TodayRow(label.whole(ROUTINE_TITLE), detail) },
        exact = if (app.routine.exact()) "Allowed" else "Nudges can be up to ~10 min late — tap to allow exact times",
        notices = if (app.routine.allowed()) "Allowed" else "Tap to allow",
    )

    /** At most [n] rows in their order: done ones give way first, so none still to come is cut while one stays. */
    private fun List<Pair<String, String>>.capped(n: Int): List<Pair<String, String>> {
        var over = size - n
        return filterNot { (_, detail) -> over > 0 && detail.endsWith("Done ✓") && over-- > 0 }.take(n)
    }

    /** At most [n] units, never part of a character, a joined emoji included. */
    private fun String.whole(n: Int): String {
        if (length <= n) return this
        val characters = BreakIterator.getCharacterInstance()
        characters.setText(this)
        return substring(0, characters.preceding(n + 1).coerceAtLeast(0))
    }

    private fun places(app: FolioApp, connected: Boolean, fix: Location?): PlacesBlock? {
        if (!connected) return null
        val precise = app.precise()
        val places = app.places.store.places.value
        val current = app.places.current.value
        val config = app.hubConfig.state.value
        return PlacesBlock(
            on = app.places.store.enabled.value,
            where = placeWhere(precise, app.background(), places.find { it.id == current }?.name),
            rows = places.map { place ->
                val detail = if (place.lat == null && place.id == "home") {
                    "Not set — tap here when you're home"
                } else {
                    listOfNotNull(
                        fix?.takeIf { precise }?.let(place::distance)?.away(),
                        config?.profiles?.find { it.place == place.id }.words(),
                    ).joinToString(" · ")
                }
                PlaceRow(place.id, "${place.id.replaceFirstChar(Char::uppercase)} is here", detail)
            },
        )
    }

    private fun agents(app: FolioApp, s: HomeUiState): AgentsBlock {
        // In the trial Opagent itself answers for this phone, and the hub controls nothing here.
        if (trial) return AgentsBlock(null, emptyList(), null)
        val phone = s.phoneTools
        val set = s.openCodeLink != OpenCodeLink.NotSet
        return AgentsBlock(
            tools = ToolsBlock(
                on = phone.on,
                lacking = if (!set || !phone.on) 0 else phone.tools.count { it.on && it.needs.isNotEmpty() && !it.granted },
                status = phoneToolsStatus(s.openCodeLink, phone),
                rows = if (!set) {
                    emptyList()
                } else {
                    phone.tools.map { tool ->
                        val needs = tool.needs.isNotEmpty() && !tool.granted
                        ToolRow(
                            name = tool.name,
                            title = tool.title,
                            detail = toolDetail(tool.name, tool.description) + "\n" +
                                if (needs) "Needs permission: tap to allow" else lastReadLabel(app, tool.lastReadAtMs),
                            on = tool.on && !needs,
                            needs = if (needs) "Needs permission" else "",
                            waiting = tool.on && needs,
                        )
                    }
                },
            ),
            changes = s.agentChanges.map {
                ChangeRow(
                    id = if (it.undone) "" else it.id,
                    label = changeWords(it.line).let { line -> if (it.undone) "$line · undone" else line },
                    time = changeTimeLabel(app, it.atMs),
                )
            },
            control = control(app),
        )
    }

    private fun control(app: FolioApp): ControlBlock {
        val control = HubControl(app)
        val shizuku = ShizukuState.status().wire
        val shizukuOn = control.shizukuEnabled()
        fun guards(packages: Set<String>) =
            packages.map { GuardRow(it, control.label(it)) }.sortedBy { it.label.lowercase() }
        return ControlBlock(
            on = control.enabled(),
            a11y = ModuleRow(control.accessibilityEnabled(), OpagentAccessibilityService.statusLabel(app)),
            shizuku = ShizukuRow(
                on = shizukuOn,
                status = if (shizukuOn) ShizukuState.statusLabel() else "Off. " + when (shizuku) {
                    "ready" -> "Shizuku is ready."
                    "denied" -> "Shizuku hasn't allowed ${BuildConfig.APP_NAME}."
                    else -> "Shizuku isn't running."
                },
                action = when (shizuku) {
                    "ready" -> "Ready · Shizuku permission is granted"
                    "denied" -> "Tap to ask Shizuku for permission"
                    else -> "Start Shizuku first, then tap to grant"
                },
            ),
            protected = guards(control.protectedApps()),
            messaging = guards(control.messagingApps()),
            actions = PhoneActions.all().map { action ->
                val missing = action.needs(app)
                ActionRow(
                    id = action.id,
                    label = actionTitle(action.id),
                    missing = needsWords(missing),
                    grantable = missing.any(::hubGrantable),
                    access = missing.mapNotNull(::needAccess).distinct(),
                )
            },
            recent = control.recent().map {
                RecentRow(actionTitle(it.id), "${resultWords(it.result)} · ${actionTimeLabel(app, it.atMs)}")
            },
        )
    }

    private fun perms(app: FolioApp, declared: Set<String>, blocked: Set<String>): List<PermRow> = buildList {
        for (group in runtimeGroups()) {
            val asks = group.permissions.filter { it in declared }
            if (asks.isEmpty()) continue
            val missing = asks.filterNot { granted(app, it) }
            val stuck = missing.any { it in blocked }
            val detail = if (!stuck) group.explanation else
                "Android blocked this; open App info › ⋮ › Allow restricted settings, then try again"
            val partial = !stuck && missing.isNotEmpty() && missing.size < asks.size
            add(PermRow(permId(group.title), group.title, detail, missing.isEmpty(), stuck, partial))
        }
        fun special(permission: String?, id: String, label: String, detail: String, granted: () -> Boolean) {
            if (permission == null || permission in declared) {
                add(PermRow(id, label, detail, runCatching(granted).getOrDefault(false), false))
            }
        }
        special(
            Manifest.permission.ACCESS_BACKGROUND_LOCATION, "background_location", "Location all the time",
            "Background syncs can include location.",
        ) { app.background() }
        special(null, "notification_access", "Notification access", "Read what's playing and your notifications. Phone tools and hub control can give agents their titles and text.") {
            Needs.hasNotificationListener(app)
        }
        special(Manifest.permission.PACKAGE_USAGE_STATS, "usage_access", "Usage access", "Count app opens and time in apps for ranking. Phone tools and hub control can give agents today's minutes and the last app used.") {
            Needs.hasUsageAccess(app)
        }
        special(Manifest.permission.ACCESS_NOTIFICATION_POLICY, "dnd", "Do Not Disturb access", "Let Silent switch Do Not Disturb. Hub control can switch it too.") {
            Needs.hasDndAccess(app)
        }
        special(
            Manifest.permission.SYSTEM_ALERT_WINDOW, "overlay", "Display over other apps",
            "Allow overlays; declared for the all-permissions ask, no overlay is drawn yet.",
        ) { android.provider.Settings.canDrawOverlays(app) }
        special(Manifest.permission.WRITE_SETTINGS, "write_settings", "Modify system settings", "Let agents change the screen brightness.") {
            Needs.hasWriteSettings(app)
        }
        special(Manifest.permission.SCHEDULE_EXACT_ALARM, "exact_alarms", "Exact alarms", "Deliver routine nudges at their exact time.") {
            exactAlarms(app)
        }
        special(
            Manifest.permission.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, "battery", "Battery optimisation",
            "Exempt ${BuildConfig.APP_NAME} so hub pushes can wake it for a sync.",
        ) { batteryExempt(app) }
        special(null, "default_home", "Default Home", "Make ${BuildConfig.APP_NAME} the home app so background starts are allowed.") {
            com.folio.launcher.data.RingerController.isDefaultHome(app)
        }
    }

    /** The agent-facing description names settings as agents write them; the owner reads this instead. */
    private fun toolDetail(name: String, description: String) = if (name != "settings_set") description else
        "Changes one ${BuildConfig.APP_NAME} setting: home style, motion speed, the clock, the Ask app or pass hold. " +
            "Each change is shown to you and can be undone."

    /** A stored change reads "motion → calm"; the owner reads "Motion set to calm". */
    private fun changeWords(line: String) = Regex("(^|Hub: |; )([a-z][a-z ]*) → ").replace(line) { match ->
        val (lead, name) = match.destructured
        "$lead${name.replaceFirstChar(Char::uppercase)} set to "
    }

    /** Every hub action in the owner's words. An id that isn't a registered action is never shown. */
    private fun actionTitle(id: String): String = when (id) {
        "state" -> "Read the phone's state"
        "location" -> "Read location"
        "notifications_read" -> "Read notifications"
        "apps_list" -> "List apps"
        "usage_today" -> "Read today's app use"
        "calendar_read" -> "Read the calendar"
        "ringer_set" -> "Change the ringer"
        "dnd_set" -> "Switch Do Not Disturb"
        "volume_set" -> "Change the volume"
        "open_page" -> "Open a page in ${BuildConfig.APP_NAME}"
        "open_app" -> "Open an app"
        "open_url" -> "Open a web page"
        "notify" -> "Show a notification"
        "vibrate" -> "Vibrate"
        "torch" -> "Switch the torch"
        "speak" -> "Speak out loud"
        "media" -> "Control what's playing"
        "timer_start" -> "Start a timer"
        "alarm_set" -> "Set an alarm"
        "notification_reply" -> "Reply to a notification"
        "contacts_find" -> "Find a contact"
        "calls_recent" -> "Read recent calls"
        "sms_recent" -> "Read recent texts"
        "bt_devices" -> "List Bluetooth devices"
        "wifi_info" -> "Read Wi-Fi details"
        "brightness_set" -> "Change the brightness"
        "calendar_add" -> "Add to calendar"
        "sms_send" -> "Send a text"
        "call_start" -> "Make a call"
        "screen_read" -> "Read the screen"
        "tap" -> "Tap the screen"
        "type" -> "Type text"
        "scroll" -> "Scroll"
        "global" -> "Back, Home and system panels"
        "shell" -> "Run a shell command"
        "force_stop" -> "Stop an app"
        "wifi_set" -> "Switch Wi-Fi"
        "bt_set" -> "Switch Bluetooth"
        else -> PhoneActions.find(id)?.id?.replace('_', ' ')?.replaceFirstChar(Char::uppercase) ?: "Unknown action"
    }

    private fun needAccess(need: String): String? = when (need) {
        Needs.HOME_ROLE -> "default_home"
        Needs.NOTIFICATION_LISTENER -> "notification_access"
        Needs.DND_ACCESS -> "dnd"
        Needs.USAGE_ACCESS -> "usage_access"
        Needs.WRITE_SETTINGS -> "write_settings"
        "READ_CALENDAR", "WRITE_CALENDAR" -> "calendar"
        "ACCESS_FINE_LOCATION", "ACCESS_COARSE_LOCATION" -> "location"
        "ACCESS_BACKGROUND_LOCATION" -> "background_location"
        "POST_NOTIFICATIONS" -> "notifications"
        "READ_CONTACTS" -> "contacts"
        "READ_CALL_LOG", "CALL_PHONE" -> "phone_and_call_log"
        "READ_SMS", "SEND_SMS" -> "sms"
        "BLUETOOTH_CONNECT" -> "nearby_devices"
        else -> null
    }

    /** One grant an action lacks, as the thing to allow. */
    private fun needWords(need: String): String = when (need) {
        Needs.HOME_ROLE -> "${BuildConfig.APP_NAME} as the home app"
        Needs.NOTIFICATION_LISTENER -> "notification access"
        Needs.DND_ACCESS -> "Do Not Disturb access"
        Needs.USAGE_ACCESS -> "usage access"
        Needs.WRITE_SETTINGS -> "access to system settings"
        NEED_MODULE_ACCESSIBILITY -> "the Accessibility module switch"
        NEED_ACCESSIBILITY_TOGGLE -> "${BuildConfig.APP_NAME} turned on in Android's Accessibility settings"
        NEED_MODULE_SHIZUKU -> "the Shizuku module switch"
        NEED_SHIZUKU -> "Shizuku running"
        NEED_SHIZUKU_PERMISSION -> "permission from Shizuku"
        "READ_CALENDAR", "WRITE_CALENDAR" -> "calendar access"
        "ACCESS_FINE_LOCATION", "ACCESS_COARSE_LOCATION" -> "location access"
        "ACCESS_BACKGROUND_LOCATION" -> "location access all the time"
        "POST_NOTIFICATIONS" -> "permission to show notifications"
        "VIBRATE" -> "permission to vibrate"
        "READ_CONTACTS" -> "contacts access"
        "READ_CALL_LOG" -> "call history access"
        "READ_SMS" -> "access to texts"
        "SEND_SMS" -> "permission to send texts"
        "CALL_PHONE" -> "permission to make calls"
        "BLUETOOTH_CONNECT" -> "access to nearby devices"
        else -> "another permission"
    }

    private fun needsWords(needs: List<String>): String {
        val words = needs.map(::needWords).distinct()
        return if (words.size < 2) words.joinToString() else words.dropLast(1).joinToString() + " and " + words.last()
    }

    /** A hub action's result code, in words. */
    private fun resultWords(code: String): String = when {
        code == "done" || code == "ok" -> "Done"
        code == "awaiting" -> "Waiting for your tap"
        code == "not_approved" -> "Not approved"
        code == "off:hub_control" -> "Refused: hub control was off"
        code == "off:accessibility" -> "Refused: the accessibility module was off"
        code == "off:shizuku" -> "Refused: the Shizuku module was off"
        code.startsWith("needs:") -> "Refused: needed " + needWords(code.removePrefix("needs:"))
        code == "bad_args" -> "Failed: the request was incomplete"
        code == "unknown_action" -> "Failed: this phone doesn't know it"
        code == "timeout" || code == "failed:interrupted" -> "May not have finished"
        code == "refused:protected_app" -> "Refused: that app is protected"
        code == "refused:own_app" -> "Refused: it doesn't act on Lifeblood or Opagent"
        code == "refused:messaging_app" -> "Refused: a messaging or calling app was in front"
        code == "refused:systemui" -> "Refused: one of Android's own panels was in front"
        code == "refused:approval_open" -> "Refused: a send was waiting for your tap"
        code == "refused:window" -> "Refused: the screen changed or something was in the way"
        code.startsWith("refused") -> "Refused"
        else -> "Failed"
    }

    fun permId(title: String): String = title.lowercase().replace(' ', '_')

    fun historySupported(app: FolioApp): Boolean = runCatching {
        HealthConnectClient.getOrCreate(app).features
            .getFeatureStatus(HealthConnectFeatures.FEATURE_READ_HEALTH_DATA_HISTORY) ==
            HealthConnectFeatures.FEATURE_STATUS_AVAILABLE
    }.getOrDefault(false)

    private fun health(app: FolioApp, declared: Set<String>, now: Local): HealthBlock {
        val read = now.health ?: return HealthBlock("", "", emptyList(), "", now.reading)
        val status = read.getOrNull()
            ?: return HealthBlock("", "Could not read Health Connect.", emptyList(), "", now.reading)
        val line = when (status.availability) {
            HealthReader.SDK_AVAILABLE -> "Health Connect is available"
            HealthReader.SDK_UPDATE_REQUIRED -> "Health Connect needs an update"
            else -> "Health Connect is not available on this phone"
        }
        val available = status.availability == HealthReader.SDK_AVAILABLE
        val history = available && historySupported(app)
        val rows = PERMISSION_ROWS
            .filter { it.permission in declared }
            .filter { history || it.permission != HealthPermission.PERMISSION_READ_HEALTH_DATA_HISTORY }
            .filter { status.backgroundSupported || it.permission != HealthReader.BACKGROUND_PERMISSION }
            .map { GrantedRow(it.label, it.permission in status.granted) }
        return HealthBlock(
            why = if (available) "" else line,
            status = now.healthNote.ifEmpty { line },
            rows = rows,
            last = lastReadLine(app, status.lastSummary),
            reading = now.reading,
        )
    }

    private fun sounds(app: FolioApp, now: Local): SoundsBlock {
        val manager = app.getSystemService(NotificationManager::class.java)
        // Classic's words and test (`settings/SettingsSounds.kt`).
        val permitted = Build.VERSION.SDK_INT < 33 ||
            app.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED
        val sleep = QuietStore(app)
        return SoundsBlock(
            blocked = when {
                !permitted -> "Tap to allow"
                manager?.areNotificationsEnabled() != true -> "Notifications are off in Android settings"
                else -> ""
            },
            notice = now.soundNotice,
            roles = SoundRole.entries.map {
                val off = manager?.getNotificationChannel(SoundChannels.id(it))?.importance ==
                    NotificationManager.IMPORTANCE_NONE
                RoleRow(it.wire, it.label, off)
            },
            adding = now.adding,
            added = now.added,
            quiet = sleep.on,
            from = sleep.from.toString(),
            until = sleep.untilWords(app),
        )
    }

    private fun about(app: FolioApp, s: HomeUiState): AboutBlock {
        val panel = if (trial) null else app.updates.panel.value
        return AboutBlock(
            updates = panel?.let {
                val idle = it.busy == null
                UpdatesBlock(
                    auto = it.automatic,
                    status = it.status,
                    busy = !idle,
                    canCheck = idle && it.canCheck,
                    canDownload = idle && it.canDownload,
                    canInstall = idle && (it.canInstall || it.needsPermission || it.needsConfirm),
                )
            },
            diagnostics = DiagnosticsBlock(
                on = s.diagnostics && s.diagnosticsBuiltIn,
                builtIn = s.diagnosticsBuiltIn,
                text = if (s.diagnosticsBuiltIn) DIAGNOSTICS_PRIVACY else "This build has no diagnostics endpoint; nothing is sent.",
            ),
        )
    }
}
