package com.folio.launcher.update

import android.app.Activity
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.PowerManager
import com.folio.launcher.MainActivity
import com.folio.launcher.data.RingerController
import java.lang.ref.WeakReference

/**
 * Installing force-stops Opagent and takes its home task away. With the screen on the system starts
 * Home again by itself; with the display asleep nothing does, and unlocking resumes the other
 * launcher's old home task (seen on the emulator, folio-emu-14). The system's own
 * `MY_PACKAGE_REPLACED`, only while this app is the default Home app and the screen is off, starts
 * Opagent's own [MainActivity] — the platform always allows a home app to start an activity, though
 * whether it is honoured while asleep is the device's to say, so a refused start changes nothing
 * and is never retried. The extra and [repairPending] mark that one instance, and it is
 * retired when the system creates a proper home instance (a non-home task must not linger).
 */
class AfterUpdateReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        runCatching {
            if (intent.action != Intent.ACTION_MY_PACKAGE_REPLACED) return@runCatching
            val app = context.applicationContext
            // Not Home any more: starting Opagent would be an app jumping in front of the launcher
            // the user chose.
            if (!RingerController.isDefaultHome(app)) return@runCatching
            // Last, immediately before the start: with the screen on the system restarts Home
            // itself, and an update must never pull Opagent in front of the app the user is using.
            val interactive = app.getSystemService(PowerManager::class.java)?.isInteractive ?: true
            if (interactive) return@runCatching
            // Only when Opagent's own home was the screen that went to sleep: an update installed
            // while another app was in front must leave that app in front.
            if (!HomeInFront.consume(app)) return@runCatching
            markRepairPending()
            app.startActivity(
                Intent(Intent.ACTION_MAIN)
                    .addCategory(Intent.CATEGORY_HOME)
                    .setClass(app, MainActivity::class.java)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    .putExtra(EXTRA_AFTER_UPDATE, true),
            )
        }
    }

    companion object {
        /** Marks the instance this repair started; it is retired once a proper one exists. */
        const val EXTRA_AFTER_UPDATE = "com.folio.launcher.update.AFTER_UPDATE"

        /**
         * One shot, set right before the start and consumed by the next create: a later re-create
         * from the activity's recorded intent still carries [EXTRA_AFTER_UPDATE] but is ordinary.
         * Main thread only, like every MainActivity create.
         */
        private var repairPending = false

        internal fun markRepairPending() {
            repairPending = true
        }

        /**
         * The one repair instance of this process (main thread only): a later ordinary create
         * finishes it, so the phone never keeps a non-home task beside the real home one.
         */
        private var repairInstance: WeakReference<Activity>? = null

        /**
         * Every create of the home, `MainActivity` or the bare one. The after-update repair's instance is an ordinary
         * task (an app can't make a Home one). Decided once, at this create: the extra on the launching intent, the
         * receiver's one-shot flag (consumed here), and no saved state — a re-create from the recorded intent is an
         * ordinary instance. The repair instance then lives like any home until a proper one is created.
         */
        internal fun homeCreated(home: Activity, restored: Boolean) {
            val pending = repairPending.also { repairPending = false }
            val repair = pending && !restored && home.intent?.getBooleanExtra(EXTRA_AFTER_UPDATE, false) == true
            // Never two: a second repair start replaces the first, and a proper one retires it.
            runCatching { repairInstance?.get()?.finishAndRemoveTask() }
            repairInstance = if (repair) WeakReference(home) else null
        }

        /**
         * The system's own Home start routed to the repair instance (singleTask): it is home now, so it must never
         * be retired as the repair one. A repair broadcast that reaches it again carries the extra and changes
         * nothing.
         */
        internal fun homeStartedAgain(home: Activity, intent: Intent) {
            if (repairInstance?.get() === home &&
                !intent.getBooleanExtra(EXTRA_AFTER_UPDATE, false) &&
                intent.action == Intent.ACTION_MAIN && intent.hasCategory(Intent.CATEGORY_HOME)
            ) {
                repairInstance = null
            }
        }

        /** This instance is gone: never point a later create at a dead one. */
        internal fun homeDestroyed(home: Activity) {
            if (repairInstance?.get() === home) repairInstance = null
        }
    }
}
