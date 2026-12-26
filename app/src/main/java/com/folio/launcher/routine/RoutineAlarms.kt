package com.folio.launcher.routine

import com.folio.launcher.handover.Handover
import android.Manifest
import android.app.Activity
import android.app.AlarmManager
import android.app.Application
import android.app.Notification
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import com.folio.launcher.FolioApp
import com.folio.launcher.MainActivity
import com.folio.launcher.health.HealthReader
import com.folio.launcher.notify.NoticeOnce
import com.folio.launcher.notify.SoundChannels
import com.folio.launcher.notify.SoundRole
import java.time.Instant
import java.time.LocalDate
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch

internal class RoutineAlarms(private val app: FolioApp, private val scope: CoroutineScope) {
    val store = RoutineStore(app)
    private val alarms = app.getSystemService(AlarmManager::class.java)
    private val notices = app.getSystemService(NotificationManager::class.java)
    private val config get() = app.hubConfig.state.value
    // A broadcast already dispatched by Android retains its keys even if a cold-start
    // config emission replaces the alarm and trims stale replay entries before onReceive.
    private fun timer(keys: Set<String>) = PendingIntent.getBroadcast(
        app, 1, Intent(app, RoutineReceiver::class.java).setAction("routine.next")
            .putExtra("scheduled", keys.toTypedArray()),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )

    fun start() {
        // Reminders that couldn't be posted again are tried whenever a screen returns, as it does
        // from the permission dialog and from Android's settings.
        app.registerActivityLifecycleCallbacks(object : Application.ActivityLifecycleCallbacks {
            override fun onActivityResumed(activity: Activity) {
                if (store.withdrawn.isEmpty()) return
                // The channel may not be there yet, which would read as off.
                SoundChannels.ensure(app)
                if (allowed()) replan()
            }

            override fun onActivityCreated(activity: Activity, savedInstanceState: Bundle?) = Unit
            override fun onActivityStarted(activity: Activity) = Unit
            override fun onActivityPaused(activity: Activity) = Unit
            override fun onActivityStopped(activity: Activity) = Unit
            override fun onActivitySaveInstanceState(activity: Activity, outState: Bundle) = Unit
            override fun onActivityDestroyed(activity: Activity) = Unit
        })
        scope.launch { app.hubConfig.state.collect { replan() } }
    }

    fun exact() = alarms.canScheduleExactAlarms()
    fun allowed() = SoundChannels.enabled(app, SoundRole.Nudge)
    /** Android 14 and up answers here at once; older Health Connect grants read as not given. */
    fun sleepGranted() = app.checkSelfPermission(HealthReader.PERMISSION_SLEEP) == PackageManager.PERMISSION_GRANTED

    @Synchronized fun enable(value: Boolean) {
        if (!Handover.ifWorking { store.enabled = value }) return Handover.say()
        replan()
    }

    @Synchronized fun foreground(visible: Boolean) {
        val now = Instant.now()
        val previous = store.lastSeen
        store.lastSeen = now.toEpochMilli()
        val current = config ?: return
        if (!Handover.mayWork() || !visible || !store.enabled || current.routine == null) return
        replan()
        val local = now.atZone(current.zone)
        val day = local.toLocalDate()
        val morning = RoutinePlanner.morning(current, day) ?: return
        if (now < morning.start || store.wake(day) != null) return
        val rested = previous > 0 && previous <= now.minusSeconds(4 * 3600L).toEpochMilli()
        scope.launch {
            val end = app.healthReader.sleepEnd(day, local.zone)
            val wake = end?.takeIf { it <= now && it in morning }
                ?: now.takeIf { rested && it in morning } ?: return@launch
            synchronized(this@RoutineAlarms) {
                if (!store.enabled || config != current || store.wake(day) != null) return@synchronized
                val saved = Handover.ifWorking {
                    store.recordWake(day, wake)
                    app.hub.recordWake(wake.toEpochMilli())
                }
                if (saved) replan(newWake = day) else Handover.say()
            }
        }
    }

    @Synchronized fun tick(
        id: String, done: Boolean = true, atMs: Long = System.currentTimeMillis(), expected: LocalDate? = null,
    ) {
        val day = RoutineDay.current(Instant.ofEpochMilli(atMs), config).date
        if (expected != null && day != expected) return
        var changed = false
        val open = Handover.ifWorking {
            val ticks = store.ticks(day)
            if ((id in ticks) == done) return@ifWorking
            store.recordTicks(day, if (done) ticks + id else ticks - id)
            app.hub.recordCheck(id, day.toString(), done, atMs)
            changed = true
        }
        if (!open) return Handover.say()
        if (changed) replan()
    }

    @Synchronized fun receive(intent: Intent) {
        if (intent.action == "routine.next") {
            val scheduled = intent.getStringArrayExtra("scheduled").orEmpty().toSet()
            return replan(delivery = scheduled)
        }
        val atMs = System.currentTimeMillis()
        val day = RoutineDay.current(Instant.ofEpochMilli(atMs), config ?: return).date
        val id = intent.getStringExtra("item") ?: return
        if (store.enabled && intent.getStringExtra("date") == day.toString() && id in store.posted(day) &&
            config?.routine?.items?.any { it.id == id } == true) tick(id, atMs = atMs, expected = day)
    }

    // Keep tomorrow too: an inexact rollover may arrive after the first item of the new day.
    private var chainStarted = false

    @Synchronized fun replan(delivery: Set<String>? = null, newWake: LocalDate? = null) = guardRoutine {
        updatePlan(delivery, newWake)
    }

    private fun updatePlan(delivery: Set<String>?, newWake: LocalDate?) {
        // Closed: no alarm and no reminders. The stored plan stays for the next start, and what was
        // on screen is noted so it comes back.
        if (!Handover.mayWork()) {
            alarms.cancel(timer(emptySet()))
            val shown = notices.activeNotifications.filter { it.tag?.startsWith(TAG_PREFIX) == true }
            store.withdraw(shown.mapNotNull { it.tag?.removePrefix(TAG_PREFIX) })
            shown.forEach { notices.cancel(it.tag, it.id) }
            chainStarted = false
            return
        }
        val current = config?.takeIf { store.enabled && it.routine != null }
        val now = Instant.now()
        val routineDay = current?.let { RoutineDay.current(now, it) }
        val day = routineDay?.date
        val previous = store.pending + delivery.orEmpty()
        val withdrawn = store.withdrawn
        val plan = if (current == null || day == null) emptyList() else {
            store.prune(day)
            listOf(day, day.plusDays(1)).flatMap {
                RoutinePlanner.plan(current, it, store.wake(it), store.ticks(it))
            }
        }
        val active = plan.filter { it.time <= now }.map { "$TAG_PREFIX${it.key}" }.toSet()
        notices.activeNotifications.filter { it.tag?.startsWith(TAG_PREFIX) == true && it.tag !in active }
            .forEach { notices.cancel(it.tag, it.id) }
        val unposted = HashSet<String>()
        val next = plan.filter { nudge ->
            val date = nudge.date
            val id = nudge.item.id
            when {
                id in store.posted(date) -> false
                nudge.time > now -> true
                nudge.key in withdrawn -> {
                    if (!post(nudge, date, routineDay!!.end, replay = true)) unposted += nudge.key
                    false
                }
                // A live chain can be delayed by Doze. Only trim stale persisted work on recovery.
                delivery == null && !chainStarted && nudge.time < now.minusSeconds(15 * 60L) -> false
                nudge.key !in previous && !(date == newWake && nudge.item.afterWakeMin != null) -> false
                delivery == null -> true
                else -> {
                    post(nudge, date, routineDay!!.end)
                    false
                }
            }
        }
        store.pending = next.map { it.key }.toSet()
        // Kept until there is a plan to put them back from (the config may not be read yet), and while
        // they can't be posted.
        if (current != null && withdrawn != unposted) store.withdrawn = unposted
        val timer = timer(store.pending)
        if (routineDay == null) alarms.cancel(timer)
        else {
            val end = routineDay.end
            schedule(minOf(end, next.firstOrNull()?.time ?: end).toEpochMilli(), timer)
        }
        chainStarted = day != null
        store.revision.value++
    }

    private fun schedule(at: Long, timer: PendingIntent) {
        try {
            if (exact()) return alarms.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, timer)
        } catch (_: SecurityException) {
            // Access changed between checking and scheduling.
        }
        val now = System.currentTimeMillis()
        val chainStart = at - 60 * 60_000L
        val checkAt = if (now < chainStart) chainStart else minOf(at, now + 10 * 60_000L)
        alarms.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, checkAt, timer)
    }

    /** False: notifications are off, nothing went up. */
    private fun post(nudge: Nudge, date: LocalDate, end: Instant, replay: Boolean = false): Boolean {
        SoundChannels.ensure(app)
        if (!allowed() || (Build.VERSION.SDK_INT >= 33 &&
            app.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)) return false
        val done = Intent(app, RoutineReceiver::class.java).setIdentifier(nudge.key)
            .putExtra("date", date.toString()).putExtra("item", nudge.item.id)
        // One PendingIntent for each reminder, as for Done: a shared one would give every reminder in the shade one id.
        val open = NoticeOnce.mark(Intent(app, MainActivity::class.java).setIdentifier(nudge.key).putExtra("open_page", "day"))
        val channel = SoundChannels.now(app, SoundChannels.id(SoundRole.Nudge), replay)
        val notification = Notification.Builder(app, channel)
            .setSmallIcon(android.R.drawable.ic_popup_reminder)
            .setContentTitle(nudge.item.label)
            .setContentText(RoutinePlanner.body(nudge.item.id, config?.routine ?: return false))
            .setContentIntent(
                // Updated, so that a reminder posted again carries its new id.
                PendingIntent.getActivity(app, 2, open, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT),
            )
            .setTimeoutAfter((end.toEpochMilli() - System.currentTimeMillis()).coerceAtLeast(1))
            .setAutoCancel(true)
            .addAction(Notification.Action.Builder(null, "Done",
                PendingIntent.getBroadcast(app, 3, done, PendingIntent.FLAG_IMMUTABLE)).build())
            .build()
        try {
            notices.notify("$TAG_PREFIX${nudge.key}", 1, notification)
            store.markPosted(date, nudge.item.id)
            return true
        } catch (_: SecurityException) {
            // Notifications were switched off.
            return false
        }
    }

    companion object {
        private const val TAG_PREFIX = "routine:"
        fun onBoot(context: Context) = (context.applicationContext as FolioApp).routine.replan()
    }
}
