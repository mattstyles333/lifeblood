package com.folio.launcher.quiet

import android.app.NotificationManager
import android.content.Context
import androidx.core.content.edit
import com.folio.launcher.FolioApp
import com.folio.launcher.routine.RoutineStore
import com.folio.launcher.routine.routineTime
import com.folio.launcher.routine.zone
import java.time.Instant
import java.time.LocalDate
import java.time.LocalTime
import java.time.ZoneId

/** True while Lifeblood's screen saver shows: set by it alone. */
@Volatile
var bedsideShowing = false

/**
 * The one gate for "never make a sound while I sleep": while [quiet], Lifeblood by itself makes no sound, no vibration
 * and lights no screen. Every new source of one asks it. An alarm the owner set in the Clock app is not Lifeblood's.
 */
fun quiet(context: Context, bedside: Boolean = bedsideShowing): Boolean {
    val app = context.applicationContext
    val filter = app.getSystemService(NotificationManager::class.java).currentInterruptionFilter
    val store = QuietStore(app)
    // Wall-clock time where the phone is, asked afresh each time: right across midnight, clock changes and travel.
    val phone = ZoneId.systemDefault()
    return quietNow(
        dnd = filter > NotificationManager.INTERRUPTION_FILTER_ALL,
        now = Instant.now().atZone(phone).toLocalTime(),
        on = store.on,
        from = store.from,
        until = store.until ?: wakeTime(app, phone),
        bedside = bedside,
    )
}

/** The decision. [from] is inside the window, [until] is not; equal ends are an empty window. */
internal fun quietNow(
    dnd: Boolean,
    now: LocalTime,
    on: Boolean,
    from: LocalTime,
    until: LocalTime,
    bedside: Boolean,
): Boolean = bedside || dnd || on && if (from <= until) now >= from && now < until else now >= from || now < until

/**
 * When the owner wakes: today's recorded wake, else the end of the routine's wake window, else [DEFAULT_WAKE]. A
 * record from before the window opens is a look at the phone in the night, and one more than three hours after it
 * closes is not this morning either (the hub's zone and the phone's differ abroad).
 */
internal fun wakeEnd(recorded: LocalTime?, windowStart: LocalTime?, windowEnd: LocalTime?): LocalTime =
    recorded?.takeIf {
        (windowStart == null || it >= windowStart) &&
            it.toSecondOfDay() <= (windowEnd ?: DEFAULT_WAKE).toSecondOfDay() + 3 * 3600
    } ?: windowEnd ?: DEFAULT_WAKE

/** Null before [FolioApp] has built it (a notice at process start) and in safe mode, where it never is. */
private fun hubConfig(app: Context) = runCatching { (app as? FolioApp)?.hubConfig?.state?.value }.getOrNull()

private fun wakeTime(app: Context, phone: ZoneId): LocalTime {
    val config = hubConfig(app)
    val window = config?.routine?.wakeWindow
    val day = LocalDate.now(config?.zone ?: phone)
    return wakeEnd(
        RoutineStore(app).wake(day)?.atZone(phone)?.toLocalTime(),
        window?.firstOrNull().routineTime(),
        window?.lastOrNull().routineTime(),
    )
}

private val DEFAULT_FROM: LocalTime = LocalTime.of(23, 0)
private val DEFAULT_WAKE: LocalTime = LocalTime.of(7, 0)

/** The owner's sleep window. Phone-local: no tool or hub setting reaches it, and it stays out of the hand-over. */
internal class QuietStore(context: Context) {
    private val prefs = context.getSharedPreferences(FILE, Context.MODE_PRIVATE)

    var on: Boolean
        get() = prefs.getBoolean("on", true)
        set(value) = prefs.edit { putBoolean("on", value) }
    var from: LocalTime
        get() = time("from") ?: DEFAULT_FROM
        set(value) = prefs.edit { putInt("from", value.toSecondOfDay() / 60) }

    /** Null follows the wake time. */
    var until: LocalTime?
        get() = time("until")
        set(value) = prefs.edit { if (value == null) remove("until") else putInt("until", value.toSecondOfDay() / 60) }

    /** What the Until row reads. */
    fun untilWords(context: Context): String = until?.toString() ?: run {
        if (hubConfig(context.applicationContext)?.routine?.wakeWindow?.lastOrNull().routineTime() != null) "your wake time"
        else DEFAULT_WAKE.toString()
    }

    private fun time(key: String): LocalTime? = prefs.getInt(key, -1).takeIf { it in 0 until 24 * 60 }
        ?.let { LocalTime.ofSecondOfDay(it * 60L) }

    companion object {
        const val FILE = "quiet"
        const val LABEL = "Quiet while you sleep"
        const val HELP = "No sound, buzz or light from Lifeblood. Your alarms still ring."
    }
}
