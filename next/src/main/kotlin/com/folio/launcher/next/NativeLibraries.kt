package com.folio.launcher.next

import android.app.ActivityManager
import android.app.ActivityManager.RunningAppProcessInfo
import android.app.ApplicationExitInfo
import android.content.Context
import android.os.Process
import androidx.core.content.edit
import com.folio.launcher.BuildConfig

/**
 * The interface's library, which brings the scene's with it. Loading it early overlaps the load with the start's other
 * work; `System.loadLibrary` makes a second caller wait for the first.
 */
internal object NativeLibraries {
    private const val PREFS = "native"
    private const val LOADED = "loaded"
    private const val EXITS = 8

    /**
     * On a thread of its own, and only when the process was started for the screen, this very build's library has loaded
     * before and no recent process died in native code. Writes nothing: a load that kills the process leaves that
     * in the system's exit record, so the next start meets it after the face ledger's mark, which counts it.
     */
    fun preload(context: Context) {
        // Asked here and now: a sync, a push or an alarm must not map the libraries for a home nobody opens.
        if (!forScreen(context)) return
        Thread {
            Process.setThreadPriority(Process.THREAD_PRIORITY_DEFAULT)
            runCatching {
                val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                if (prefs.getInt(LOADED, 0) == BuildConfig.VERSION_CODE && !diedInNative(context)) load()
            }
        }.apply { name = "preload" }.start()
    }

    /**
     * In front in its own right. A receiver or a job ranks lower, and a process up only because another app is using
     * its provider or service gives that as its reason. When in doubt, no: [load] still runs as the home is made.
     */
    private fun forScreen(context: Context): Boolean = runCatching {
        val own = context.getSystemService(ActivityManager::class.java).runningAppProcesses
            .orEmpty().firstOrNull { it.pid == Process.myPid() }
        own?.importance == RunningAppProcessInfo.IMPORTANCE_FOREGROUND &&
            own.importanceReasonCode == RunningAppProcessInfo.REASON_UNKNOWN
    }.getOrDefault(false)

    private fun diedInNative(context: Context): Boolean =
        context.getSystemService(ActivityManager::class.java)
            .getHistoricalProcessExitReasons(context.packageName, 0, EXITS)
            // Any recent one: a background start killed since the crash must not hide it.
            .any { it.processName == context.packageName && it.reason == ApplicationExitInfo.REASON_CRASH_NATIVE }

    /** Throws as `System.loadLibrary` does. */
    fun load() {
        System.loadLibrary("next")
        StartParts.libraryLoaded()
    }

    /** It loaded where a failure is caught and counted: from the next start it may load early. */
    fun worked(context: Context) {
        val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        if (prefs.getInt(LOADED, 0) != BuildConfig.VERSION_CODE) prefs.edit { putInt(LOADED, BuildConfig.VERSION_CODE) }
    }
}
