package com.folio.launcher.power.a11y

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.graphics.Rect
import android.provider.Telephony
import android.telecom.TelecomManager
import com.folio.launcher.notify.Approvals
import com.folio.launcher.phone.actions.HubControl
import java.util.concurrent.ConcurrentHashMap

internal enum class A11yOp {
    ScreenRead,
    Tap,
    Type,
    Scroll,
    Global,
}

/**
 * Policy guards for the Accessibility module (contract v2.3, amended after PR #138 review).
 *
 * Pure decision in [evaluate]; [check] and [checkGesture] read live state (active package,
 * editable lists, uneditable call/SMS holders, top window under gesture coordinates, open approval
 * notifications, recent window changes) right before each action runs.
 */
internal object A11yGuards {
    const val SYSTEM_UI_PACKAGE = "com.android.systemui"
    const val WINDOW_SETTLE_MS = 500L

    private val FIXED_MESSAGING = setOf(
        "com.android.phone",
        "com.android.server.telecom",
    )

    // Process-lifetime cache of whether a package holds CALL_PHONE or SEND_SMS.
    private val callOrSmsCache = ConcurrentHashMap<String, Boolean>()

    fun evaluate(
        op: A11yOp,
        activePackage: String?,
        ownPackage: String,
        protectedApps: Set<String>,
        messagingApps: Set<String>,
    ): String? {
        val pkg = activePackage ?: return null
        if (pkg in protectedApps) return "refused:protected_app"
        if (op == A11yOp.ScreenRead) return null
        if (pkg == ownPackage) return "refused:own_app"
        if (pkg in messagingApps) return "refused:messaging_app"
        if (pkg == SYSTEM_UI_PACKAGE && (op == A11yOp.Type || op == A11yOp.Tap || op == A11yOp.Scroll)) {
            return "refused:systemui"
        }
        return null
    }

    fun check(context: Context, op: A11yOp, activePackage: String?): String? {
        val control = HubControl(context)
        val messaging = HashSet(control.messagingApps())
        messaging += FIXED_MESSAGING
        // Always include the current default SMS and dialer holders (RoleManager.getRoleHolders is
        // privileged; Telephony.Sms / TelecomManager return them to ordinary apps).
        runCatching { Telephony.Sms.getDefaultSmsPackage(context) }
            .getOrNull()?.takeIf { it.isNotBlank() }?.let { messaging += it }
        runCatching { context.getSystemService(TelecomManager::class.java)?.defaultDialerPackage }
            .getOrNull()?.takeIf { it.isNotBlank() }?.let { messaging += it }
        if (activePackage != null && hasCallOrSmsPermission(context, activePackage)) {
            messaging += activePackage
        }
        return evaluate(
            op = op,
            activePackage = activePackage,
            ownPackage = context.packageName,
            protectedApps = control.protectedApps(),
            messagingApps = messaging,
        )
    }

    /**
     * Guard for coordinate gestures (`tap {x,y}`, scroll swipe): refuses while any approval is
     * showing, within 500 ms of a window change, or if any point lands outside the active window
     * when walking `service.windows` from the top layer down.
     */
    fun checkGesture(
        context: Context,
        service: OpagentAccessibilityService,
        activeWindowId: Int,
        vararg points: Pair<Int, Int>,
    ): String? {
        if (Approvals.anyShowing(context)) return "refused:approval_open"
        if (OpagentAccessibilityService.windowsChangedWithin(WINDOW_SETTLE_MS)) return "refused:window"
        val windows = runCatching { service.windows }.getOrNull() ?: return "refused:window"
        val sorted = windows.sortedByDescending { it.layer }
        val rect = Rect()
        for ((x, y) in points) {
            val hit = sorted.firstOrNull { window ->
                window.getBoundsInScreen(rect)
                rect.contains(x, y)
            } ?: return "refused:window"
            if (hit.id != activeWindowId) return "refused:window"
        }
        return null
    }

    private fun hasCallOrSmsPermission(context: Context, pkg: String): Boolean {
        return callOrSmsCache.getOrPut(pkg) {
            val pm = context.packageManager
            val call = runCatching {
                pm.checkPermission(Manifest.permission.CALL_PHONE, pkg) == PackageManager.PERMISSION_GRANTED
            }.getOrDefault(false)
            val sms = runCatching {
                pm.checkPermission(Manifest.permission.SEND_SMS, pkg) == PackageManager.PERMISSION_GRANTED
            }.getOrDefault(false)
            call || sms
        }
    }
}
