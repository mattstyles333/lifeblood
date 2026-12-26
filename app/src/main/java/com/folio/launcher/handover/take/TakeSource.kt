package com.folio.launcher.handover.take

import android.Manifest
import android.app.Activity
import android.app.AlarmManager
import android.app.NotificationManager
import android.content.ComponentName
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.PowerManager
import android.os.SystemClock
import android.provider.Settings
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.PermissionController
import com.folio.launcher.FolioApp
import com.folio.launcher.data.RingerController
import com.folio.launcher.handover.Handover
import com.folio.launcher.handover.HandoverState
import com.folio.launcher.handover.OPAGENT_PACKAGE
import com.folio.launcher.health.HealthReader
import com.folio.launcher.hub.PhoneEventMonitors
import com.folio.launcher.next.pages.ImportAccess
import com.folio.launcher.next.pages.ImportAct
import com.folio.launcher.next.pages.ImportPart
import com.folio.launcher.next.pages.ImportSlice
import com.folio.launcher.next.pages.ImportSource
import com.folio.launcher.notebook.NotesOutbox
import com.folio.launcher.phone.actions.HubControl
import com.folio.launcher.phone.actions.Needs
import com.folio.launcher.power.a11y.OpagentAccessibilityService
import com.folio.launcher.power.shizuku.ShizukuState
import java.io.File
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.flowOn
import org.json.JSONObject

private const val OPAGENT_RELEASES = "https://github.com/mattstyles333/folio-launcher/releases"
private const val REQUEST_ROLE = 91

/** What `blood/app/handover.blood` draws from, and its presses. */
internal class TakeSource(private val app: FolioApp, private val engine: TakeEngine) : ImportSource {
    private val ticks = flow {
        while (true) {
            emit(Unit)
            delay(1_000)
        }
    }

    override val slices: Flow<ImportSlice> =
        combine(engine.ui, Handover.records, ticks) { ui, record, _ -> slice(ui, record?.state) }
            .distinctUntilChanged()
            .flowOn(Dispatchers.IO)

    private suspend fun slice(ui: TakeUi, state: HandoverState?): ImportSlice {
        val store = engine.store
        val since = store.since
        return when (state) {
            HandoverState.NEW -> when {
                // Blocked by an Opagent that has been uninstalled since.
                ui.blocked.isNotEmpty() && ui.blocked != "has_data" && !Handover.giverInstalled() ->
                    ImportSlice("blocked", "missing")
                ui.blocked.isNotEmpty() -> ImportSlice("blocked", ui.blocked)
                store.screen == "failed" -> ImportSlice("failed", store.why)
                store.screen == "returned" -> ImportSlice("returned")
                else -> ImportSlice("welcome")
            }.copy(asking = ui.asking)
            HandoverState.COPYING, HandoverState.COPIED -> {
                // After the restart everything has arrived.
                val arrived = state == HandoverState.COPIED || engine.staging.journal() != null
                val parts = TakeEngine.PARTS.map {
                    ImportPart(it, if (arrived) "done" else ui.parts[it] ?: "waiting")
                }
                ImportSlice(
                    "copying", why = ui.waiting, share = if (arrived) 1f else ui.share,
                    stoppable = !arrived && ui.stoppable, parts = parts,
                )
            }
            HandoverState.RETURNING -> ImportSlice("returning", since = since)
            HandoverState.ACTIVE -> {
                val base = ImportSlice(since = since, refused = ui.refused, asking = ui.asking)
                when (store.screen) {
                    "done" -> base.copy(stage = "done")
                    "access" -> base.copy(stage = "access", access = access())
                    else -> if (since.isEmpty()) base else unsent(base)
                }
            }
            // Unreadable: nothing moves it on but clearing the storage.
            else -> ImportSlice("blocked", "unreadable")
        }
    }

    /** Notes, gym changes, other events; counted at most every five seconds. */
    private var counts = Triple(0, 0, 0)
    private var countedAt = 0L

    private suspend fun unsent(slice: ImportSlice): ImportSlice {
        val at = SystemClock.elapsedRealtime()
        if (countedAt == 0L || at - countedAt >= 5_000) {
            counts = count()
            countedAt = at
        }
        return slice.copy(notes = counts.first, changes = counts.second, events = counts.third)
    }

    private suspend fun count(): Triple<Int, Int, Int> {
        val queue = File(app.filesDir, "hub_events.json")
        val events = runCatching {
            val array = JSONObject(queue.readText()).getJSONArray("events")
            (0 until array.length()).map { array.getJSONObject(it).optString("type") }
        }.getOrDefault(emptyList())
        val address = runCatching { app.prefsStore.data.first().hubAddress }.getOrDefault("")
        val notes = if (address.isEmpty()) 0 else runCatching { NotesOutbox(app, address).pending().size }.getOrDefault(0)
        val changes = events.count { it.startsWith("gym_") }
        return Triple(notes, changes, events.size - changes)
    }

    override fun act(act: ImportAct) {
        when (act) {
            ImportAct.Bring -> engine.bring()
            ImportAct.Retry -> engine.retry()
            ImportAct.Fresh -> engine.startFresh()
            ImportAct.Stop -> engine.stop()
            ImportAct.Back -> engine.back()
            ImportAct.Continue -> show("access")
            ImportAct.Finish -> show("")
            ImportAct.Return -> engine.returnToOpagent()
            ImportAct.ChooseHome -> open(Intent(Settings.ACTION_HOME_SETTINGS))
            // Turned off, it has nothing to open: its App info is where it is turned on.
            ImportAct.OpenOpagent -> app.packageManager.getLaunchIntentForPackage(OPAGENT_PACKAGE)?.let(::open)
                ?: act(ImportAct.OpagentInfo)
            ImportAct.GetOpagent -> open(Intent(Intent.ACTION_VIEW, Uri.parse(OPAGENT_RELEASES)))
            ImportAct.AppInfo -> appInfo()
            ImportAct.AndroidSettings -> open(Intent(Settings.ACTION_SETTINGS))
            ImportAct.OpagentInfo -> open(
                Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:$OPAGENT_PACKAGE")),
            )
        }
    }

    private fun show(screen: String) {
        engine.store.show(screen)
        engine.changed()
    }

    private fun open(intent: Intent) {
        val on = engine.activity
        runCatching {
            if (on != null) on.startActivity(intent) else app.startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        }
    }

    private fun packageUri() = Uri.parse("package:${app.packageName}")

    private fun appInfo() = open(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, packageUri()))

    private fun runtime(id: String): List<String> = when (id) {
        "notifications" -> if (Build.VERSION.SDK_INT >= 33) listOf(Manifest.permission.POST_NOTIFICATIONS) else emptyList()
        "location" -> listOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION)
        "phone" -> listOf(
            Manifest.permission.READ_CALL_LOG, Manifest.permission.READ_PHONE_STATE, Manifest.permission.CALL_PHONE,
        )
        "sms" -> listOf(Manifest.permission.READ_SMS, Manifest.permission.RECEIVE_SMS, Manifest.permission.SEND_SMS)
        "contacts" -> listOf(Manifest.permission.READ_CONTACTS)
        "calendar" -> listOf(Manifest.permission.READ_CALENDAR, Manifest.permission.WRITE_CALENDAR)
        "photos" -> if (Build.VERSION.SDK_INT >= 33) listOf(Manifest.permission.READ_MEDIA_IMAGES) else emptyList()
        "microphone" -> listOf(Manifest.permission.RECORD_AUDIO)
        else -> emptyList()
    }

    private suspend fun healthGranted(): Boolean {
        val wanted = HealthReader.PERMISSIONS - HealthReader.BACKGROUND_PERMISSION
        return runCatching {
            HealthConnectClient.getOrCreate(app).permissionController.getGrantedPermissions().containsAll(wanted)
        }.getOrDefault(false)
    }

    private fun accessibilityOn(): Boolean {
        val wanted = ComponentName(app, OpagentAccessibilityService::class.java)
        return Settings.Secure.getString(app.contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES)
            .orEmpty().split(':').any { ComponentName.unflattenFromString(it) == wanted }
    }

    private suspend fun granted(id: String): Boolean = runCatching {
        when (id) {
            "home" -> RingerController.isDefaultHome(app)
            "notifications" -> app.getSystemService(NotificationManager::class.java).areNotificationsEnabled()
            "notification_access" -> Needs.hasNotificationListener(app)
            "dnd" -> Needs.hasDndAccess(app)
            "usage" -> Needs.hasUsageAccess(app)
            "alarms" -> app.getSystemService(AlarmManager::class.java).canScheduleExactAlarms()
            "location_always" -> Needs.granted(app, Manifest.permission.ACCESS_BACKGROUND_LOCATION)
            "health" -> healthGranted()
            "battery" -> app.getSystemService(PowerManager::class.java).isIgnoringBatteryOptimizations(app.packageName)
            "accessibility" -> HubControl(app).accessibilityEnabled() && accessibilityOn()
            "shizuku" -> HubControl(app).shizukuEnabled() && ShizukuState.statusLabel() == "Ready"
            "hub_control" -> HubControl(app).enabled()
            else -> runtime(id).all { Needs.granted(app, it) }
        }
    }.getOrDefault(false)

    private suspend fun access(): List<ImportAccess> {
        val had = engine.staging.had()
        return IDS.filterNot { it == "photos" && Build.VERSION.SDK_INT < 33 }
            .map { ImportAccess(it, granted(it), it in had) }
    }

    override fun allow(id: String) {
        val on = engine.activity ?: return
        on.runOnUiThread {
            runCatching {
                when (id) {
                    "home" -> on.startActivityForResult(RingerController.roleIntent(on), REQUEST_ROLE)
                    "notification_access" -> open(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
                    "dnd" -> open(Intent(Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS))
                    "usage" -> open(Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS))
                    "alarms" -> open(Intent(Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM, packageUri()))
                    "battery" -> open(Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, packageUri()))
                    "location_always" ->
                        if (runtime("location").all { Needs.granted(on, it) }) appInfo()
                        else ask(on, runtime("location"))
                    "health" -> health(on)
                    // His press on the row is what turns these on; the import never does.
                    "accessibility" -> {
                        HubControl(app).setAccessibilityEnabled(true)
                        open(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
                    }
                    "shizuku" -> {
                        HubControl(app).setShizukuEnabled(true)
                        ShizukuState.requestPermission()
                    }
                    "hub_control" -> {
                        HubControl(app).setEnabled(true)
                        PhoneEventMonitors.syncActivityTransitions(app)
                    }
                    "notifications" ->
                        if (runtime(id).isEmpty()) {
                            open(
                                Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                                    .putExtra(Settings.EXTRA_APP_PACKAGE, app.packageName),
                            )
                        } else {
                            ask(on, runtime(id))
                        }
                    else -> runtime(id).takeIf { it.isNotEmpty() }?.let { ask(on, it) }
                }
            }
            engine.changed()
        }
    }

    /** Android's dialog; refused for good, it answers without showing and only App info can help. */
    private fun ask(on: Activity, permissions: List<String>) {
        val before = engine.pauses
        on.requestPermissions(permissions.toTypedArray(), TakeEngine.REQUEST_DIALOG)
        on.window.decorView.postDelayed({
            if (engine.pauses == before && permissions.any { !Needs.granted(app, it) }) appInfo()
        }, 700)
    }

    private fun health(on: Activity) {
        val wanted = HealthReader.PERMISSIONS.toSet()
        if (Build.VERSION.SDK_INT >= 34) {
            val before = engine.pauses
            val started = SystemClock.elapsedRealtime()
            on.requestPermissions(wanted.toTypedArray(), TakeEngine.REQUEST_DIALOG)
            on.window.decorView.postDelayed({
                if (engine.pauses == before && SystemClock.elapsedRealtime() - started >= 600) {
                    open(Intent(HealthConnectClient.ACTION_HEALTH_CONNECT_SETTINGS))
                }
            }, 700)
        } else {
            on.startActivityForResult(
                PermissionController.createRequestPermissionResultContract().createIntent(on, wanted),
                TakeEngine.REQUEST_DIALOG,
            )
        }
    }

    private companion object {
        val IDS = listOf(
            "home", "notifications", "notification_access", "dnd", "usage", "alarms", "location", "location_always",
            "phone", "sms", "contacts", "calendar", "photos", "microphone", "health", "battery", "accessibility",
            "shizuku", "hub_control",
        )
    }
}
