package com.folio.launcher.next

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

    /** On a thread of its own, and only when this very build's library has loaded before. */
    fun preload(context: Context) {
        Thread {
            Process.setThreadPriority(Process.THREAD_PRIORITY_DEFAULT)
            runCatching {
                val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                if (prefs.getInt(LOADED, 0) == BuildConfig.VERSION_CODE) {
                    // Taken back first: a load that kills the process is not tried early again, so the next start
                    // meets it after the face ledger's mark, which counts it.
                    prefs.edit(commit = true) { remove(LOADED) }
                    load()
                    prefs.edit { putInt(LOADED, BuildConfig.VERSION_CODE) }
                }
            }
        }.apply { name = "preload" }.start()
    }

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
