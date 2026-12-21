package com.folio.launcher.power.shizuku

import android.content.Context
import android.content.pm.PackageManager
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import rikka.shizuku.Shizuku

internal enum class ShizukuStatus(val wire: String) {
    Absent("absent"),
    Denied("denied"),
    Ready("ready"),
}

/**
 * Tracks the Shizuku binder lifecycle and permission state (contract v2.3).
 *
 * Reports [ShizukuStatus.Absent] until `addBinderReceivedListenerSticky` fires. On binder death
 * it drops back to [ShizukuStatus.Absent] and notifies [ShizukuShell] to discard its cached service.
 * After a reboot, non-root Shizuku requires wireless debugging to be started again.
 */
internal object ShizukuState {
    private const val REQUEST_CODE = 17_001

    @Volatile
    private var started = false

    @Volatile
    private var binderAlive = false

    private val _status = MutableStateFlow(ShizukuStatus.Absent)
    val statusFlow: StateFlow<ShizukuStatus> = _status

    private val receivedListener = Shizuku.OnBinderReceivedListener {
        binderAlive = true
        refresh()
    }

    private val deadListener = Shizuku.OnBinderDeadListener {
        binderAlive = false
        _status.value = ShizukuStatus.Absent
        ShizukuShell.onBinderDead()
    }

    private val permissionListener = Shizuku.OnRequestPermissionResultListener { requestCode, grantResult ->
        if (requestCode == REQUEST_CODE) {
            _status.value = if (grantResult == PackageManager.PERMISSION_GRANTED && isBinderLive()) {
                ShizukuStatus.Ready
            } else if (isBinderLive()) {
                ShizukuStatus.Denied
            } else {
                ShizukuStatus.Absent
            }
        }
    }

    fun start() {
        if (started) return
        started = true
        runCatching {
            Shizuku.addBinderReceivedListenerSticky(receivedListener)
            Shizuku.addBinderDeadListener(deadListener)
            Shizuku.addRequestPermissionResultListener(permissionListener)
        }
    }

    fun status(): ShizukuStatus {
        refresh()
        return _status.value
    }

    fun isReady(): Boolean = status() == ShizukuStatus.Ready

    fun isReady(context: Context): Boolean = isReady()

    fun moduleWire(): String = status().wire

    fun statusLabel(): String = when (status()) {
        ShizukuStatus.Absent -> "Not running or not installed"
        ShizukuStatus.Denied -> "Permission needed"
        ShizukuStatus.Ready -> "Ready"
    }

    /** Calls `Shizuku.requestPermission` if the binder is alive and permission is not yet granted. */
    fun requestPermission(): Boolean {
        if (!isBinderLive()) return false
        return runCatching {
            if (Shizuku.isPreV11()) return false
            if (Shizuku.checkSelfPermission() == PackageManager.PERMISSION_GRANTED) {
                _status.value = ShizukuStatus.Ready
                return true
            }
            if (Shizuku.shouldShowRequestPermissionRationale()) {
                // Still let the owner trigger the Shizuku prompt from Settings.
            }
            Shizuku.requestPermission(REQUEST_CODE)
            true
        }.getOrDefault(false)
    }

    private fun refresh() {
        if (!binderAlive || !isBinderLive()) {
            _status.value = ShizukuStatus.Absent
            return
        }
        val granted = runCatching {
            !Shizuku.isPreV11() && Shizuku.checkSelfPermission() == PackageManager.PERMISSION_GRANTED
        }.getOrDefault(false)
        _status.value = if (granted) ShizukuStatus.Ready else ShizukuStatus.Denied
    }

    private fun isBinderLive(): Boolean = runCatching { Shizuku.pingBinder() }.getOrDefault(false)
}
