package com.folio.launcher.power.a11y

import android.accessibilityservice.AccessibilityService
import android.content.ComponentName
import android.content.Context
import android.os.SystemClock
import android.provider.Settings
import android.view.accessibility.AccessibilityEvent
import com.folio.launcher.FolioApp
import com.folio.launcher.phone.actions.HubControl

/**
 * Optional Accessibility service for the owner's hub (contract v2.3).
 *
 * Requires both the phone-local "Accessibility module" switch in Settings › Hub control and
 * Android's own accessibility toggle. When the switch is off, this service ignores everything for the hub.
 *
 * The scroll limit (`limit/`, its own switch, off by default) needs only Android's toggle: with it on, each window
 * change is passed to it, and it reads nothing but the package names of the app windows.
 */
class OpagentAccessibilityService : AccessibilityService() {

    override fun onServiceConnected() {
        super.onServiceConnected()
        instance = this
        limit()?.connected(this)
    }

    private fun limit() = (application as? FolioApp)?.limit

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        // Minimal event subscription (typeWindowStateChanged | typeWindowsChanged). Nothing is
        // logged or stored; when the phone-local module switch is off, ignore everything for the hub.
        limit()?.windows()
        if (!HubControl(this).accessibilityEnabled()) return
        val type = event?.eventType ?: return
        if (type == AccessibilityEvent.TYPE_WINDOWS_CHANGED ||
            type == AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED
        ) {
            lastWindowChangeMs = SystemClock.elapsedRealtime()
        }
    }

    override fun onInterrupt() {
        // Nothing to cancel.
    }

    override fun onDestroy() {
        if (instance === this) instance = null
        limit()?.disconnected(this)
        super.onDestroy()
    }

    companion object {
        @Volatile
        var instance: OpagentAccessibilityService? = null
            private set

        @Volatile
        var lastWindowChangeMs: Long = 0L
            private set

        /** True when the window set changed within the last [windowMs] milliseconds. */
        fun windowsChangedWithin(windowMs: Long): Boolean {
            val last = lastWindowChangeMs
            if (last == 0L) return false
            return (SystemClock.elapsedRealtime() - last) < windowMs
        }

        /** True while Android has bound this service in the current process. */
        fun isBound(): Boolean = instance != null

        /** True when both Android has bound the service and the phone-local switch is on. */
        fun isActive(context: Context): Boolean =
            instance != null && HubControl(context).accessibilityEnabled()

        /** True when Opagent's accessibility service is enabled in Android's system settings. */
        fun isSystemEnabled(context: Context): Boolean = runCatching {
            val enabled = Settings.Secure.getString(
                context.contentResolver,
                Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES,
            ) ?: return false
            val target = ComponentName(context, OpagentAccessibilityService::class.java)
            enabled.split(':').any { entry ->
                ComponentName.unflattenFromString(entry) == target
            }
        }.getOrDefault(false)

        /** Plain status string for Settings: "off", "on" or "Android toggle needed". */
        fun statusLabel(context: Context): String = when {
            !HubControl(context).accessibilityEnabled() -> "Off"
            isBound() -> "On"
            else -> "Android toggle needed"
        }

        /** Capability wire value: "on" only when switch is on and the service is bound. */
        fun moduleWire(context: Context): String = if (isActive(context)) "on" else "off"
    }
}
